"""Base leve para a primeira consulta (issues #7 a #15).

A base completa exige baixar os arquivos pesados do INEP pelo pipeline
(`escola-da-minha-cidade-atualizar`). A base leve é um SQLite pequeno,
publicado como asset da release, com agregados por
município/rede/etapa e um diretório leve das escolas em atividade do
Censo mais recente para a busca nacional por nome — nenhum microdado
de aluno:

- `escolas_municipio`: escolas em atividade agregadas por ano do Censo,
  município, rede e recorte de etapa (`todas` ou uma etapa, contando as
  escolas com matrículas declaradas maiores que zero na etapa), com
  somas de matrículas/docentes/turmas, contagem de escolas sem o campo
  declarado (faltante nunca vira zero: soma sem nenhum valor declarado
  é NULL), infraestrutura com/sem/sem-informação e os agregados de
  inclusão e educação especial (issue #12: matrículas de educação
  especial no total, em classe comum e em classe exclusiva, por etapa,
  somas pareadas com o denominador comparável, oferta de AEE e contexto
  de acessibilidade entre as escolas com matrícula de educação
  especial declarada — só agregados, nenhuma escola nomeada).
- `ideb_municipio` e `rendimento_municipio`: as tabelas municipais da
  base completa, copiadas como estão (já são agregados por município).
- `ideb_cobertura_municipio`: contagens de escolas com/sem IDEB
  divulgado por município/etapa/ano, agregadas do arquivo de escolas
  sem guardar nenhuma escola.
- `escolas_busca`: diretório leve das escolas em atividade do ano de
  Censo mais recente (código INEP, nome e nome normalizado sem acento,
  município/UF, rede, localização, matrículas total e por etapa como
  declaradas — faltante continua NULL —, docentes, turmas,
  infraestrutura declarada por item, o IDEB mais recente divulgado
  por etapa e o IDEB divulgado no ciclo anterior a ele, cada um com
  o ano; sem IDEB divulgado, NULL, nunca zero). É o que permite
  `buscar_escola_por_nome`, `comparar_escolas_da_familia`,
  `escolas_que_avancaram_cidade`,
  `escolas_sem_itens_essenciais_cidade` e
  `tamanho_das_turmas_cidade` sem a base completa — os
  itens essenciais usam a infraestrutura declarada por escola que
  o diretório já traz desde a comparação e o tamanho das turmas usa
  matrículas e turmas por escola do mesmo diretório, sem coluna
  nova nos dois casos. Assets antigos
  do formato 1, sem esta tabela, continuam válidos para as consultas
  de cidade; a busca por nome neles recusa com instrução, sem
  inventar. Asset com o diretório mas sem docentes/turmas/
  infraestrutura (anterior à comparação de escolas) também continua
  válido: a comparação responde com o que o diretório tem e declara
  infraestrutura e pressão indisponíveis nessa base, sem estimar
  nada do agregado; os itens essenciais, nesse asset, mantêm o
  denominador do agregado por município/rede/etapa e declaram a
  lista nominal indisponível, sem nomear escola do agregado, e o
  tamanho das turmas mantém o mesmo denominador e declara a
  distribuição indisponível, sem estimar mediana nem faixa do
  agregado. Asset anterior às escolas que avançaram (sem o
  IDEB do ciclo anterior por escola) idem: a ferramenta declara a
  parcialidade e não calcula avanço nenhum a partir do agregado.
  Asset anterior à inclusão (sem as colunas agregadas de educação
  especial) também continua válido: a ferramenta de inclusão mantém
  o denominador e o contexto de acessibilidade que o agregado antigo
  já traz e declara as matrículas de educação especial
  indisponíveis nessa base, sem estimar nada.
- `metadados`: tipo da base, edições e proveniência, sem caminho local.

Na primeira consulta sem base completa local, o servidor baixa o
manifesto e o asset da release, confere o SHA-256 declarado, valida o
SQLite e guarda em cache (`dados/escolas-leve.db`); as consultas
seguintes usam o cache, sem baixar de novo. A base completa, quando
presente, tem precedência. Falha de download é erro claro com o caminho
manual — nunca número inventado.

Geração reproduzível a partir de uma base completa já gerada:

    escola-da-minha-cidade-base-leve gerar --base dados/escolas.db \
        --saida dist/escolas-leve.db.gz

gera o asset e o manifesto `escolas-leve.json` ao lado dele, para anexar
à release. Ver docs/base-leve.md.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO, Callable

from .config import URL_FONTE_OFICIAL
from .ingestao import COLUNAS_INFRAESTRUTURA
from .municipios import normalizar_nome

FORMATO_BASE_LEVE = 1
NOME_ASSET = "escolas-leve.db.gz"
NOME_MANIFESTO = "escolas-leve.json"
CACHE_PADRAO = Path("dados/escolas-leve.db")
_URL_RELEASE = (
    "https://github.com/gersonfreire/escola-da-minha-cidade-mcp"
    "/releases/latest/download"
)
URL_ASSET_PADRAO = f"{_URL_RELEASE}/{NOME_ASSET}"
URL_MANIFESTO_PADRAO = f"{_URL_RELEASE}/{NOME_MANIFESTO}"

ENV_ATIVADA = "ESCOLA_DA_MINHA_CIDADE_BASE_LEVE"
ENV_URL_ASSET = "ESCOLA_DA_MINHA_CIDADE_BASE_LEVE_URL"
ENV_URL_MANIFESTO = "ESCOLA_DA_MINHA_CIDADE_BASE_LEVE_MANIFESTO_URL"
ENV_CACHE = "ESCOLA_DA_MINHA_CIDADE_BASE_LEVE_CACHE"

# Tetos de segurança do download: a base leve real fica muito abaixo
# disso; asset maior que o teto é recusado antes de ocupar o disco.
LIMITE_BYTES_MANIFESTO = 1_000_000
LIMITE_BYTES_ASSET = 64_000_000
LIMITE_BYTES_DB = 256_000_000
TEMPO_LIMITE_DOWNLOAD = 120

ETAPAS_RECORTE = (
    "creche", "pre_escola", "anos_iniciais", "anos_finais",
    "ensino_medio", "eja",
)
_CAMPOS_ETAPA = {
    "creche": "matriculas_creche",
    "pre_escola": "matriculas_pre_escola",
    "anos_iniciais": "matriculas_anos_iniciais",
    "anos_finais": "matriculas_anos_finais",
    "ensino_medio": "matriculas_ensino_medio",
    "eja": "matriculas_eja",
}
_CAMPOS_SOMA = ("matriculas_total", "docentes", "turmas")

# Itens de infraestrutura que o diretório já trazia desde a comparação
# de escolas (issue #9). A lista é congelada de propósito: item novo
# de infraestrutura (contexto de inclusão, issue #12) não pode fazer
# asset anterior parecer anterior à comparação.
ITENS_INFRA_COMPARACAO = (
    "biblioteca", "laboratorio_informatica", "laboratorio_ciencias",
    "quadra_esportes", "internet", "banda_larga", "agua_potavel",
    "banheiro_acessivel", "acessibilidade_corrimao",
    "acessibilidade_elevador", "acessibilidade_pisos_tateis",
    "acessibilidade_vao_livre", "acessibilidade_rampas",
    "acessibilidade_sinal_sonoro", "acessibilidade_sinal_tatil",
    "acessibilidade_sinal_visual", "acessibilidade_inexistente",
)
ITENS_INFRA_INCLUSAO = (
    "sala_recursos_aee", "classe_especial_exclusiva",
    "material_pedagogico_educacao_especial",
)
# Contexto entre as escolas com matrícula de educação especial
# declarada maior que zero (contagens agregadas, sem nomear escola).
ITENS_CONTEXTO_INCLUSAO = (
    *ITENS_INFRA_INCLUSAO, "banheiro_acessivel",
    "acessibilidade_inexistente",
)

# Colunas agregadas de inclusão e educação especial (issue #12), além
# das de COLUNAS_AGREGADO_ESCOLAS. Somas pareadas somam os dois lados
# só das escolas que declararam os dois, para o percentual não
# misturar conjuntos diferentes de escolas; soma sem nenhum valor
# declarado é NULL, nunca zero, e escola sem declaração é contada.
COLUNAS_AGREGADO_INCLUSAO = [
    "incl_esp_soma", "incl_esp_escolas_sem", "incl_esp_escolas_com_alguma",
    "incl_esp_pareado_soma", "incl_matriculas_total_pareado_soma",
    "incl_esp_pareado_escolas",
    "incl_classe_comum_soma", "incl_classe_comum_escolas_sem",
    "incl_classe_exclusiva_soma", "incl_classe_exclusiva_escolas_sem",
    "incl_classe_comum_pareado_soma",
    "incl_classe_exclusiva_pareado_soma",
    "incl_esp_pareado_cc_ce_soma", "incl_cc_ce_pareado_escolas",
    "incl_docentes_esp_soma", "incl_docentes_esp_escolas_sem",
    "incl_docentes_esp_escolas_com_algum",
    "incl_docentes_esp_classe_comum_soma",
    "incl_docentes_esp_classe_exclusiva_soma",
    "incl_esp_pareado_docentes_soma", "incl_docentes_esp_pareado_soma",
    "incl_docentes_pareado_escolas",
    "incl_aee_nao_oferece", "incl_aee_oferece_nao_exclusivamente",
    "incl_aee_oferece_exclusivamente", "incl_aee_sem_informacao",
    "incl_com_esp_aee_oferece", "incl_com_esp_aee_nao_oferece",
    "incl_com_esp_aee_sem_informacao",
    *[
        f"incl_com_esp_infra_{item}_{sufixo}"
        for item in ITENS_CONTEXTO_INCLUSAO
        for sufixo in ("com", "sem", "sem_informacao")
    ],
    *[
        coluna
        for etapa in ETAPAS_RECORTE
        for coluna in (
            f"incl_esp_{etapa}_soma",
            f"incl_esp_{etapa}_escolas_sem",
            f"incl_esp_{etapa}_escolas_com_alguma",
            f"incl_esp_{etapa}_pareado_soma",
            f"incl_matriculas_{etapa}_pareado_soma",
            f"incl_esp_{etapa}_pareado_escolas",
        )
    ],
]

# Colunas agregadas de escolas_municipio, além da chave
# (ano_censo, codigo_ibge, rede, etapa_recorte). `rede` vazia ('') é a
# escola sem rede declarada na fonte.
COLUNAS_AGREGADO_ESCOLAS = [
    "escolas",
    *[f"{campo}_soma" for campo in _CAMPOS_SOMA],
    *[f"{campo}_escolas_sem" for campo in _CAMPOS_SOMA],
    *[f"escolas_com_{etapa}" for etapa in ETAPAS_RECORTE],
    *[f"matriculas_{etapa}_soma" for etapa in ETAPAS_RECORTE],
    *[
        f"infra_{item}_{sufixo}"
        for item in COLUNAS_INFRAESTRUTURA
        for sufixo in ("com", "sem", "sem_informacao")
    ],
    *COLUNAS_AGREGADO_INCLUSAO,
]

_ESQUEMA_LEVE = """
CREATE TABLE metadados (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE escolas_municipio (
    ano_censo INTEGER NOT NULL,
    codigo_ibge TEXT NOT NULL,
    rede TEXT NOT NULL,
    etapa_recorte TEXT NOT NULL,
    {agregados},
    PRIMARY KEY (ano_censo, codigo_ibge, rede, etapa_recorte)
);
CREATE TABLE ideb_municipio (
    etapa TEXT NOT NULL, codigo_ibge TEXT NOT NULL, municipio TEXT,
    uf TEXT, rede TEXT NOT NULL, ano INTEGER NOT NULL, ideb REAL,
    indicador_rendimento REAL, nota_saeb_media REAL,
    PRIMARY KEY (etapa, codigo_ibge, rede, ano)
);
CREATE TABLE ideb_cobertura_municipio (
    etapa TEXT NOT NULL, codigo_ibge TEXT NOT NULL, ano INTEGER NOT NULL,
    escolas_no_arquivo INTEGER NOT NULL,
    escolas_com_ideb_divulgado INTEGER NOT NULL,
    PRIMARY KEY (etapa, codigo_ibge, ano)
);
CREATE TABLE rendimento_municipio (
    ano INTEGER NOT NULL, codigo_ibge TEXT NOT NULL, municipio TEXT,
    uf TEXT, rede TEXT NOT NULL, etapa TEXT NOT NULL,
    taxa_aprovacao REAL, taxa_reprovacao REAL, taxa_abandono REAL,
    taxa_nao_resposta REAL,
    PRIMARY KEY (ano, codigo_ibge, rede, etapa)
);
CREATE TABLE escolas_busca (
    ano_censo INTEGER NOT NULL,
    codigo_inep TEXT NOT NULL,
    nome TEXT, nome_normalizado TEXT NOT NULL,
    codigo_ibge TEXT NOT NULL, municipio TEXT, uf TEXT,
    rede TEXT, localizacao TEXT,
    matriculas_total INTEGER,
    matriculas_creche INTEGER, matriculas_pre_escola INTEGER,
    matriculas_anos_iniciais INTEGER, matriculas_anos_finais INTEGER,
    matriculas_ensino_medio INTEGER, matriculas_eja INTEGER,
    docentes INTEGER, turmas INTEGER,
    {infra_busca},
    ideb_anos_iniciais REAL, ideb_anos_iniciais_ano INTEGER,
    ideb_anos_iniciais_anterior REAL,
    ideb_anos_iniciais_anterior_ano INTEGER,
    ideb_anos_finais REAL, ideb_anos_finais_ano INTEGER,
    ideb_anos_finais_anterior REAL,
    ideb_anos_finais_anterior_ano INTEGER,
    ideb_ensino_medio REAL, ideb_ensino_medio_ano INTEGER,
    ideb_ensino_medio_anterior REAL,
    ideb_ensino_medio_anterior_ano INTEGER,
    PRIMARY KEY (ano_censo, codigo_inep)
);
""".format(
    agregados=", ".join(
        f"{coluna} INTEGER" for coluna in COLUNAS_AGREGADO_ESCOLAS
    ),
    infra_busca=", ".join(
        f"infra_{item} INTEGER" for item in COLUNAS_INFRAESTRUTURA
    ),
)

# Colunas do diretório que a comparação de escolas da família usa além
# da ficha simples (issue #9): docentes/turmas para a pressão e a
# infraestrutura declarada por item. Asset anterior, sem estas
# colunas, segue válido; a comparação declara a lacuna nessa base.
COLUNAS_BUSCA_COMPARACAO = (
    "docentes",
    "turmas",
    *[f"infra_{item}" for item in ITENS_INFRA_COMPARACAO],
)

# Colunas do diretório com o contexto de inclusão (issue #12): sala de
# recursos do AEE, classe especial exclusiva e material pedagógico da
# educação especial declarados por escola, para a ficha e a comparação
# mostrarem o item quando a base o traz. Asset anterior, sem estas
# colunas, segue válido e o item sai da lista, sem virar "não tem".
# As matrículas de educação especial por escola NÃO entram no
# diretório: na base leve elas vivem só nos agregados por município.
COLUNAS_BUSCA_INCLUSAO = tuple(
    f"infra_{item}" for item in ITENS_INFRA_INCLUSAO
)
COLUNAS_BUSCA_EXTRA = COLUNAS_BUSCA_COMPARACAO + COLUNAS_BUSCA_INCLUSAO

# Colunas do diretório com o IDEB divulgado no ciclo anterior ao mais
# recente de cada escola/etapa (issue #10): é o par de ciclos que
# permite o avanço entre os dois ciclos mais recentes sem a base
# completa. Asset anterior, sem estas colunas, segue válido; as
# escolas que avançaram declaram a parcialidade nessa base.
COLUNAS_BUSCA_AVANCO = tuple(
    coluna
    for etapa in ("anos_iniciais", "anos_finais", "ensino_medio")
    for coluna in (f"ideb_{etapa}_anterior", f"ideb_{etapa}_anterior_ano")
)

# Tabelas obrigatórias de qualquer asset do formato 1. `escolas_busca`
# (issue #8) é gerada sempre, mas opcional na validação: asset antigo,
# publicado antes da busca por nome, segue válido para as consultas de
# cidade em vez de quebrar o download inteiro.
TABELAS_LEVE = (
    "escolas_municipio",
    "ideb_municipio",
    "ideb_cobertura_municipio",
    "rendimento_municipio",
)
TABELA_BUSCA = "escolas_busca"
ETAPAS_IDEB_BUSCA = ("anos_iniciais", "anos_finais", "ensino_medio")


class ErroBaseLeve(Exception):
    """Falha de geração/download/validação da base leve, com instrução."""

    def __init__(self, mensagem: str, instrucao: str | None = None) -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.instrucao = instrucao or instrucao_manual()


def instrucao_manual() -> str:
    return (
        "Caminho manual: rode `escola-da-minha-cidade-atualizar` para "
        "baixar os arquivos oficiais do INEP e gerar a base completa em "
        "dados/escolas.db (cerca de 840 MB na edição de 2025, com "
        "retomada), ou aponte ESCOLA_DA_MINHA_CIDADE_BASE para uma base "
        "já gerada. Para pré-baixar só a base leve: "
        "`escola-da-minha-cidade-base-leve baixar`."
    )


# ---------------------------------------------------------------- configuração


def base_leve_ativada() -> bool:
    bruto = os.environ.get(ENV_ATIVADA)
    if bruto is None:
        return True
    return bruto.strip().lower() not in ("0", "false", "nao", "não", "no", "off")


def caminho_cache() -> Path:
    bruto = os.environ.get(ENV_CACHE, "").strip()
    return Path(bruto) if bruto else CACHE_PADRAO


def url_asset() -> str:
    return os.environ.get(ENV_URL_ASSET, "").strip() or URL_ASSET_PADRAO


def url_manifesto() -> str:
    return os.environ.get(ENV_URL_MANIFESTO, "").strip() or URL_MANIFESTO_PADRAO


# ---------------------------------------------------------------- geração


def _tabelas(conexao: sqlite3.Connection) -> set[str]:
    return {
        linha[0]
        for linha in conexao.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }


def _metadados(conexao: sqlite3.Connection) -> dict[str, Any]:
    try:
        return {
            chave: json.loads(valor)
            for chave, valor in conexao.execute(
                "SELECT chave, valor FROM metadados"
            )
        }
    except (sqlite3.Error, ValueError):
        return {}


def _expressoes_inclusao(colunas_origem: set[str]) -> list[str]:
    """Expressões dos agregados de inclusão, na ordem das colunas.

    Coluna ausente numa base completa antiga (anterior à issue #12)
    entra como NULL em todas as expressões que a usam: o agregado
    declara a lacuna em vez de somar zero inventado.
    """
    esp = "matriculas_educacao_especial"
    comum = "matriculas_educacao_especial_classe_comum"
    exclusiva = "matriculas_educacao_especial_classe_exclusiva"
    docentes_esp = "docentes_educacao_especial"

    def soma(campo: str, condicao: str = "") -> str:
        if campo not in colunas_origem:
            return "NULL"
        if condicao:
            return f"SUM(CASE WHEN {condicao} THEN {campo} END)"
        return f"SUM({campo})"

    def conta(condicao: str, campos: tuple[str, ...]) -> str:
        if any(campo not in colunas_origem for campo in campos):
            return "NULL"
        return f"SUM(CASE WHEN {condicao} THEN 1 ELSE 0 END)"

    expressoes = [
        soma(esp),
        conta(f"{esp} IS NULL", (esp,)),
        conta(f"{esp} > 0", (esp,)),
        soma(esp, f"{esp} IS NOT NULL AND matriculas_total IS NOT NULL"),
        soma(
            "matriculas_total",
            f"{esp} IS NOT NULL AND matriculas_total IS NOT NULL",
        ),
        conta(
            f"{esp} IS NOT NULL AND matriculas_total IS NOT NULL",
            (esp, "matriculas_total"),
        ),
        soma(comum),
        conta(f"{comum} IS NULL", (comum,)),
        soma(exclusiva),
        conta(f"{exclusiva} IS NULL", (exclusiva,)),
    ]
    pareado_cc_ce = (
        f"{esp} IS NOT NULL AND {comum} IS NOT NULL "
        f"AND {exclusiva} IS NOT NULL"
    )
    expressoes += [
        soma(comum, pareado_cc_ce),
        soma(exclusiva, pareado_cc_ce),
        soma(esp, pareado_cc_ce),
        conta(pareado_cc_ce, (esp, comum, exclusiva)),
        soma(docentes_esp),
        conta(f"{docentes_esp} IS NULL", (docentes_esp,)),
        conta(f"{docentes_esp} > 0", (docentes_esp,)),
        soma("docentes_educacao_especial_classe_comum"),
        soma("docentes_educacao_especial_classe_exclusiva"),
        soma(
            esp,
            f"{esp} IS NOT NULL AND {docentes_esp} IS NOT NULL",
        ),
        soma(
            docentes_esp,
            f"{esp} IS NOT NULL AND {docentes_esp} IS NOT NULL",
        ),
        conta(
            f"{esp} IS NOT NULL AND {docentes_esp} IS NOT NULL",
            (esp, docentes_esp),
        ),
        conta("aee_oferta_codigo = 0", ("aee_oferta_codigo",)),
        conta("aee_oferta_codigo = 1", ("aee_oferta_codigo",)),
        conta("aee_oferta_codigo = 2", ("aee_oferta_codigo",)),
        conta("aee_oferta_codigo IS NULL", ("aee_oferta_codigo",)),
        conta(
            f"{esp} > 0 AND aee_oferta_codigo IN (1, 2)",
            (esp, "aee_oferta_codigo"),
        ),
        conta(
            f"{esp} > 0 AND aee_oferta_codigo = 0",
            (esp, "aee_oferta_codigo"),
        ),
        conta(
            f"{esp} > 0 AND aee_oferta_codigo IS NULL",
            (esp, "aee_oferta_codigo"),
        ),
    ]
    for item in ITENS_CONTEXTO_INCLUSAO:
        coluna = f"infra_{item}"
        expressoes += [
            conta(f"{esp} > 0 AND {coluna} = 1", (esp, coluna)),
            conta(f"{esp} > 0 AND {coluna} = 0", (esp, coluna)),
            conta(f"{esp} > 0 AND {coluna} IS NULL", (esp, coluna)),
        ]
    for etapa in ETAPAS_RECORTE:
        campo_esp = f"matriculas_educacao_especial_{etapa}"
        campo_matriculas = _CAMPOS_ETAPA[etapa]
        pareado = (
            f"{campo_esp} IS NOT NULL AND {campo_matriculas} IS NOT NULL"
        )
        expressoes += [
            soma(campo_esp),
            conta(f"{campo_esp} IS NULL", (campo_esp,)),
            conta(f"{campo_esp} > 0", (campo_esp,)),
            soma(campo_esp, pareado),
            soma(campo_matriculas, pareado),
            conta(pareado, (campo_esp, campo_matriculas)),
        ]
    assert len(expressoes) == len(COLUNAS_AGREGADO_INCLUSAO)
    return expressoes


def _expressoes_agregado(colunas_origem: set[str] | None = None) -> list[str]:
    expressoes = ["COUNT(*)"]
    # SUM ignora NULL e devolve NULL sem nenhum valor declarado:
    # faltante continua faltante, nunca vira zero.
    expressoes += [f"SUM({campo})" for campo in _CAMPOS_SOMA]
    expressoes += [
        f"SUM(CASE WHEN {campo} IS NULL THEN 1 ELSE 0 END)"
        for campo in _CAMPOS_SOMA
    ]
    for etapa in ETAPAS_RECORTE:
        campo = _CAMPOS_ETAPA[etapa]
        expressoes.append(f"SUM(CASE WHEN {campo} > 0 THEN 1 ELSE 0 END)")
    for etapa in ETAPAS_RECORTE:
        campo = _CAMPOS_ETAPA[etapa]
        expressoes.append(
            f"SUM(CASE WHEN {campo} > 0 THEN {campo} END)"
        )
    for item in COLUNAS_INFRAESTRUTURA:
        coluna = f"infra_{item}"
        if colunas_origem is not None and coluna not in colunas_origem:
            # Item de infraestrutura posterior à base de origem
            # (contexto de inclusão): agregado NULL, nunca zero.
            expressoes += ["NULL", "NULL", "NULL"]
            continue
        expressoes += [
            f"SUM(CASE WHEN {coluna} = 1 THEN 1 ELSE 0 END)",
            f"SUM(CASE WHEN {coluna} = 0 THEN 1 ELSE 0 END)",
            f"SUM(CASE WHEN {coluna} IS NULL THEN 1 ELSE 0 END)",
        ]
    expressoes += _expressoes_inclusao(colunas_origem or set())
    return expressoes


def _agregar_escolas(
    origem: sqlite3.Connection, destino: sqlite3.Connection
) -> int:
    """Agrega escolas em atividade por município/rede/recorte de etapa."""
    colunas_origem = {
        linha[1] for linha in origem.execute("PRAGMA table_info(escolas)")
    }
    expressoes = ", ".join(_expressoes_agregado(colunas_origem))
    colunas = ", ".join(COLUNAS_AGREGADO_ESCOLAS)
    marcadores = ", ".join("?" for _ in range(4 + len(COLUNAS_AGREGADO_ESCOLAS)))
    total = 0
    recortes: list[tuple[str, str]] = [("todas", "1 = 1")] + [
        (etapa, f"{_CAMPOS_ETAPA[etapa]} > 0") for etapa in ETAPAS_RECORTE
    ]
    for recorte, condicao_etapa in recortes:
        linhas = origem.execute(
            "SELECT ano_censo, codigo_ibge, COALESCE(rede, ''), "
            f"{expressoes} FROM escolas "
            "WHERE situacao = 'em_atividade' "
            f"AND ({condicao_etapa}) "
            "GROUP BY ano_censo, codigo_ibge, COALESCE(rede, '') "
            "ORDER BY ano_censo, codigo_ibge, COALESCE(rede, '')"
        ).fetchall()
        destino.executemany(
            "INSERT INTO escolas_municipio "
            f"(ano_censo, codigo_ibge, rede, etapa_recorte, {colunas}) "
            f"VALUES ({marcadores})",
            [
                (linha[0], linha[1], linha[2], recorte, *linha[3:])
                for linha in linhas
            ],
        )
        total += len(linhas)
    return total


def _copiar_tabela(
    origem: sqlite3.Connection,
    destino: sqlite3.Connection,
    tabela: str,
    colunas: list[str],
    ordem: str,
) -> int:
    lista = ", ".join(colunas)
    linhas = origem.execute(
        f"SELECT {lista} FROM {tabela} ORDER BY {ordem}"
    ).fetchall()
    marcadores = ", ".join("?" for _ in colunas)
    destino.executemany(
        f"INSERT INTO {tabela} ({lista}) VALUES ({marcadores})", linhas
    )
    return len(linhas)


def _gerar_diretorio_busca(
    origem: sqlite3.Connection,
    destino: sqlite3.Connection,
    ano_censo: int,
    tabelas: set[str],
) -> int:
    """Diretório leve das escolas em atividade do Censo mais recente.

    Só o necessário para achar a escola pelo nome, montar a ficha
    simples, comparar escolas para a família e mostrar as escolas
    que avançaram entre os dois ciclos mais recentes do IDEB:
    identificação, município/UF, rede, localização, matrículas como
    declaradas (faltante continua NULL), docentes, turmas,
    infraestrutura declarada por item, o IDEB mais recente divulgado
    por etapa e o do ciclo anterior a ele, cada um com o ano dele.
    Escola paralisada/extinta não entra: a busca é pela
    escola aberta. Sem IDEB divulgado, os campos ficam NULL — ausência
    nunca vira zero. Coluna ausente numa base de origem antiga entra
    como NULL, nunca como zero nem como "não tem".
    """
    ideb_por_escola: dict[
        tuple[str, str], list[tuple[int, float]]
    ] = {}
    if "ideb_escola" in tabelas:
        for codigo_inep, etapa, ano, ideb in origem.execute(
            "SELECT codigo_inep, etapa, ano, ideb FROM ideb_escola "
            "WHERE ideb IS NOT NULL ORDER BY codigo_inep, etapa, ano"
        ):
            # Ordenado por ano: guardam-se os dois ciclos mais
            # recentes com IDEB divulgado de cada escola/etapa — o
            # mais recente e o anterior a ele. Ciclo sem divulgação
            # não entra e nunca vira zero; quem compara os dois
            # ciclos da cidade confere os anos antes de subtrair.
            ciclos = ideb_por_escola.setdefault((codigo_inep, etapa), [])
            ciclos.append((ano, ideb))
            del ciclos[:-2]
    campos_matricula = ["matriculas_total"] + [
        _CAMPOS_ETAPA[etapa] for etapa in ETAPAS_RECORTE
    ]
    colunas_origem = {
        linha[1] for linha in origem.execute("PRAGMA table_info(escolas)")
    }
    campos_comparacao = [
        coluna if coluna in colunas_origem else f"NULL AS {coluna}"
        for coluna in COLUNAS_BUSCA_EXTRA
    ]
    linhas = origem.execute(
        "SELECT codigo_inep, nome, codigo_ibge, municipio, uf, rede, "
        f"localizacao, {', '.join(campos_matricula)}, "
        f"{', '.join(campos_comparacao)} FROM escolas "
        "WHERE ano_censo = ? AND situacao = 'em_atividade' "
        "ORDER BY codigo_inep",
        (ano_censo,),
    ).fetchall()
    registros = []
    for linha in linhas:
        codigo_inep, nome = linha[0], linha[1]
        ideb_campos: list[Any] = []
        for etapa in ETAPAS_IDEB_BUSCA:
            ciclos = ideb_por_escola.get((codigo_inep, etapa), [])
            ano_ideb, ideb = ciclos[-1] if ciclos else (None, None)
            ano_anterior, ideb_anterior = (
                ciclos[-2] if len(ciclos) >= 2 else (None, None)
            )
            ideb_campos += [ideb, ano_ideb, ideb_anterior, ano_anterior]
        registros.append(
            (
                ano_censo,
                codigo_inep,
                nome,
                normalizar_nome(nome or ""),
                *linha[2:],
                *ideb_campos,
            )
        )
    marcadores = ", ".join(
        "?"
        for _ in range(
            4 + 5 + len(campos_matricula) + len(COLUNAS_BUSCA_EXTRA) + 12
        )
    )
    destino.executemany(
        "INSERT INTO escolas_busca (ano_censo, codigo_inep, nome, "
        "nome_normalizado, codigo_ibge, municipio, uf, rede, "
        f"localizacao, {', '.join(campos_matricula)}, "
        f"{', '.join(COLUNAS_BUSCA_EXTRA)}, "
        "ideb_anos_iniciais, ideb_anos_iniciais_ano, "
        "ideb_anos_iniciais_anterior, "
        "ideb_anos_iniciais_anterior_ano, "
        "ideb_anos_finais, ideb_anos_finais_ano, "
        "ideb_anos_finais_anterior, ideb_anos_finais_anterior_ano, "
        "ideb_ensino_medio, ideb_ensino_medio_ano, "
        "ideb_ensino_medio_anterior, "
        "ideb_ensino_medio_anterior_ano) "
        f"VALUES ({marcadores})",
        registros,
    )
    return len(registros)


def gerar_base_leve(
    caminho_base_completa: Path,
    caminho_asset: Path,
    caminho_manifesto: Path | None = None,
) -> dict[str, Any]:
    """Gera asset + manifesto da base leve a partir da base completa.

    Entram os agregados por município e o diretório leve de busca por
    nome das escolas em atividade do Censo mais recente. O manifesto
    declara edições, contagens, tamanhos e o SHA-256 do asset, para o
    download conferir a integridade antes de usar.
    """
    caminho_base_completa = Path(caminho_base_completa)
    caminho_asset = Path(caminho_asset)
    if caminho_manifesto is None:
        caminho_manifesto = caminho_asset.with_name(NOME_MANIFESTO)
    if not caminho_base_completa.is_file():
        raise ErroBaseLeve(
            f"A base completa não existe: {caminho_base_completa}. "
            "Gere antes com `escola-da-minha-cidade-atualizar`."
        )
    origem = sqlite3.connect(f"file:{caminho_base_completa}?mode=ro", uri=True)
    try:
        tabelas = _tabelas(origem)
        faltando = {"escolas", "ideb_municipio"} - tabelas
        if faltando:
            raise ErroBaseLeve(
                "A base de origem não tem as tabelas "
                f"{sorted(faltando)}; a base leve é gerada da base "
                "completa do pipeline, com Censo e IDEB carregados."
            )
        metadados_origem = _metadados(origem)
        anos_censo = [
            linha[0]
            for linha in origem.execute(
                "SELECT DISTINCT ano_censo FROM escolas ORDER BY ano_censo"
            )
        ]
        anos_ideb = [
            linha[0]
            for linha in origem.execute(
                "SELECT DISTINCT ano FROM ideb_municipio ORDER BY ano"
            )
        ]
        anos_rendimento = (
            [
                linha[0]
                for linha in origem.execute(
                    "SELECT DISTINCT ano FROM rendimento_municipio ORDER BY ano"
                )
            ]
            if "rendimento_municipio" in tabelas
            else []
        )
        if not anos_censo or not anos_ideb:
            raise ErroBaseLeve(
                "A base de origem está sem Censo ou sem IDEB carregado; "
                "rode o pipeline completo antes de gerar a base leve."
            )

        caminho_asset.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            dir=caminho_asset.parent, prefix=".base-leve-"
        ) as temporario:
            caminho_db = Path(temporario) / "escolas-leve.db"
            destino = sqlite3.connect(caminho_db)
            try:
                destino.executescript(_ESQUEMA_LEVE)
                contagens = {
                    "escolas_municipio": _agregar_escolas(origem, destino),
                    "ideb_municipio": _copiar_tabela(
                        origem, destino, "ideb_municipio",
                        ["etapa", "codigo_ibge", "municipio", "uf", "rede",
                         "ano", "ideb", "indicador_rendimento",
                         "nota_saeb_media"],
                        "etapa, codigo_ibge, rede, ano",
                    ),
                    "ideb_cobertura_municipio": 0,
                    "rendimento_municipio": 0,
                    "escolas_busca": _gerar_diretorio_busca(
                        origem, destino, anos_censo[-1], tabelas
                    ),
                }
                if "ideb_escola" in tabelas:
                    linhas = origem.execute(
                        "SELECT etapa, codigo_ibge, ano, "
                        "COUNT(DISTINCT codigo_inep), "
                        "COUNT(DISTINCT CASE WHEN ideb IS NOT NULL "
                        "THEN codigo_inep END) "
                        "FROM ideb_escola "
                        "GROUP BY etapa, codigo_ibge, ano "
                        "ORDER BY etapa, codigo_ibge, ano"
                    ).fetchall()
                    destino.executemany(
                        "INSERT INTO ideb_cobertura_municipio VALUES "
                        "(?, ?, ?, ?, ?)",
                        linhas,
                    )
                    contagens["ideb_cobertura_municipio"] = len(linhas)
                if "rendimento_municipio" in tabelas:
                    contagens["rendimento_municipio"] = _copiar_tabela(
                        origem, destino, "rendimento_municipio",
                        ["ano", "codigo_ibge", "municipio", "uf", "rede",
                         "etapa", "taxa_aprovacao", "taxa_reprovacao",
                         "taxa_abandono", "taxa_nao_resposta"],
                        "ano, codigo_ibge, rede, etapa",
                    )
                municipios = destino.execute(
                    "SELECT COUNT(DISTINCT codigo_ibge) FROM escolas_municipio "
                    "WHERE etapa_recorte = 'todas' AND escolas > 0"
                ).fetchone()[0]
                metadados = {
                    "tipo_base": "leve",
                    "formato_base_leve": FORMATO_BASE_LEVE,
                    "anos_censo": anos_censo,
                    "anos_ideb": anos_ideb,
                    "anos_rendimento": anos_rendimento,
                    "ano_censo_busca": anos_censo[-1],
                    # Data da base de origem, sem caminho local: a
                    # proveniência declara a edição, não a máquina.
                    "gerada_em": metadados_origem.get("gerada_em"),
                    "origem": {
                        "fonte_oficial": (
                            "INEP — Censo Escolar, IDEB e Taxas de "
                            "Rendimento Escolar (dados abertos, CC BY 4.0)"
                        ),
                        "url_fonte": URL_FONTE_OFICIAL,
                        "agregacao": (
                            "escolas em atividade agregadas por "
                            "município/rede/etapa; IDEB e rendimento por "
                            "município; diretório leve de busca por nome "
                            "das escolas em atividade do Censo mais "
                            "recente, com docentes, turmas, "
                            "infraestrutura declarada e IDEB dos "
                            "dois ciclos mais recentes divulgados "
                            "por escola; sem microdado de aluno"
                        ),
                        "municipios_com_escola_em_atividade": municipios,
                        "registros": contagens,
                    },
                }
                destino.executemany(
                    "INSERT INTO metadados (chave, valor) VALUES (?, ?)",
                    [
                        (chave, json.dumps(valor, ensure_ascii=False))
                        for chave, valor in sorted(metadados.items())
                    ],
                )
                destino.commit()
                destino.execute("VACUUM")
                destino.commit()
            finally:
                destino.close()

            validar_base_leve(caminho_db)
            bytes_db = caminho_db.stat().st_size
            asset_temporario = Path(temporario) / NOME_ASSET
            # gzip com mtime fixo: mesma base de origem, mesmo asset.
            with caminho_db.open("rb") as entrada, asset_temporario.open(
                "wb"
            ) as saida_bruta:
                with gzip.GzipFile(
                    filename="", mode="wb", fileobj=saida_bruta,
                    compresslevel=9, mtime=0,
                ) as saida:
                    shutil.copyfileobj(entrada, saida, length=1024 * 1024)
            sha256 = hashlib.sha256(asset_temporario.read_bytes()).hexdigest()
            manifesto = {
                "formato_base_leve": FORMATO_BASE_LEVE,
                "arquivo": NOME_ASSET,
                "sha256": sha256,
                "bytes_asset": asset_temporario.stat().st_size,
                "bytes_db": bytes_db,
                "edicoes": {
                    "anos_censo": anos_censo,
                    "anos_ideb": anos_ideb,
                    "anos_rendimento": anos_rendimento,
                },
                "gerada_em": metadados_origem.get("gerada_em"),
                "registros": contagens,
                "municipios_com_escola_em_atividade": municipios,
                "fonte_oficial": (
                    "INEP — Censo Escolar, IDEB e Taxas de Rendimento "
                    "Escolar (dados abertos, CC BY 4.0)"
                ),
                "url_fonte": URL_FONTE_OFICIAL,
                "conteudo": (
                    "agregados por município/rede/etapa e diretório leve "
                    "de busca por nome das escolas em atividade do Censo "
                    "mais recente, com docentes, turmas, "
                    "infraestrutura declarada e IDEB dos dois "
                    "ciclos mais recentes divulgados por escola; "
                    "sem microdado, sem dado pessoal"
                ),
            }
            os.replace(asset_temporario, caminho_asset)
            manifesto_temporario = Path(temporario) / NOME_MANIFESTO
            manifesto_temporario.write_text(
                json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            caminho_manifesto.parent.mkdir(parents=True, exist_ok=True)
            os.replace(manifesto_temporario, caminho_manifesto)
            return manifesto
    finally:
        origem.close()


# ---------------------------------------------------------------- validação


def validar_base_leve(caminho: Path) -> dict[str, Any]:
    """Confere que o arquivo é uma base leve íntegra; devolve metadados."""
    caminho = Path(caminho)
    try:
        conexao = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)
        try:
            integridade = conexao.execute("PRAGMA integrity_check").fetchone()
            if not integridade or integridade[0] != "ok":
                raise ErroBaseLeve(
                    f"A base leve em {caminho} falhou na conferência de "
                    "integridade do SQLite."
                )
            tabelas = _tabelas(conexao)
            if "escolas" in tabelas or "ideb_escola" in tabelas:
                raise ErroBaseLeve(
                    f"O arquivo em {caminho} tem tabela da base "
                    "completa; a base leve só pode ter os agregados "
                    "por município e o diretório leve de busca."
                )
            faltando = set(TABELAS_LEVE) - tabelas
            if faltando:
                raise ErroBaseLeve(
                    f"A base leve em {caminho} está sem as tabelas "
                    f"{sorted(faltando)}."
                )
            metadados = _metadados(conexao)
            if metadados.get("tipo_base") != "leve":
                raise ErroBaseLeve(
                    f"O arquivo em {caminho} não se declara base leve "
                    "nos metadados."
                )
            if metadados.get("formato_base_leve") != FORMATO_BASE_LEVE:
                raise ErroBaseLeve(
                    "Formato da base leve não suportado por esta versão: "
                    f"{metadados.get('formato_base_leve')!r} "
                    f"(esperado {FORMATO_BASE_LEVE}). Atualize o pacote "
                    "ou gere a base completa."
                )
            total = conexao.execute(
                "SELECT COUNT(*) FROM escolas_municipio"
            ).fetchone()[0]
            if not total:
                raise ErroBaseLeve(f"A base leve em {caminho} está vazia.")
            return metadados
        finally:
            conexao.close()
    except sqlite3.Error as erro:
        raise ErroBaseLeve(
            f"A base leve em {caminho} não pôde ser lida ({erro})."
        ) from erro


def cache_valido(caminho: Path | None = None) -> Path | None:
    """Cache da base leve já baixado e válido, sem tocar a rede."""
    caminho = Path(caminho) if caminho is not None else caminho_cache()
    if not caminho.is_file():
        return None
    try:
        validar_base_leve(caminho)
    except ErroBaseLeve:
        return None
    return caminho


# ---------------------------------------------------------------- download

# Abertura injetável para testes sem internet: recebe (url, tempo_limite)
# e devolve um objeto binário legível (context manager).
Abridor = Callable[[str, int], BinaryIO]


def _abrir_url(url: str, tempo_limite: int) -> BinaryIO:
    pedido = urllib.request.Request(
        url, headers={"User-Agent": "escola-da-minha-cidade-mcp"}
    )
    return urllib.request.urlopen(pedido, timeout=tempo_limite)  # noqa: S310


def _conferir_url(url: str, rotulo: str) -> None:
    esquema = urllib.parse.urlparse(url).scheme.lower()
    if esquema not in ("https", "file"):
        raise ErroBaseLeve(
            f"A URL {rotulo} da base leve usa esquema não aceito "
            f"({esquema or 'sem esquema'}); use https (ou file para um "
            "espelho local configurado por você)."
        )


def _baixar_limitado(
    url: str, limite: int, abridor: Abridor, rotulo: str
) -> bytes:
    _conferir_url(url, rotulo)
    try:
        with abridor(url, TEMPO_LIMITE_DOWNLOAD) as resposta:
            dados = resposta.read(limite + 1)
    except (urllib.error.URLError, OSError, ValueError) as erro:
        raise ErroBaseLeve(
            f"Não foi possível baixar {rotulo} da base leve de {url} "
            f"({erro}). Sem a base leve, nenhuma consulta inventa número."
        ) from erro
    if len(dados) > limite:
        raise ErroBaseLeve(
            f"O download {rotulo} da base leve passou do teto de "
            f"{limite} bytes e foi recusado."
        )
    return dados


def baixar_base_leve(
    destino_cache: Path | None = None,
    *,
    url_do_manifesto: str | None = None,
    url_do_asset: str | None = None,
    abridor: Abridor | None = None,
) -> Path:
    """Baixa manifesto + asset, confere SHA-256 e guarda no cache.

    Publicação atômica: o cache só aparece depois de baixar, conferir a
    soma, descomprimir e validar o SQLite. Qualquer falha remove os
    temporários e levanta ErroBaseLeve com o caminho manual.
    """
    destino = Path(destino_cache) if destino_cache is not None else caminho_cache()
    url_man = url_do_manifesto or url_manifesto()
    url_ass = url_do_asset or url_asset()
    abrir = abridor or _abrir_url

    bruto = _baixar_limitado(
        url_man, LIMITE_BYTES_MANIFESTO, abrir, "do manifesto"
    )
    try:
        manifesto = json.loads(bruto.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as erro:
        raise ErroBaseLeve(
            f"O manifesto da base leve em {url_man} não é JSON válido."
        ) from erro
    if not isinstance(manifesto, dict) or (
        manifesto.get("formato_base_leve") != FORMATO_BASE_LEVE
    ):
        raise ErroBaseLeve(
            "O manifesto da base leve declara formato não suportado por "
            f"esta versão: {manifesto.get('formato_base_leve')!r} "
            f"(esperado {FORMATO_BASE_LEVE}). Atualize o pacote ou gere "
            "a base completa."
        )
    sha_esperado = str(manifesto.get("sha256") or "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", sha_esperado):
        raise ErroBaseLeve(
            "O manifesto da base leve não declara um SHA-256 válido; "
            "download recusado sem conferência de integridade."
        )
    bytes_esperados = manifesto.get("bytes_asset")
    if not isinstance(bytes_esperados, int) or not (
        0 < bytes_esperados <= LIMITE_BYTES_ASSET
    ):
        raise ErroBaseLeve(
            "O manifesto da base leve não declara um tamanho de asset "
            "aceitável; download recusado."
        )

    asset = _baixar_limitado(url_ass, LIMITE_BYTES_ASSET, abrir, "do asset")
    if len(asset) != bytes_esperados:
        raise ErroBaseLeve(
            f"O asset da base leve baixado tem {len(asset)} bytes, mas o "
            f"manifesto declara {bytes_esperados}; download recusado."
        )
    sha_baixado = hashlib.sha256(asset).hexdigest()
    if sha_baixado != sha_esperado:
        raise ErroBaseLeve(
            "O SHA-256 do asset da base leve não bate com o manifesto; "
            "download recusado e nada foi guardado no cache."
        )

    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
    except OSError as erro:
        raise ErroBaseLeve(
            f"Não foi possível criar a pasta do cache da base leve "
            f"({destino.parent}): {erro}. Aponte "
            f"{ENV_CACHE} para um caminho gravável."
        ) from erro
    with tempfile.TemporaryDirectory(
        dir=destino.parent, prefix=".base-leve-download-"
    ) as temporario:
        caminho_db = Path(temporario) / "escolas-leve.db"
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(asset)) as entrada, (
                caminho_db.open("wb")
            ) as saida:
                total = 0
                while True:
                    bloco = entrada.read(1024 * 1024)
                    if not bloco:
                        break
                    total += len(bloco)
                    if total > LIMITE_BYTES_DB:
                        raise ErroBaseLeve(
                            "A base leve descomprimida passou do teto de "
                            f"{LIMITE_BYTES_DB} bytes e foi recusada."
                        )
                    saida.write(bloco)
        except (OSError, EOFError) as erro:
            raise ErroBaseLeve(
                f"O asset da base leve não descomprimiu ({erro}); "
                "nada foi guardado no cache."
            ) from erro
        validar_base_leve(caminho_db)
        os.replace(caminho_db, destino)
    return destino


def garantir_base_leve(abridor: Abridor | None = None) -> Path:
    """Cache válido existente ou download único da base leve."""
    existente = cache_valido()
    if existente is not None:
        return existente
    return baixar_base_leve(abridor=abridor)


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="escola-da-minha-cidade-base-leve",
        description=(
            "Base leve por município com diretório de busca por nome: "
            "gerar o asset da "
            "release a partir da base completa, ou pré-baixar o asset "
            "publicado para o cache local."
        ),
    )
    sub = parser.add_subparsers(dest="comando", required=True)
    gerar = sub.add_parser(
        "gerar", help="gera asset + manifesto a partir da base completa"
    )
    gerar.add_argument(
        "--base", default="dados/escolas.db",
        help="base completa gerada pelo pipeline (padrão: dados/escolas.db)",
    )
    gerar.add_argument(
        "--saida", default=f"dist/{NOME_ASSET}",
        help=f"asset de saída (padrão: dist/{NOME_ASSET}); o manifesto "
        f"{NOME_MANIFESTO} sai ao lado",
    )
    baixar = sub.add_parser(
        "baixar", help="baixa o asset publicado para o cache local"
    )
    baixar.add_argument(
        "--cache", default=None,
        help=f"destino do cache (padrão: {CACHE_PADRAO} ou {ENV_CACHE})",
    )
    args = parser.parse_args(argv)
    try:
        if args.comando == "gerar":
            manifesto = gerar_base_leve(Path(args.base), Path(args.saida))
            print(json.dumps(manifesto, ensure_ascii=False, indent=2))
        else:
            destino = baixar_base_leve(
                Path(args.cache) if args.cache else None
            )
            metadados = validar_base_leve(destino)
            print(
                json.dumps(
                    {
                        "cache": str(destino),
                        "anos_censo": metadados.get("anos_censo"),
                        "anos_ideb": metadados.get("anos_ideb"),
                        "anos_rendimento": metadados.get("anos_rendimento"),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
    except ErroBaseLeve as erro:
        print(f"Erro: {erro.mensagem}\n{erro.instrucao}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
