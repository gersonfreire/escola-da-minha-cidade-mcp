"""Consultas sobre a base local: completa do pipeline ou leve.

Dezessete ferramentas: escolas da cidade, ficha da escola, busca
nacional por nome da escola, comparar escolas pelo nome com roteiro
de visita para famílias, escolas que mais avançaram na cidade entre
os dois ciclos mais recentes do IDEB (com cobertura, denominador e
contexto, sem ranking), escolas sem itens essenciais declarados na
cidade (lista citável com denominador, sem declaração separada de
'não tem'), tamanho das turmas na cidade (distribuição entre escolas
da média de alunos por turma, com mediana, faixas e denominador),
inclusão e educação especial na cidade (matrículas de educação
especial em classe comum e exclusiva, AEE e acessibilidade, só
agregados com denominador), IDEB da cidade,
evolução do IDEB entre ciclos, rendimento escolar da cidade
(aprovação, reprovação e abandono), infraestrutura escolar, raio-x da
educação da cidade (combinada), comparar a educação entre cidades,
pressão por vagas da cidade, caminho do aluno na cidade e
cobertura/metodologia. Convenções da casa:
bloco `fonte` em toda resposta (inclusive erro), ano do dado declarado,
denominador explícito em todo percentual, faltante dito como faltante
(nunca zero), ordenação neutra por nome — nenhum ranking de qualidade —
e escola paralisada/extinta nunca listada como aberta.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Callable

from . import __version__, base_leve
from .config import Config
from .fonte import LIMITACOES, cruzamento_sugerido, montar_fonte
from .ingestao import COLUNAS_INFRAESTRUTURA, DESTINO_PADRAO
from .municipios import (
    UFS,
    Municipio,
    candidatos_por_nome,
    municipio_por_codigo,
    normalizar_nome,
)

ETAPAS = {
    "creche": ("Creche", "matriculas_creche"),
    "pre_escola": ("Pré-escola", "matriculas_pre_escola"),
    "anos_iniciais": ("Ensino fundamental — anos iniciais", "matriculas_anos_iniciais"),
    "anos_finais": ("Ensino fundamental — anos finais", "matriculas_anos_finais"),
    "ensino_medio": ("Ensino médio", "matriculas_ensino_medio"),
    "eja": ("Educação de jovens e adultos (EJA)", "matriculas_eja"),
}
_APELIDOS_ETAPA = {
    "fundamental_anos_iniciais": "anos_iniciais",
    "fundamental_anos_finais": "anos_finais",
    "fundamental": None,  # ambíguo: anos iniciais ou finais
    "medio": "ensino_medio",
    "infantil": None,
}
REDES = ("federal", "estadual", "municipal", "privada")
ROTULOS_INFRAESTRUTURA = {
    "biblioteca": "Biblioteca",
    "laboratorio_informatica": "Laboratório de informática",
    "laboratorio_ciencias": "Laboratório de ciências",
    "quadra_esportes": "Quadra de esportes",
    "internet": "Acesso à internet",
    "banda_larga": "Internet banda larga",
    "agua_potavel": "Água potável",
    "banheiro_acessivel": "Banheiro acessível",
    "acessibilidade_corrimao": "Acessibilidade — corrimão e guarda-corpos",
    "acessibilidade_elevador": "Acessibilidade — elevador",
    "acessibilidade_pisos_tateis": "Acessibilidade — pisos táteis",
    "acessibilidade_vao_livre": "Acessibilidade — portas com vão livre",
    "acessibilidade_rampas": "Acessibilidade — rampas",
    "acessibilidade_sinal_sonoro": "Acessibilidade — sinalização sonora",
    "acessibilidade_sinal_tatil": "Acessibilidade — sinalização tátil",
    "acessibilidade_sinal_visual": "Acessibilidade — sinalização visual",
    "acessibilidade_inexistente": "Sem nenhum recurso de acessibilidade listado",
    "sala_recursos_aee": "Sala de recursos multifuncionais para o AEE",
    "classe_especial_exclusiva": "Classe especial exclusiva",
    "material_pedagogico_educacao_especial": (
        "Materiais pedagógicos para a educação especial"
    ),
}
LIMITE_MAXIMO = 200


class _ErroConsulta(Exception):
    def __init__(self, mensagem: str, **extras: Any) -> None:
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.extras = extras


def _instrucao_atualizar() -> str:
    return (
        "Rode `escola-da-minha-cidade-atualizar` para baixar os arquivos "
        f"oficiais do INEP e gerar a base completa em {DESTINO_PADRAO}, ou "
        "aponte a variável de ambiente ESCOLA_DA_MINHA_CIDADE_BASE para "
        "uma base já gerada. O download é grande (Censo, IDEB e taxas "
        "somam cerca de 840 MB na edição de 2025) e retomável. Sem a "
        "base completa, a primeira consulta de cidade baixa uma única "
        "vez a base leve por município com diretório de busca por "
        "nome (asset da release, "
        "com SHA-256 conferido) para o cache local; "
        "ESCOLA_DA_MINHA_CIDADE_BASE_LEVE=0 desliga esse download."
    )


class _Base:
    """Conexão somente leitura com a base local e seus metadados.

    Dois tipos: `completa` (pipeline, com linha por escola) e `leve`
    (agregados por município/rede/etapa e diretório leve de busca por
    nome, baixada na primeira consulta). O tipo é detectado pelas
    tabelas/metadados e declarado
    em toda resposta, no bloco `fonte.base`.
    """

    def __init__(self, caminho_base: Path | None) -> None:
        if caminho_base is not None:
            caminho = Path(caminho_base)
            if not caminho.is_file():
                raise _ErroConsulta(
                    f"A base de escolas configurada não existe: {caminho}.",
                    instrucao=_instrucao_atualizar(),
                )
        elif DESTINO_PADRAO.is_file():
            caminho = DESTINO_PADRAO
        elif base_leve.cache_valido() is not None:
            caminho = base_leve.caminho_cache()
        else:
            raise _ErroConsulta(
                "A base de escolas ainda não foi gerada neste servidor, "
                "então não há escola nem IDEB para consultar.",
                instrucao=_instrucao_atualizar(),
            )
        self.caminho = caminho
        try:
            self.conexao = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)
            self.conexao.row_factory = sqlite3.Row
            tabelas = {
                linha[0]
                for linha in self.conexao.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            self.tabelas = tabelas
            self.tipo = (
                "leve"
                if "escolas_municipio" in tabelas and "escolas" not in tabelas
                else "completa"
            )

            def contar(tabela: str) -> int:
                if tabela not in tabelas:
                    return 0
                return self.conexao.execute(
                    f"SELECT COUNT(*) FROM {tabela}"
                ).fetchone()[0]

            total_escolas = contar(
                "escolas_municipio" if self.tipo == "leve" else "escolas"
            )
            total_ideb = contar("ideb_municipio")
            # Base parcial só com as taxas (carga --sem-censo --sem-ideb)
            # é consultável; base antiga sem a tabela conta zero aqui.
            total_rendimento = contar("rendimento_municipio")
        except sqlite3.Error as erro:
            raise _ErroConsulta(
                f"A base de escolas em {caminho} não pôde ser lida ({erro}).",
                instrucao=_instrucao_atualizar(),
            ) from erro
        if not total_escolas and not total_ideb and not total_rendimento:
            self.conexao.close()
            raise _ErroConsulta(
                f"A base de escolas em {caminho} está vazia.",
                instrucao=_instrucao_atualizar(),
            )
        try:
            self.metadados: dict[str, Any] = {
                chave: json.loads(valor)
                for chave, valor in self.conexao.execute(
                    "SELECT chave, valor FROM metadados"
                )
            }
        except sqlite3.Error:
            self.metadados = {}

    @property
    def leve(self) -> bool:
        return self.tipo == "leve"

    def colunas(self, tabela: str) -> set[str]:
        """Colunas de uma tabela, para declarar lacuna de base antiga.

        Asset leve anterior à comparação de escolas tem o diretório de
        busca sem docentes/turmas/infraestrutura; a ausência da coluna
        é lacuna da base, não faltante da fonte, e sai declarada como
        tal em vez de virar zero ou "não tem".
        """
        cache = getattr(self, "_cache_colunas", None)
        if cache is None:
            cache = self._cache_colunas = {}
        if tabela not in cache:
            cache[tabela] = {
                linha[1]
                for linha in self.conexao.execute(
                    f"PRAGMA table_info({tabela})"
                )
            }
        return cache[tabela]

    def descricao(self) -> dict[str, Any]:
        """Qual base respondeu e as edições nela, para `fonte.base`."""
        anos_rendimento = self.anos_rendimento()
        descricao: dict[str, Any] = {
            "tipo": self.tipo,
            "rotulo": (
                "base leve por município/rede/etapa com diretório de "
                "busca por nome (asset da release, cache local)"
                if self.leve
                else "base completa local do pipeline "
                "(escola-da-minha-cidade-atualizar)"
            ),
            "edicoes": {
                "anos_censo": self.anos_censo(),
                "ano_ideb_mais_recente": self.ano_ideb(),
                "anos_rendimento": anos_rendimento,
            },
        }
        if self.metadados.get("gerada_em"):
            descricao["gerada_em"] = self.metadados["gerada_em"]
        return descricao

    def exigir_completa(self, ferramenta: str, motivo: str) -> None:
        """Recusa clara, na base leve, do que exige linha por escola."""
        if self.leve:
            raise _ErroConsulta(
                f"{ferramenta} exige a base completa: {motivo}. A base "
                "leve tem agregados por município/rede/etapa e o "
                "diretório leve de busca por nome, mas não a linha "
                "completa de cada escola; nenhum número é estimado a "
                "partir dela.",
                instrucao=_instrucao_atualizar(),
            )

    def fechar(self) -> None:
        self.conexao.close()

    def anos_censo(self) -> list[int]:
        tabela = "escolas_municipio" if self.leve else "escolas"
        if tabela not in self.tabelas:
            return []
        return [
            linha[0]
            for linha in self.conexao.execute(
                f"SELECT DISTINCT ano_censo FROM {tabela} ORDER BY ano_censo"
            )
        ]

    def ano_censo(self, pedido: int) -> int:
        anos = self.anos_censo()
        if not anos:
            raise _ErroConsulta(
                "A base local não tem o Censo Escolar carregado.",
                instrucao=_instrucao_atualizar(),
            )
        if pedido:
            if pedido not in anos:
                raise _ErroConsulta(
                    f"A base local não tem o Censo de {pedido}; "
                    f"anos disponíveis: {anos}."
                )
            return pedido
        return anos[-1]

    def ano_ideb(self) -> int | None:
        if "ideb_municipio" not in self.tabelas:
            return None
        linha = self.conexao.execute("SELECT MAX(ano) FROM ideb_municipio").fetchone()
        return linha[0] if linha else None

    def anos_rendimento(self) -> list[int]:
        """Anos das taxas na base; base antiga sem a tabela devolve []."""
        if "rendimento_municipio" not in self.tabelas:
            return []
        return [
            linha[0]
            for linha in self.conexao.execute(
                "SELECT DISTINCT ano FROM rendimento_municipio ORDER BY ano"
            )
        ]


def _resolver_caminho(caminho_base: Path | None) -> Path | None:
    """Resolve qual base responde, baixando a leve uma única vez.

    Precedência: caminho explícito/configurado, base completa em
    `dados/escolas.db`, cache da base leve e, só então, o download do
    asset da release (uma vez; depois fica em cache). Caminho explícito
    inexistente não dispara download: o erro é do caminho apontado.
    Falha de download vira _ErroConsulta com o caminho manual.
    """
    if caminho_base is not None:
        return Path(caminho_base)
    configurado = _caminho_da_config()
    if configurado is not None:
        return configurado
    if DESTINO_PADRAO.is_file():
        return DESTINO_PADRAO
    cache = base_leve.cache_valido()
    if cache is not None:
        return cache
    if not base_leve.base_leve_ativada():
        return None
    try:
        return base_leve.garantir_base_leve()
    except base_leve.ErroBaseLeve as erro:
        raise _ErroConsulta(
            "A primeira consulta tentou baixar a base leve "
            f"e não conseguiu: {erro.mensagem}",
            instrucao=erro.instrucao,
            base_leve={
                "url_manifesto": base_leve.url_manifesto(),
                "url_asset": base_leve.url_asset(),
                "cache": str(base_leve.caminho_cache()),
            },
        ) from erro


def _declarar_base(resposta: dict[str, Any], base: _Base) -> dict[str, Any]:
    fonte = resposta.get("fonte")
    if isinstance(fonte, dict) and "base" not in fonte:
        fonte["base"] = base.descricao()
    return resposta


def _com_base(
    caminho_base: Path | None, funcao: Callable[[_Base], dict[str, Any]]
) -> dict[str, Any]:
    try:
        caminho = _resolver_caminho(caminho_base)
        base = _Base(caminho)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}
    try:
        return _declarar_base(funcao(base), base)
    except _ErroConsulta as erro:
        return _declarar_base(
            {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()},
            base,
        )
    finally:
        base.fechar()


def _resolver_ou_erro(
    caminho_base: Path | None,
) -> tuple[Path | None, dict[str, Any] | None]:
    """Resolução única para as ferramentas compostas.

    Sem isso, raio-x/comparar tentariam baixar a base leve uma vez por
    seção/cidade quando o download falha.
    """
    try:
        return _resolver_caminho(caminho_base), None
    except _ErroConsulta as erro:
        return None, {
            "erro": erro.mensagem,
            **erro.extras,
            "fonte": montar_fonte(),
        }


def _base_da_fonte(resposta: dict[str, Any]) -> dict[str, Any] | None:
    fonte = resposta.get("fonte")
    if isinstance(fonte, dict):
        base = fonte.get("base")
        if isinstance(base, dict):
            return base
    return None


def _caminho_da_config() -> Path | None:
    return Config.do_ambiente().caminho_base


# ---------------------------------------------------------------- parâmetros


def _resolver_municipio(cidade: str, uf: str, codigo_ibge: str) -> Municipio:
    codigo = re.sub(r"\D", "", codigo_ibge or "")
    if codigo:
        municipio = municipio_por_codigo(codigo)
        if municipio is None:
            raise _ErroConsulta(
                f"Código IBGE não encontrado na lista de municípios: {codigo}."
            )
        return municipio
    if not (cidade or "").strip():
        raise _ErroConsulta(
            "Informe a cidade (com a UF, se o nome se repetir) ou o código "
            "IBGE do município."
        )
    candidatos = candidatos_por_nome(cidade, uf or None)
    if not candidatos:
        onde = f"{cidade}/{uf.upper()}" if uf else cidade
        raise _ErroConsulta(
            f"Município não encontrado: {onde}. Confira a grafia ou informe "
            "o código IBGE de 7 dígitos."
        )
    if len(candidatos) > 1:
        raise _ErroConsulta(
            f"Há {len(candidatos)} municípios chamados {cidade}; informe a UF.",
            candidatos=[
                {"nome": m.nome, "uf": m.uf, "codigo_ibge": m.codigo_ibge}
                for m in candidatos
            ],
        )
    return candidatos[0]


def _resolver_rede(rede: str) -> str | None:
    texto = normalizar_nome(rede or "").lower()
    if not texto:
        return None
    if texto == "publica":
        return "publica"
    if texto in REDES:
        return texto
    raise _ErroConsulta(
        f"Rede desconhecida: {rede!r}. Use federal, estadual, municipal, "
        "privada ou publica."
    )


def _resolver_etapa(etapa: str) -> str | None:
    texto = normalizar_nome(etapa or "").lower().replace(" ", "_")
    if not texto:
        return None
    if texto in ETAPAS:
        return texto
    if texto in _APELIDOS_ETAPA and _APELIDOS_ETAPA[texto]:
        return _APELIDOS_ETAPA[texto]
    raise _ErroConsulta(
        f"Etapa desconhecida: {etapa!r}. Use creche, pre_escola, "
        "anos_iniciais, anos_finais, ensino_medio ou eja."
    )


def _bloco_municipio(municipio: Municipio) -> dict[str, Any]:
    return {
        "nome": municipio.nome,
        "uf": municipio.uf,
        "codigo_ibge": municipio.codigo_ibge,
    }


def _etapas_da_escola(escola: dict[str, Any]) -> list[str]:
    """Etapas com matrícula declarada maior que zero.

    As bandeiras de etapa saíram da tabela de escola em 2025; a etapa é
    derivada das matrículas agregadas, e o método vai declarado na
    resposta. Matrícula faltante não vira etapa nem ausência de etapa.
    """
    return [
        etapa
        for etapa, (_, campo) in ETAPAS.items()
        if (escola.get(campo) or 0) > 0
    ]


def _infra_resumida(escola: dict[str, Any]) -> dict[str, Any]:
    itens = ("biblioteca", "laboratorio_informatica", "laboratorio_ciencias",
             "quadra_esportes", "internet", "banheiro_acessivel")
    return {
        item: (
            None
            if escola.get(f"infra_{item}") is None
            else bool(escola[f"infra_{item}"])
        )
        for item in itens
    }


def _escola_resumida(escola: dict[str, Any]) -> dict[str, Any]:
    return {
        "codigo_inep": escola["codigo_inep"],
        "nome": escola["nome"],
        "rede": escola["rede"],
        "localizacao": escola["localizacao"],
        "etapas": _etapas_da_escola(escola),
        "matriculas": {
            "total": escola["matriculas_total"],
            **{
                etapa: escola[campo]
                for etapa, (_, campo) in ETAPAS.items()
            },
        },
        "docentes": escola["docentes"],
        "turmas": escola["turmas"],
        "infraestrutura_resumida": _infra_resumida(escola),
    }


# ---------------------------------------------------------------- escolas da cidade


def _linhas_agregado(
    base: _Base,
    municipio: Municipio,
    rede_ok: str | None,
    recorte: str,
    ano: int,
) -> list[dict[str, Any]]:
    """Linhas agregadas da base leve para município/rede/recorte."""
    condicoes = ["ano_censo = ?", "codigo_ibge = ?", "etapa_recorte = ?"]
    parametros: list[Any] = [ano, municipio.codigo_ibge, recorte]
    if rede_ok == "publica":
        condicoes.append("rede IN ('federal', 'estadual', 'municipal')")
    elif rede_ok:
        condicoes.append("rede = ?")
        parametros.append(rede_ok)
    return [
        dict(linha)
        for linha in base.conexao.execute(
            "SELECT * FROM escolas_municipio WHERE "
            + " AND ".join(condicoes)
            + " ORDER BY rede",
            parametros,
        )
    ]


def _soma_agregada(
    linhas: list[dict[str, Any]], campo: str
) -> int | None:
    """Soma dos agregados; sem nenhum valor declarado, None (não zero)."""
    valores = [linha[campo] for linha in linhas if linha.get(campo) is not None]
    return sum(valores) if valores else None


def _escolas_da_cidade_leve(
    base: _Base,
    municipio: Municipio,
    rede_ok: str | None,
    etapa_ok: str | None,
    ano_censo: int,
) -> dict[str, Any]:
    """Resumo da cidade a partir dos agregados da base leve.

    Mesmo resumo da base completa, sem a lista nominal de escolas da
    cidade — o diretório leve serve à busca por nome, não à listagem —
    e isso vai declarado.
    """
    ano = base.ano_censo(ano_censo)
    linhas = _linhas_agregado(
        base, municipio, rede_ok, etapa_ok or "todas", ano
    )
    total = sum(linha["escolas"] for linha in linhas)
    por_rede = {
        (linha["rede"] or "sem_rede_declarada"): linha["escolas"]
        for linha in linhas
        if linha["escolas"]
    }
    por_etapa = {}
    for chave, (rotulo, _campo) in ETAPAS.items():
        escolas_com_etapa = sum(
            linha[f"escolas_com_{chave}"] or 0 for linha in linhas
        )
        por_etapa[chave] = {
            "rotulo": rotulo,
            "escolas": escolas_com_etapa,
            # Sem escola oferecendo a etapa, matrícula zero é zero de
            # verdade (como na base completa), não faltante.
            "matriculas": (
                _soma_agregada(linhas, f"matriculas_{chave}_soma")
                if escolas_com_etapa
                else 0
            ),
        }
    sem_matriculas = sum(
        linha["matriculas_total_escolas_sem"] or 0 for linha in linhas
    )
    alertas = [
        "Resposta da base leve por município/rede/etapa: o resumo é "
        "o mesmo da base completa, mas a lista nominal de escolas da "
        "cidade e a ficha completa de cada escola exigem a base "
        "completa do pipeline (`escola-da-minha-cidade-atualizar`); "
        "para achar uma escola pelo nome, use buscar_escola_por_nome."
    ]
    if sem_matriculas:
        alertas.append(
            f"{sem_matriculas} escola(s) sem matrículas declaradas no "
            "Censo; o total soma só as declaradas."
        )
    return {
        "municipio": _bloco_municipio(municipio),
        "ano_censo": ano,
        "filtro": {
            "situacao": "em_atividade",
            "rede": rede_ok,
            "etapa": etapa_ok,
        },
        "total_escolas": total,
        "escolas_retornadas": 0,
        "pode_haver_mais": False,
        "lista_escolas_disponivel": False,
        "resumo": {
            "por_rede": por_rede,
            "por_etapa": por_etapa,
            "matriculas_total": _soma_agregada(linhas, "matriculas_total_soma"),
            "docentes_total": _soma_agregada(linhas, "docentes_soma"),
            "turmas_total": _soma_agregada(linhas, "turmas_soma"),
            "escolas_sem_matriculas_declaradas": sem_matriculas,
            "escolas_sem_docentes_declarados": sum(
                linha["docentes_escolas_sem"] or 0 for linha in linhas
            ),
            "escolas_sem_turmas_declaradas": sum(
                linha["turmas_escolas_sem"] or 0 for linha in linhas
            ),
        },
        "escolas": [],
        "alertas": alertas,
        "parcial": True,
        "parcial_motivos": [
            "base leve: sem lista nominal de escolas da cidade "
            "(resumo completo por rede e etapa)"
        ],
        "fonte": montar_fonte(
            ano_censo=ano,
            amostra=total,
            metodo=(
                "Agregados por município/rede/etapa da base leve, "
                "gerados das escolas em atividade do Censo Escolar. "
                "Etapa derivada de matrículas declaradas maiores que "
                "zero. Docente que trabalha em duas escolas conta nas "
                "duas. Soma sem nenhum valor declarado é faltante, "
                "nunca zero."
            ),
        ),
    }


def escolas_da_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
    limite: int = 50,
    ano_censo: int = 0,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Escolas em atividade do município, por rede e etapa, ordem neutra."""
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
        etapa_ok = _resolver_etapa(etapa)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}
    limite_ok = max(1, min(int(limite or 50), LIMITE_MAXIMO))

    def consultar(base: _Base) -> dict[str, Any]:
        if base.leve:
            return _escolas_da_cidade_leve(
                base, municipio, rede_ok, etapa_ok, ano_censo
            )
        ano = base.ano_censo(ano_censo)
        condicoes = ["ano_censo = ?", "codigo_ibge = ?", "situacao = 'em_atividade'"]
        parametros: list[Any] = [ano, municipio.codigo_ibge]
        if rede_ok == "publica":
            condicoes.append("rede IN ('federal', 'estadual', 'municipal')")
        elif rede_ok:
            condicoes.append("rede = ?")
            parametros.append(rede_ok)
        if etapa_ok:
            condicoes.append(f"{ETAPAS[etapa_ok][1]} > 0")
        onde = " AND ".join(condicoes)
        linhas = [
            dict(linha)
            for linha in base.conexao.execute(
                f"SELECT * FROM escolas WHERE {onde} ORDER BY nome, codigo_inep",
                parametros,
            )
        ]
        total = len(linhas)
        retornadas = linhas[:limite_ok]

        por_rede: dict[str, int] = {}
        for escola in linhas:
            chave = escola["rede"] or "sem_rede_declarada"
            por_rede[chave] = por_rede.get(chave, 0) + 1
        por_etapa = {}
        for chave, (rotulo, campo) in ETAPAS.items():
            com_etapa = [e for e in linhas if (e.get(campo) or 0) > 0]
            por_etapa[chave] = {
                "rotulo": rotulo,
                "escolas": len(com_etapa),
                "matriculas": sum(e[campo] for e in com_etapa),
            }

        def soma(campo: str) -> tuple[int | None, int]:
            valores = [e[campo] for e in linhas if e.get(campo) is not None]
            return (sum(valores) if valores else None, len(linhas) - len(valores))

        matriculas_total, sem_matriculas = soma("matriculas_total")
        docentes_total, sem_docentes = soma("docentes")
        turmas_total, sem_turmas = soma("turmas")
        alertas = []
        if sem_matriculas:
            alertas.append(
                f"{sem_matriculas} escola(s) sem matrículas declaradas no "
                "Censo; o total soma só as declaradas."
            )
        if total > limite_ok:
            alertas.append(
                f"Lista truncada em {limite_ok} de {total} escolas; "
                "aumente o limite ou filtre por rede/etapa."
            )
        resposta: dict[str, Any] = {
            "municipio": _bloco_municipio(municipio),
            "ano_censo": ano,
            "filtro": {
                "situacao": "em_atividade",
                "rede": rede_ok,
                "etapa": etapa_ok,
            },
            "total_escolas": total,
            "escolas_retornadas": len(retornadas),
            "pode_haver_mais": total > limite_ok,
            "resumo": {
                "por_rede": por_rede,
                "por_etapa": por_etapa,
                "matriculas_total": matriculas_total,
                "docentes_total": docentes_total,
                "turmas_total": turmas_total,
                "escolas_sem_matriculas_declaradas": sem_matriculas,
                "escolas_sem_docentes_declarados": sem_docentes,
                "escolas_sem_turmas_declaradas": sem_turmas,
            },
            "escolas": [_escola_resumida(escola) for escola in retornadas],
            "alertas": alertas,
            "fonte": montar_fonte(
                ano_censo=ano,
                amostra=total,
                metodo=(
                    "Escolas em atividade do Censo Escolar, ordenadas por "
                    "nome (ordem neutra, sem ranking). Etapa derivada de "
                    "matrículas declaradas maiores que zero. Docente que "
                    "trabalha em duas escolas conta nas duas."
                ),
            ),
        }
        if total > limite_ok:
            resposta["parcial"] = True
            resposta["parcial_motivos"] = [
                f"lista truncada em {limite_ok} de {total} escolas"
            ]
        return resposta

    try:
        return _com_base(
            caminho_base if caminho_base is not None else _caminho_da_config(),
            consultar,
        )
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}


# ---------------------------------------------------------------- ficha da escola


def _ideb_da_escola(base: _Base, codigo_inep: str) -> dict[str, Any]:
    etapas: dict[str, Any] = {}
    for etapa in ("anos_iniciais", "anos_finais", "ensino_medio"):
        linhas = [
            dict(linha)
            for linha in base.conexao.execute(
                "SELECT ano, ideb, indicador_rendimento, nota_saeb_media "
                "FROM ideb_escola WHERE codigo_inep = ? AND etapa = ? "
                "ORDER BY ano",
                (codigo_inep, etapa),
            )
        ]
        if linhas:
            etapas[etapa] = {
                "rotulo": ETAPAS[etapa][0],
                "serie": linhas,
                "ultimo_ano_com_ideb": max(
                    (linha["ano"] for linha in linhas if linha["ideb"] is not None),
                    default=None,
                ),
            }
    return etapas


def ficha_da_escola(
    codigo_inep: str = "",
    nome: str = "",
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    ano_censo: int = 0,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Uma escola pelo código INEP ou por nome+cidade, com IDEB quando houver."""
    codigo = re.sub(r"\D", "", codigo_inep or "")
    if not codigo and not (nome or "").strip():
        return {
            "erro": "Informe o código INEP da escola ou o nome com a cidade.",
            "fonte": montar_fonte(),
        }

    def consultar(base: _Base) -> dict[str, Any]:
        base.exigir_completa(
            "A ficha da escola",
            "ela mostra uma escola nomeada, com matrículas, docentes, "
            "turmas, infraestrutura e IDEB da escola",
        )
        ano = base.ano_censo(ano_censo)
        if codigo:
            linhas = [
                dict(linha)
                for linha in base.conexao.execute(
                    "SELECT * FROM escolas WHERE ano_censo = ? AND codigo_inep = ?",
                    (ano, codigo),
                )
            ]
            if not linhas:
                raise _ErroConsulta(
                    f"Escola com código INEP {codigo} não encontrada no "
                    f"Censo de {ano} da base local."
                )
            escola = linhas[0]
        else:
            municipio = _resolver_municipio(cidade, uf, codigo_ibge)
            alvo = normalizar_nome(nome)
            candidatas = [
                dict(linha)
                for linha in base.conexao.execute(
                    "SELECT * FROM escolas WHERE ano_censo = ? AND codigo_ibge = ? "
                    "ORDER BY nome, codigo_inep",
                    (ano, municipio.codigo_ibge),
                )
                if alvo in normalizar_nome(linha["nome"] or "")
            ]
            if not candidatas:
                raise _ErroConsulta(
                    f"Nenhuma escola com {nome!r} no nome em "
                    f"{municipio.nome}/{municipio.uf} no Censo de {ano}."
                )
            if len(candidatas) > 1:
                return {
                    "ambiguo": True,
                    "municipio": _bloco_municipio(municipio),
                    "ano_censo": ano,
                    "candidatos": [
                        {
                            "codigo_inep": candidata["codigo_inep"],
                            "nome": candidata["nome"],
                            "rede": candidata["rede"],
                            "situacao": candidata["situacao"],
                        }
                        for candidata in candidatas[:LIMITE_MAXIMO]
                    ],
                    "total_candidatos": len(candidatas),
                    "instrucao": (
                        "Nome ambíguo: peça o código INEP ou refine o nome; "
                        "nenhuma escola foi escolhida no escuro."
                    ),
                    "fonte": montar_fonte(ano_censo=ano, amostra=len(candidatas)),
                }
            escola = candidatas[0]

        municipio = municipio_por_codigo(escola["codigo_ibge"]) or Municipio(
            codigo_ibge=escola["codigo_ibge"],
            nome=escola["municipio"] or "",
            uf=escola["uf"] or "",
        )
        matriculas = escola["matriculas_total"]
        turmas = escola["turmas"]
        alunos_por_turma = (
            round(matriculas / turmas, 2)
            if matriculas is not None and turmas
            else None
        )
        ideb = _ideb_da_escola(base, escola["codigo_inep"])
        alertas = []
        if escola["situacao"] != "em_atividade":
            alertas.append(
                f"Escola {escola['situacao'].replace('_', ' ')} no Censo de "
                f"{ano}: não é uma escola aberta."
            )
        if not ideb:
            alertas.append(
                "Sem IDEB divulgado para esta escola nos arquivos da base; "
                "ausência de IDEB não é zero nem nota baixa."
            )
        return {
            "municipio": _bloco_municipio(municipio),
            "ano_censo": ano,
            "escola": {
                **_escola_resumida(escola),
                "situacao": escola["situacao"],
                "alunos_por_turma": alunos_por_turma,
                "alunos_por_turma_metodo": (
                    "matrículas totais divididas pelas turmas declaradas"
                    if alunos_por_turma is not None
                    else "indisponível: matrículas ou turmas não declaradas"
                ),
                "infraestrutura": {
                    item: (
                        None
                        if escola.get(f"infra_{item}") is None
                        else bool(escola[f"infra_{item}"])
                    )
                    for item in COLUNAS_INFRAESTRUTURA
                    if f"infra_{item}" in escola
                },
            },
            "ideb": ideb,
            "alertas": alertas,
            "fonte": montar_fonte(
                ano_censo=ano,
                ano_ideb=base.ano_ideb(),
                amostra=1,
                metodo=(
                    "Ficha do Censo Escolar do ano declarado, com a série "
                    "do IDEB da escola quando divulgada. IDEB reflete "
                    "contexto socioeconômico e participação, não só a escola."
                ),
            ),
        }

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- busca por nome

_ETAPAS_FICHA_SIMPLES = ("anos_iniciais", "anos_finais", "ensino_medio")
_LIMITE_BUSCA_PADRAO = 20


def _candidatas_busca(
    base: _Base,
    ano: int,
    termos: list[str],
    municipio: Municipio | None,
    uf_ok: str,
    rede_ok: str | None,
) -> list[dict[str, Any]]:
    """Escolas em atividade com todos os termos do nome, nas duas bases.

    Mesmo formato dos dois lados, para a ficha simples sair idêntica:
    identificação, município/UF, rede, localização, matrículas como
    declaradas e IDEB mais recente divulgado por etapa (com o ano).
    Na leve, o diretório já guarda o nome normalizado e o pré-filtro é
    SQL; na completa, a varredura normaliza o nome de cada escola em
    atividade (a fonte não guarda nome normalizado) e o IDEB recente
    só é buscado depois, para as escolas retornadas.
    """
    condicoes: list[str] = []
    parametros: list[Any] = []
    if municipio is not None:
        condicoes.append("codigo_ibge = ?")
        parametros.append(municipio.codigo_ibge)
    elif uf_ok:
        condicoes.append("uf = ?")
        parametros.append(uf_ok)
    if rede_ok == "publica":
        condicoes.append("rede IN ('federal', 'estadual', 'municipal')")
    elif rede_ok:
        condicoes.append("rede = ?")
        parametros.append(rede_ok)
    onde = (" AND " + " AND ".join(condicoes)) if condicoes else ""

    if base.leve:
        if base_leve.TABELA_BUSCA not in base.tabelas:
            raise _ErroConsulta(
                "A base leve em cache é antiga e ainda não tem o "
                "diretório de busca por nome, então não há como achar "
                "a escola pelo nome a partir dela; nenhum resultado é "
                "estimado dos agregados por município.",
                instrucao=(
                    "Apague o cache da base leve "
                    f"({base_leve.caminho_cache()}) para baixar o asset "
                    "mais recente na próxima consulta — se o asset "
                    "publicado ainda for o antigo, a busca por nome só "
                    "vem com o asset da próxima release. Enquanto isso, "
                    + _instrucao_atualizar()
                ),
            )
        # Termos normalizados são alfanuméricos: LIKE sem curinga do
        # usuário, um por termo, todos precisam aparecer.
        filtro_nome = "".join(
            " AND nome_normalizado LIKE ?" for _termo in termos
        )
        linhas = [
            dict(linha)
            for linha in base.conexao.execute(
                "SELECT * FROM escolas_busca WHERE ano_censo = ?"
                + onde
                + filtro_nome,
                [ano, *parametros, *[f"%{termo}%" for termo in termos]],
            )
        ]
        for linha in linhas:
            # Asset anterior à comparação não tem estas colunas: o
            # campo entra faltante e quem compara declara a lacuna da
            # base (ver comparar_escolas_da_familia), sem virar zero.
            for coluna in base_leve.COLUNAS_BUSCA_COMPARACAO:
                linha.setdefault(coluna, None)
            linha["ideb_recente"] = {
                etapa: (
                    (linha[f"ideb_{etapa}_ano"], linha[f"ideb_{etapa}"])
                    if linha[f"ideb_{etapa}"] is not None
                    else None
                )
                for etapa in _ETAPAS_FICHA_SIMPLES
            }
        return linhas

    campos_matricula = ["matriculas_total"] + [
        campo for _rotulo, campo in ETAPAS.values()
    ]
    colunas_escola = base.colunas("escolas")
    campos_comparacao = [
        coluna
        for coluna in base_leve.COLUNAS_BUSCA_EXTRA
        if coluna in colunas_escola
    ]
    colunas = [
        "codigo_inep", "nome", "codigo_ibge", "municipio", "uf", "rede",
        "localizacao", *campos_matricula, *campos_comparacao,
    ]
    achadas: list[dict[str, Any]] = []
    for linha in base.conexao.execute(
        f"SELECT {', '.join(colunas)} FROM escolas "
        "WHERE ano_censo = ? AND situacao = 'em_atividade'" + onde,
        [ano, *parametros],
    ):
        normalizado = normalizar_nome(linha[1] or "")
        if all(termo in normalizado for termo in termos):
            escola = dict(zip(colunas, linha))
            for coluna in base_leve.COLUNAS_BUSCA_COMPARACAO:
                escola.setdefault(coluna, None)
            escola["nome_normalizado"] = normalizado
            escola["ideb_recente"] = {
                etapa: None for etapa in _ETAPAS_FICHA_SIMPLES
            }
            achadas.append(escola)
    return achadas


def _preencher_ideb_recente(
    base: _Base, escolas: list[dict[str, Any]]
) -> None:
    """IDEB mais recente divulgado das escolas retornadas (base completa).

    Na leve o diretório já traz o IDEB recente; aqui a busca é só para
    as escolas da página retornada, não para o país inteiro.
    """
    if base.leve or not escolas or "ideb_escola" not in base.tabelas:
        return
    codigos = [escola["codigo_inep"] for escola in escolas]
    marcadores = ", ".join("?" for _codigo in codigos)
    recente: dict[str, dict[str, tuple[int, float]]] = {}
    for linha in base.conexao.execute(
        "SELECT codigo_inep, etapa, ano, ideb FROM ideb_escola "
        f"WHERE ideb IS NOT NULL AND codigo_inep IN ({marcadores}) "
        "ORDER BY codigo_inep, etapa, ano",
        codigos,
    ):
        # Ordenado por ano: a última linha de cada etapa é a mais
        # recente com IDEB divulgado.
        recente.setdefault(linha[0], {})[linha[1]] = (linha[2], linha[3])
    for escola in escolas:
        da_escola = recente.get(escola["codigo_inep"], {})
        escola["ideb_recente"] = {
            etapa: da_escola.get(etapa) for etapa in _ETAPAS_FICHA_SIMPLES
        }


def _rendimento_da_ficha(
    base: _Base, escola: dict[str, Any], etapas: list[str]
) -> dict[str, Any]:
    """Rendimento do município/rede/etapa, rotulado como agregado.

    A fonte das taxas é por município, não por escola: a ficha simples
    mostra a taxa da rede da escola no município dela, dizendo isso —
    nunca como se fosse a taxa da escola. Taxa faltante sai sem o
    campo e com o motivo, nunca zero.
    """
    etapas_rendimento = [e for e in etapas if e in _ETAPAS_FICHA_SIMPLES]
    if not etapas_rendimento:
        return {
            "motivo": (
                "taxas de rendimento só existem para anos iniciais, "
                "anos finais e ensino médio; a(s) etapa(s) desta "
                "escola ficam fora do cálculo da fonte"
            )
        }
    anos = base.anos_rendimento()
    if not anos or "rendimento_municipio" not in base.tabelas:
        return {
            "motivo": (
                "a base local ainda não tem as taxas de rendimento "
                "carregadas; ausência não é zero"
            )
        }
    ano = anos[-1]
    rede = escola.get("rede")
    resultado: dict[str, Any] = {
        "escopo": (
            "município e rede da escola (agregado oficial do INEP; "
            "não é a taxa desta escola)"
        ),
        "ano": ano,
        "rede": rede,
        "denominador": "matrículas com situação informada",
        "etapas": {},
    }
    for etapa in etapas_rendimento:
        linha = None
        if rede:
            linha = base.conexao.execute(
                "SELECT taxa_aprovacao, taxa_reprovacao, taxa_abandono, "
                "taxa_nao_resposta FROM rendimento_municipio "
                "WHERE ano = ? AND codigo_ibge = ? AND rede = ? "
                "AND etapa = ?",
                (ano, escola["codigo_ibge"], rede, etapa),
            ).fetchone()
        if linha is None:
            resultado["etapas"][etapa] = {
                "motivo": (
                    "sem taxa de rendimento divulgada para esta rede "
                    "neste município e etapa; ausência não é zero"
                )
            }
            continue
        registro: dict[str, Any] = {}
        faltantes = []
        for campo in (
            "taxa_aprovacao",
            "taxa_reprovacao",
            "taxa_abandono",
            "taxa_nao_resposta",
        ):
            if linha[campo] is None:
                faltantes.append(campo)
            else:
                registro[campo] = linha[campo]
        if faltantes:
            registro["faltantes"] = faltantes
            registro["motivo_faltante"] = (
                "taxa não divulgada para esta etapa/rede na fonte; "
                "ausência não é zero e o campo da taxa não é devolvido"
            )
        resultado["etapas"][etapa] = registro
    return resultado


def _ficha_simples(base: _Base, escola: dict[str, Any]) -> dict[str, Any]:
    """Ficha simples da escola achada pelo nome, em linguagem comum."""
    municipio = municipio_por_codigo(escola["codigo_ibge"]) or Municipio(
        codigo_ibge=escola["codigo_ibge"],
        nome=escola.get("municipio") or "",
        uf=escola.get("uf") or "",
    )
    etapas = _etapas_da_escola(escola)
    ficha: dict[str, Any] = {
        "codigo_inep": escola["codigo_inep"],
        "nome": escola["nome"],
        "municipio": _bloco_municipio(municipio),
        "rede": escola.get("rede"),
        "localizacao": escola.get("localizacao"),
        "etapas": etapas,
        "etapas_rotulos": [ETAPAS[etapa][0] for etapa in etapas],
        "matriculas_total": escola.get("matriculas_total"),
    }
    if not etapas:
        ficha["etapas_motivo"] = (
            "sem matrícula por etapa declarada maior que zero no "
            "Censo; etapa faltante não é ausência de etapa"
        )
    ideb: dict[str, Any] = {}
    for etapa in _ETAPAS_FICHA_SIMPLES:
        recente = escola["ideb_recente"].get(etapa)
        if recente is not None:
            ideb[etapa] = {
                "rotulo": ETAPAS[etapa][0],
                "ano": recente[0],
                "ideb": recente[1],
            }
        elif etapa in etapas:
            ideb[etapa] = {
                "rotulo": ETAPAS[etapa][0],
                "ideb": None,
                "motivo": (
                    "sem IDEB divulgado para esta escola nesta etapa; "
                    "ausência de IDEB nunca é zero nem nota baixa"
                ),
            }
    ficha["ideb"] = ideb
    if not ideb:
        ficha["ideb_motivo"] = (
            "IDEB só existe para anos iniciais, anos finais e ensino "
            "médio; a(s) etapa(s) desta escola não têm IDEB"
        )
    ficha["rendimento_municipio_rede"] = _rendimento_da_ficha(
        base, escola, etapas
    )
    return ficha


def buscar_escola_por_nome(
    nome: str = "",
    uf: str = "",
    cidade: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    limite: int = _LIMITE_BUSCA_PADRAO,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Busca nacional de escola pelo nome, com desambiguação cidade/UF.

    Entrada é o nome que a família conhece, sem precisar saber a
    cidade: todos os termos do nome precisam aparecer no nome da
    escola (sem acento nem caixa). Cidade, UF e rede são filtros
    opcionais de desambiguação. Responde sobre a base leve (diretório
    de busca) e sobre a completa, com a mesma ficha simples: rede,
    etapas, matrículas declaradas, IDEB mais recente divulgado por
    etapa e rendimento do município/rede. Só escolas em atividade no
    Censo mais recente da base; faltante nunca vira zero e a ordem é
    por semelhança do nome e depois alfabética — nunca por qualidade.
    """
    alvo = normalizar_nome(nome or "")
    termos = alvo.split()
    if len(alvo) < 3 or not termos:
        return {
            "erro": (
                "Informe o nome da escola (pelo menos 3 letras), por "
                "exemplo o nome que aparece na placa ou no boletim."
            ),
            "fonte": montar_fonte(),
        }
    uf_ok = (uf or "").strip().upper()
    try:
        if uf_ok and uf_ok not in UFS:
            raise _ErroConsulta(
                f"UF desconhecida: {uf!r}. Use a sigla de 2 letras, "
                "por exemplo ES ou SP."
            )
        rede_ok = _resolver_rede(rede)
        municipio = (
            _resolver_municipio(cidade, uf, codigo_ibge)
            if (cidade or "").strip() or (codigo_ibge or "").strip()
            else None
        )
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}
    limite_ok = max(1, min(int(limite or _LIMITE_BUSCA_PADRAO), LIMITE_MAXIMO))

    def consultar(base: _Base) -> dict[str, Any]:
        ano = base.ano_censo(0)
        achadas = _candidatas_busca(
            base, ano, termos, municipio, uf_ok, rede_ok
        )

        def ordem(escola: dict[str, Any]) -> tuple[int, str, str, str, str]:
            normalizado = escola["nome_normalizado"]
            if normalizado == alvo:
                relevancia = 0
            elif normalizado.startswith(alvo):
                relevancia = 1
            elif alvo in normalizado:
                relevancia = 2
            else:
                relevancia = 3
            return (
                relevancia,
                normalizado,
                escola.get("uf") or "",
                normalizar_nome(escola.get("municipio") or ""),
                escola["codigo_inep"],
            )

        achadas.sort(key=ordem)
        total = len(achadas)
        retornadas = achadas[:limite_ok]
        _preencher_ideb_recente(base, retornadas)
        cidades = sorted(
            {
                f"{escola.get('municipio') or ''}/{escola.get('uf') or ''}"
                for escola in achadas
            }
        )
        alertas = [
            "Só escolas em atividade no Censo mais recente da base; "
            "escola paralisada ou extinta não aparece. Sem endereço, "
            "bairro ou CEP na fonte: confira a cidade/UF de cada "
            "resultado antes de concluir que é a escola procurada."
        ]
        if total > limite_ok:
            alertas.append(
                f"Busca truncada em {limite_ok} de {total} escolas; "
                "refine o nome ou informe a cidade/UF para desambiguar."
            )
        if total > 1 and municipio is None and not uf_ok:
            alertas.append(
                f"O nome aparece em {len(cidades)} cidade(s)/UF; "
                "informe a cidade ou a UF para desambiguar — nenhuma "
                "escola foi escolhida no escuro."
            )
        if not total:
            alertas.append(
                "Nenhuma escola em atividade com esse nome no recorte "
                "pedido; confira a grafia, tente menos termos do nome "
                "ou retire o filtro de cidade/UF/rede."
            )
        resposta: dict[str, Any] = {
            "busca": {
                "nome": nome,
                "nome_normalizado": alvo,
                "uf": uf_ok or None,
                "cidade": (
                    _bloco_municipio(municipio) if municipio else None
                ),
                "rede": rede_ok,
                "situacao": "em_atividade",
            },
            "ano_censo": ano,
            "total_encontradas": total,
            "escolas_retornadas": len(retornadas),
            "pode_haver_mais": total > limite_ok,
            "total_cidades_com_resultado": len(cidades),
            "cidades_com_resultado": cidades[:LIMITE_MAXIMO],
            "escolas": [
                _ficha_simples(base, escola) for escola in retornadas
            ],
            "alertas": alertas,
            "fonte": montar_fonte(
                ano_censo=ano,
                ano_ideb=base.ano_ideb(),
                amostra=total,
                metodo=(
                    "Busca nacional pelo nome no Censo Escolar mais "
                    "recente da base (base leve: diretório de busca; "
                    "base completa: tabela de escolas), só escolas em "
                    "atividade, com todos os termos do nome presentes "
                    "sem acento nem caixa. Ordem por semelhança do "
                    "nome e depois alfabética, com cidade/UF para "
                    "desambiguar — nunca por qualidade. Etapa derivada "
                    "de matrículas declaradas maiores que zero; IDEB é "
                    "o mais recente divulgado por etapa, com o ano, e "
                    "sem divulgação sai faltante, nunca zero. "
                    "Rendimento é o agregado do município e da rede da "
                    "escola, rotulado como tal, não a taxa da escola."
                ),
            ),
        }
        if total > limite_ok:
            resposta["parcial"] = True
            resposta["parcial_motivos"] = [
                f"busca truncada em {limite_ok} de {total} escolas"
            ]
        return resposta

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- comparar escolas da família

_LIMITE_CANDIDATAS_FAMILIA = 10
_PADRAO_ENTRADA_FAMILIA = re.compile(
    r"^(?P<nome>.+?)\s*(?:,|—|–|\||\(|\s-\s)\s*"
    r"(?P<cidade>[^,/()]+?)\s*/\s*(?P<uf>[A-Za-z]{2})\)?\s*$"
)
_URL_PROJETO = "https://github.com/gersonfreire/escola-da-minha-cidade-mcp"
_URL_VITRINE = "https://gersonfreire.github.io/"


def _fmt_numero(valor: float | int | None, casas: int = 1) -> str:
    """Número em linguagem comum (vírgula decimal) para cartão/pergunta."""
    if valor is None:
        return "sem informação"
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _interpretar_entrada_familia(
    entrada: str, cidade_padrao: str, uf_padrao: str
) -> dict[str, Any]:
    """Uma entrada da lista: nome, nome com cidade/UF ou código INEP.

    Formatos aceitos: ``"Escola Municipal Alfa"``,
    ``"Escola Municipal Alfa, Vitória/ES"`` (também com ``—``, ``|``,
    ``-`` ou parênteses antes da cidade) e o código INEP de 8 dígitos,
    para fechar a desambiguação depois de ver as candidatas. Cidade/UF
    padrão da chamada valem para as entradas sem cidade própria.
    """
    texto = str(entrada or "").strip()
    if not texto:
        raise _ErroConsulta(
            "Escola vazia na lista; informe o nome de cada escola, "
            "com a cidade/UF quando o nome se repetir."
        )
    digitos = re.sub(r"\D", "", texto)
    if len(digitos) == 8 and not re.search(r"[A-Za-zÀ-ÿ]", texto):
        return {"entrada": texto, "codigo_inep": digitos}
    nome, cidade, uf = texto, cidade_padrao.strip(), uf_padrao.strip().upper()
    casamento = _PADRAO_ENTRADA_FAMILIA.match(texto)
    if casamento:
        nome = casamento.group("nome").strip()
        cidade = casamento.group("cidade").strip()
        uf = casamento.group("uf").upper()
    if uf and uf not in UFS:
        raise _ErroConsulta(
            f"UF desconhecida em {texto!r}: {uf!r}. Use a sigla de 2 "
            "letras, por exemplo ES ou SP."
        )
    alvo = normalizar_nome(nome)
    if len(alvo) < 3 or not alvo.split():
        raise _ErroConsulta(
            f"Nome de escola curto demais em {texto!r}; informe o nome "
            "como aparece na placa ou no boletim (pelo menos 3 letras)."
        )
    return {
        "entrada": texto,
        "nome": nome,
        "nome_normalizado": alvo,
        "cidade": cidade,
        "uf": uf,
    }


def _candidata_resumida(escola: dict[str, Any]) -> dict[str, Any]:
    municipio = municipio_por_codigo(escola["codigo_ibge"]) or Municipio(
        codigo_ibge=escola["codigo_ibge"],
        nome=escola.get("municipio") or "",
        uf=escola.get("uf") or "",
    )
    return {
        "codigo_inep": escola["codigo_inep"],
        "nome": escola["nome"],
        "municipio": _bloco_municipio(municipio),
        "rede": escola.get("rede"),
        "localizacao": escola.get("localizacao"),
        "etapas": _etapas_da_escola(escola),
        "matriculas_total": escola.get("matriculas_total"),
    }


def _escola_por_codigo_familia(
    base: _Base, ano: int, codigo_inep: str
) -> tuple[dict[str, Any] | None, str | None]:
    """Escola em atividade pelo código INEP, no formato da busca.

    Devolve (escola, motivo) — motivo explica a ausência quando a
    escola não está entre as em atividade do Censo mais recente.
    """
    if base.leve:
        if base_leve.TABELA_BUSCA not in base.tabelas:
            # A recusa com instrução é a mesma da busca por nome.
            _candidatas_busca(base, ano, ["x"], None, "", None)
        linha = base.conexao.execute(
            "SELECT * FROM escolas_busca WHERE ano_censo = ? "
            "AND codigo_inep = ?",
            (ano, codigo_inep),
        ).fetchone()
        if linha is None:
            return None, (
                "código INEP não encontrado entre as escolas em "
                f"atividade do Censo de {ano} no diretório da base "
                "leve; a escola pode estar paralisada/extinta ou o "
                "código pode estar errado — nenhuma outra escola foi "
                "escolhida no lugar"
            )
        escola = dict(linha)
        for coluna in base_leve.COLUNAS_BUSCA_COMPARACAO:
            escola.setdefault(coluna, None)
        escola["ideb_recente"] = {
            etapa: (
                (escola[f"ideb_{etapa}_ano"], escola[f"ideb_{etapa}"])
                if escola[f"ideb_{etapa}"] is not None
                else None
            )
            for etapa in _ETAPAS_FICHA_SIMPLES
        }
        return escola, None
    linha = base.conexao.execute(
        "SELECT * FROM escolas WHERE ano_censo = ? AND codigo_inep = ?",
        (ano, codigo_inep),
    ).fetchone()
    if linha is None:
        return None, (
            f"código INEP não encontrado no Censo de {ano} da base "
            "local; confira o código — nenhuma outra escola foi "
            "escolhida no lugar"
        )
    escola = dict(linha)
    if escola.get("situacao") != "em_atividade":
        situacao = str(escola.get("situacao") or "").replace("_", " ")
        return None, (
            f"escola {situacao} no Censo de {ano}: não é uma escola "
            "aberta, então não entra na comparação da família"
        )
    escola["nome_normalizado"] = normalizar_nome(escola.get("nome") or "")
    escola["ideb_recente"] = {
        etapa: None for etapa in _ETAPAS_FICHA_SIMPLES
    }
    _preencher_ideb_recente(base, [escola])
    return escola, None


def _resolver_escola_familia(
    base: _Base, ano: int, pedido: dict[str, Any]
) -> dict[str, Any]:
    """Resolve uma entrada sem escolher escola no escuro.

    Nome exato único ou candidata única resolve; nome com mais de uma
    candidata devolve as candidatas para desambiguar (cidade/UF na
    entrada ou código INEP), e nome sem candidata é dito assim.
    """
    if pedido.get("codigo_inep"):
        escola, motivo = _escola_por_codigo_familia(
            base, ano, pedido["codigo_inep"]
        )
        if escola is None:
            return {
                "entrada": pedido["entrada"],
                "situacao": "nao_encontrada",
                "motivo": motivo,
            }
        return {
            "entrada": pedido["entrada"],
            "situacao": "resolvida",
            "resolucao": "codigo_inep",
            "escola": escola,
        }
    municipio = (
        _resolver_municipio(pedido["cidade"], pedido["uf"], "")
        if pedido["cidade"]
        else None
    )
    candidatas = _candidatas_busca(
        base,
        ano,
        pedido["nome_normalizado"].split(),
        municipio,
        pedido["uf"] if municipio is None else "",
        None,
    )
    alvo = pedido["nome_normalizado"]

    def ordem(escola: dict[str, Any]) -> tuple[int, str, str, str, str]:
        normalizado = escola["nome_normalizado"]
        relevancia = (
            0
            if normalizado == alvo
            else 1
            if normalizado.startswith(alvo)
            else 2
            if alvo in normalizado
            else 3
        )
        return (
            relevancia,
            normalizado,
            escola.get("uf") or "",
            normalizar_nome(escola.get("municipio") or ""),
            escola["codigo_inep"],
        )

    candidatas.sort(key=ordem)
    exatas = [e for e in candidatas if e["nome_normalizado"] == alvo]
    if len(exatas) == 1:
        escolhida, resolucao = exatas[0], "nome_exato_unico"
    elif len(candidatas) == 1:
        escolhida, resolucao = candidatas[0], "candidata_unica"
    elif not candidatas:
        onde = (
            f" em {municipio.nome}/{municipio.uf}"
            if municipio
            else f" na UF {pedido['uf']}"
            if pedido["uf"]
            else ""
        )
        return {
            "entrada": pedido["entrada"],
            "situacao": "nao_encontrada",
            "motivo": (
                f"nenhuma escola em atividade com esse nome{onde} no "
                f"Censo de {ano}; confira a grafia, tente menos termos "
                "do nome ou retire o filtro de cidade/UF. Escola "
                "paralisada ou extinta não aparece."
            ),
        }
    else:
        return {
            "entrada": pedido["entrada"],
            "situacao": "ambigua",
            "total_candidatas": len(candidatas),
            "candidatas": [
                _candidata_resumida(escola)
                for escola in candidatas[:_LIMITE_CANDIDATAS_FAMILIA]
            ],
            "motivo": (
                "nome ambíguo: mais de uma escola em atividade "
                "combina com o nome pedido e nenhuma foi escolhida "
                "sozinha. Desambigue informando a cidade/UF na "
                "entrada (por exemplo \"Nome da Escola, Cidade/UF\") "
                "ou o código INEP de uma das candidatas."
            ),
        }
    _preencher_ideb_recente(base, [escolhida])
    return {
        "entrada": pedido["entrada"],
        "situacao": "resolvida",
        "resolucao": resolucao,
        "escola": escolhida,
    }


def _disponibilidade_comparacao(base: _Base) -> tuple[bool, bool]:
    """(infraestrutura, pressão) disponíveis na base que respondeu.

    Na base leve nova e na completa, o diretório/tabela de escolas
    traz docentes, turmas e infraestrutura por escola. Asset leve
    anterior à comparação tem o diretório sem essas colunas: a
    comparação responde com o resto e declara a lacuna, em vez de
    recusar tudo ou estimar do agregado.
    """
    if base.leve:
        colunas = (
            base.colunas(base_leve.TABELA_BUSCA)
            if base_leve.TABELA_BUSCA in base.tabelas
            else set()
        )
    else:
        colunas = base.colunas("escolas")
    infraestrutura = all(
        coluna in colunas
        for coluna in base_leve.COLUNAS_BUSCA_COMPARACAO
        if coluna.startswith("infra_")
    )
    pressao = {"docentes", "turmas"} <= colunas
    return infraestrutura, pressao


def _cobertura_ideb_municipio(
    base: _Base, codigo_ibge: str, etapa: str
) -> dict[str, Any]:
    """Cobertura do IDEB no município/etapa, no ciclo mais recente.

    Quantas escolas do arquivo de divulgação têm IDEB divulgado —
    o denominador que mostra quanto do município o IDEB enxerga.
    """
    ano = base.ano_ideb()
    if not ano:
        return {
            "motivo": (
                "a base local ainda não tem o IDEB carregado; "
                "cobertura indisponível, nunca zero"
            )
        }
    if base.leve:
        if "ideb_cobertura_municipio" not in base.tabelas:
            return {
                "ano": ano,
                "motivo": "cobertura do IDEB indisponível nesta base",
            }
        linha = base.conexao.execute(
            "SELECT escolas_no_arquivo, escolas_com_ideb_divulgado "
            "FROM ideb_cobertura_municipio "
            "WHERE codigo_ibge = ? AND etapa = ? AND ano = ?",
            (codigo_ibge, etapa, ano),
        ).fetchone()
    else:
        if "ideb_escola" not in base.tabelas:
            return {
                "ano": ano,
                "motivo": "cobertura do IDEB indisponível nesta base",
            }
        linha = base.conexao.execute(
            "SELECT COUNT(DISTINCT codigo_inep), "
            "COUNT(DISTINCT CASE WHEN ideb IS NOT NULL "
            "THEN codigo_inep END) "
            "FROM ideb_escola "
            "WHERE codigo_ibge = ? AND etapa = ? AND ano = ?",
            (codigo_ibge, etapa, ano),
        ).fetchone()
    if not linha or not linha[0]:
        return {
            "ano": ano,
            "motivo": (
                "sem escolas desta etapa no arquivo de divulgação "
                f"do IDEB de {ano} neste município; ausência não é zero"
            ),
        }
    return {
        "ano": ano,
        "escolas_no_arquivo": linha[0],
        "escolas_com_ideb_divulgado": linha[1],
        "escolas_sem_ideb_divulgado": linha[0] - linha[1],
    }


def _contexto_rede_escola(
    base: _Base, escola: dict[str, Any], etapas: list[str]
) -> dict[str, Any]:
    """Contexto da rede da escola no município, sem inventar contexto.

    IDEB mais recente divulgado da rede da escola no município dela,
    por etapa. Nível socioeconômico por escola não consta nesta base:
    o IDEB é lido com essa ressalva, nunca como nota só da escola.
    """
    rede = escola.get("rede")
    contexto: dict[str, Any] = {
        "escopo": "rede da escola no município dela (agregado oficial)",
        "rede": rede,
        "nota_contexto": (
            "IDEB reflete contexto socioeconômico, seletividade e "
            "participação, não só a escola; o nível socioeconômico "
            "das famílias não consta nesta base, então nenhum "
            "ajuste de contexto é feito nem estimado."
        ),
    }
    etapas_ideb = [e for e in etapas if e in _ETAPAS_FICHA_SIMPLES]
    if not rede or not etapas_ideb or "ideb_municipio" not in base.tabelas:
        contexto["motivo"] = (
            "sem série de IDEB da rede para contextualizar "
            "(rede ou etapa fora do IDEB, ou base sem IDEB); "
            "ausência não é zero"
        )
        return contexto
    ideb_por_etapa: dict[str, Any] = {}
    for etapa in etapas_ideb:
        linha = base.conexao.execute(
            "SELECT ano, ideb FROM ideb_municipio "
            "WHERE codigo_ibge = ? AND rede = ? AND etapa = ? "
            "AND ideb IS NOT NULL ORDER BY ano DESC LIMIT 1",
            (escola["codigo_ibge"], rede, etapa),
        ).fetchone()
        if linha is None:
            ideb_por_etapa[etapa] = {
                "rotulo": ETAPAS[etapa][0],
                "ideb": None,
                "motivo": (
                    "sem IDEB divulgado para esta rede neste "
                    "município e etapa; ausência não é zero"
                ),
            }
        else:
            ideb_por_etapa[etapa] = {
                "rotulo": ETAPAS[etapa][0],
                "ano": linha[0],
                "ideb": linha[1],
            }
    contexto["ideb_rede_municipio"] = ideb_por_etapa
    return contexto


def _quadro_escola_familia(
    base: _Base,
    escola: dict[str, Any],
    ano: int,
    infraestrutura_disponivel: bool,
    pressao_disponivel: bool,
) -> dict[str, Any]:
    """Uma escola do quadro lado a lado, com ano e faltante declarados."""
    municipio = municipio_por_codigo(escola["codigo_ibge"]) or Municipio(
        codigo_ibge=escola["codigo_ibge"],
        nome=escola.get("municipio") or "",
        uf=escola.get("uf") or "",
    )
    etapas = _etapas_da_escola(escola)
    matriculas: dict[str, Any] = {"total": escola.get("matriculas_total")}
    faltantes: list[str] = []
    if matriculas["total"] is None:
        faltantes.append("matriculas_total")
    for etapa, (_rotulo, campo) in ETAPAS.items():
        matriculas[etapa] = escola.get(campo)
        if escola.get(campo) is None:
            faltantes.append(campo)

    ideb: dict[str, Any] = {}
    for etapa in _ETAPAS_FICHA_SIMPLES:
        recente = escola["ideb_recente"].get(etapa)
        if recente is not None:
            ideb[etapa] = {
                "rotulo": ETAPAS[etapa][0],
                "ano": recente[0],
                "ideb": recente[1],
                "cobertura_municipio": _cobertura_ideb_municipio(
                    base, escola["codigo_ibge"], etapa
                ),
            }
        elif etapa in etapas:
            ideb[etapa] = {
                "rotulo": ETAPAS[etapa][0],
                "ideb": None,
                "motivo": (
                    "sem IDEB divulgado para esta escola nesta etapa; "
                    "ausência de IDEB não é zero nem nota baixa — pode "
                    "ser participação, tamanho da turma avaliada ou "
                    "etapa nova, e a fonte não diz qual"
                ),
                "cobertura_municipio": _cobertura_ideb_municipio(
                    base, escola["codigo_ibge"], etapa
                ),
            }
            faltantes.append(f"ideb_{etapa}")

    if infraestrutura_disponivel:
        itens: dict[str, Any] = {}
        for item in COLUNAS_INFRAESTRUTURA:
            if f"infra_{item}" not in escola:
                # Item posterior à base que respondeu (contexto de
                # inclusão): fora da lista, sem virar "não tem".
                continue
            valor = escola.get(f"infra_{item}")
            itens[item] = {
                "rotulo": ROTULOS_INFRAESTRUTURA[item],
                "valor": None if valor is None else bool(valor),
                "situacao": (
                    "sem_informacao"
                    if valor is None
                    else "tem"
                    if valor
                    else "nao_tem_declarado"
                ),
            }
            if valor is None:
                faltantes.append(f"infra_{item}")
        infraestrutura: dict[str, Any] = {
            "ano_censo": ano,
            "disponivel": True,
            "itens": itens,
            "nota": (
                "declarado pela escola no Censo; 'sem informação' é "
                "campo não respondido, não é 'não tem'"
            ),
        }
    else:
        infraestrutura = {
            "ano_censo": ano,
            "disponivel": False,
            "motivo": (
                "a base leve em cache é anterior à comparação de "
                "escolas e o diretório dela ainda não traz "
                "infraestrutura por escola; nenhum item é estimado "
                "do agregado por município. Para ver a "
                "infraestrutura, apague o cache da base leve para "
                "baixar o asset mais recente na próxima consulta "
                "(quando a release nova trouxer o diretório "
                "ampliado) ou gere a base completa com "
                "`escola-da-minha-cidade-atualizar`."
            ),
        }
        faltantes.append("infraestrutura")

    matriculas_total = escola.get("matriculas_total")
    turmas = escola.get("turmas") if pressao_disponivel else None
    docentes = escola.get("docentes") if pressao_disponivel else None
    alunos_por_turma = (
        round(matriculas_total / turmas, 2)
        if matriculas_total is not None and turmas
        else None
    )
    alunos_por_docente = (
        round(matriculas_total / docentes, 2)
        if matriculas_total is not None and docentes
        else None
    )
    pressao: dict[str, Any] = {
        "ano_censo": ano,
        "disponivel": pressao_disponivel,
        "matriculas_total": matriculas_total,
        "turmas": turmas,
        "docentes": docentes,
        "alunos_por_turma": alunos_por_turma,
        "alunos_por_docente": alunos_por_docente,
        "metodo": (
            "matrículas totais divididas pelas turmas/docentes "
            "declarados; turmas e docentes são totais da escola, não "
            "por etapa nem por turno, e matrícula por turma não é "
            "vaga livre nem tamanho da turma do seu filho"
        ),
    }
    if not pressao_disponivel:
        pressao["motivo"] = (
            "a base leve em cache é anterior à comparação de escolas "
            "e o diretório dela ainda não traz turmas/docentes por "
            "escola; a pressão não é estimada do agregado. Apague o "
            "cache para baixar o asset mais recente (quando a "
            "release nova trouxer o diretório ampliado) ou gere a "
            "base completa."
        )
        faltantes.append("pressao_por_vagas")
    else:
        for campo, valor in (
            ("turmas", turmas),
            ("docentes", docentes),
            ("alunos_por_turma", alunos_por_turma),
            ("alunos_por_docente", alunos_por_docente),
        ):
            if valor is None:
                faltantes.append(campo)

    quadro: dict[str, Any] = {
        "codigo_inep": escola["codigo_inep"],
        "nome": escola["nome"],
        "municipio": _bloco_municipio(municipio),
        "rede": escola.get("rede"),
        "localizacao": escola.get("localizacao"),
        "ano_censo": ano,
        "etapas": etapas,
        "etapas_rotulos": [ETAPAS[etapa][0] for etapa in etapas],
        "matriculas": matriculas,
        "ideb": ideb,
        "rendimento_municipio_rede": _rendimento_da_ficha(
            base, escola, etapas
        ),
        "infraestrutura": infraestrutura,
        "pressao": pressao,
        "contexto_rede": _contexto_rede_escola(base, escola, etapas),
        "faltantes": faltantes,
    }
    if not etapas:
        quadro["etapas_motivo"] = (
            "sem matrícula por etapa declarada maior que zero no "
            "Censo; etapa faltante não é ausência de etapa"
        )
    if not ideb:
        quadro["ideb_motivo"] = (
            "IDEB só existe para anos iniciais, anos finais e ensino "
            "médio; a(s) etapa(s) desta escola não têm IDEB"
        )
    return quadro


def _fato_infra(
    quadro: dict[str, Any], item: str, ano: int
) -> str:
    infraestrutura = quadro["infraestrutura"]
    rotulo = ROTULOS_INFRAESTRUTURA[item]
    if not infraestrutura["disponivel"]:
        return (
            f"{rotulo}: não consta na base que respondeu "
            "(lacuna da base, declarada no quadro)."
        )
    situacao = infraestrutura["itens"][item]["situacao"]
    if situacao == "tem":
        return f"{rotulo}: tem, declarado no Censo de {ano}."
    if situacao == "nao_tem_declarado":
        return f"{rotulo}: não tem, declarado no Censo de {ano}."
    return (
        f"{rotulo}: sem informação no Censo de {ano} "
        "(campo não respondido; não é 'não tem')."
    )


def _perguntas_visita_escola(
    quadro: dict[str, Any], ano: int
) -> list[dict[str, str]]:
    """Perguntas práticas para visitar a escola, a partir dos dados.

    Cada item separa o fato da fonte, a lacuna da fonte e a pergunta
    sugerida — a família pergunta melhor em vez de receber um ranking.
    """
    perguntas: list[dict[str, str]] = []

    def adicionar(
        tema: str, fato: str, lacuna: str, pergunta: str
    ) -> None:
        perguntas.append(
            {
                "tema": tema,
                "fato_da_fonte": fato,
                "lacuna_da_fonte": lacuna,
                "pergunta_sugerida": pergunta,
            }
        )

    adicionar(
        "biblioteca",
        _fato_infra(quadro, "biblioteca", ano),
        "A fonte não diz o acervo, o horário de funcionamento nem "
        "se os alunos podem pegar livros emprestados.",
        "A biblioteca funciona em quais horários? As crianças podem "
        "pegar livros para levar para casa? Há alguém cuidando dela?",
    )
    adicionar(
        "laboratorios",
        _fato_infra(quadro, "laboratorio_informatica", ano)
        + " "
        + _fato_infra(quadro, "laboratorio_ciencias", ano),
        "A fonte não diz quantos equipamentos funcionam nem com que "
        "frequência cada turma usa os laboratórios.",
        "Com que frequência a turma do meu filho usa o laboratório "
        "de informática e o de ciências? Os equipamentos estão "
        "funcionando?",
    )
    adicionar(
        "quadra_e_esporte",
        _fato_infra(quadro, "quadra_esportes", ano),
        "A fonte não diz se a quadra é coberta, o estado dela nem "
        "quantas aulas de educação física há por semana.",
        "A quadra é coberta e está em bom estado? Quantas aulas de "
        "educação física a turma tem por semana?",
    )
    adicionar(
        "internet",
        _fato_infra(quadro, "internet", ano)
        + " "
        + _fato_infra(quadro, "banda_larga", ano),
        "A fonte não diz a velocidade nem se a internet chega às "
        "salas de aula ou só à secretaria.",
        "A internet chega às salas de aula? Os alunos usam alguma "
        "plataforma ou aplicativo da escola?",
    )
    adicionar(
        "agua_e_banheiros",
        _fato_infra(quadro, "agua_potavel", ano)
        + " "
        + _fato_infra(quadro, "banheiro_acessivel", ano),
        "A fonte não diz o estado dos banheiros, a limpeza nem se "
        "há bebedouros funcionando em todos os andares.",
        "Posso ver os banheiros e os bebedouros que os alunos "
        "usam? Eles ficam abertos durante todo o turno?",
    )
    infraestrutura = quadro["infraestrutura"]
    if infraestrutura["disponivel"]:
        recursos = [
            ROTULOS_INFRAESTRUTURA[item].replace("Acessibilidade — ", "")
            for item in COLUNAS_INFRAESTRUTURA
            if item.startswith("acessibilidade_")
            and item != "acessibilidade_inexistente"
            and infraestrutura["itens"][item]["situacao"] == "tem"
        ]
        inexistente = infraestrutura["itens"][
            "acessibilidade_inexistente"
        ]["situacao"]
        if inexistente == "tem":
            fato_acessibilidade = (
                f"Sem nenhum recurso de acessibilidade listado no "
                f"Censo de {ano}."
            )
        elif recursos:
            fato_acessibilidade = (
                f"Recursos de acessibilidade declarados no Censo de "
                f"{ano}: {', '.join(recursos)}."
            )
        else:
            fato_acessibilidade = (
                f"Nenhum recurso de acessibilidade confirmado no "
                f"Censo de {ano} (itens sem informação ou não "
                "declarados)."
            )
    else:
        fato_acessibilidade = (
            "Acessibilidade: não consta na base que respondeu "
            "(lacuna da base, declarada no quadro)."
        )
    adicionar(
        "acessibilidade",
        fato_acessibilidade,
        "A fonte não diz se os recursos estão funcionando nem como "
        "a escola atende alunos com deficiência no dia a dia.",
        "Como a escola recebe um aluno com deficiência ou "
        "mobilidade reduzida? Posso percorrer o caminho da entrada "
        "até a sala de aula?",
    )

    pressao = quadro["pressao"]
    if pressao["alunos_por_turma"] is not None:
        fato_turmas = (
            f"{_fmt_numero(pressao['matriculas_total'], 0)} "
            f"matrículas e {pressao['turmas']} turmas declaradas no "
            f"Censo de {ano}: {_fmt_numero(pressao['alunos_por_turma'])} "
            "alunos por turma na média da escola inteira (totais da "
            "escola, não da etapa nem do turno)."
        )
    elif not pressao["disponivel"]:
        fato_turmas = (
            "Turmas e docentes por escola não constam na base que "
            "respondeu (lacuna da base, declarada no quadro)."
        )
    else:
        fato_turmas = (
            f"Matrículas, turmas ou docentes não declarados no "
            f"Censo de {ano}; sem os três, a média de alunos por "
            "turma não sai — faltante não é zero."
        )
    adicionar(
        "turmas_e_vagas",
        fato_turmas,
        "A fonte não mostra vaga livre, fila de espera, tamanho da "
        "turma de cada etapa/turno nem critério de matrícula.",
        "Quantos alunos tem a turma da etapa do meu filho, em cada "
        "turno? Há vaga ou lista de espera? Como funciona a "
        "matrícula e quais documentos são pedidos?",
    )

    ideb = quadro["ideb"]
    if ideb:
        partes = []
        for etapa, dados in ideb.items():
            if dados.get("ideb") is not None:
                partes.append(
                    f"{dados['rotulo']}: IDEB "
                    f"{_fmt_numero(dados['ideb'])} em {dados['ano']}"
                )
            else:
                partes.append(
                    f"{dados['rotulo']}: sem IDEB divulgado "
                    "(ausência não é zero nem nota baixa)"
                )
        fato_ideb = "; ".join(partes) + "."
    else:
        fato_ideb = quadro.get(
            "ideb_motivo",
            "Sem IDEB para as etapas desta escola.",
        )
    adicionar(
        "ideb_e_aprendizagem",
        fato_ideb,
        "IDEB reflete contexto socioeconômico e participação, não "
        "só a escola, e a fonte não mostra como a escola acompanha "
        "quem está com dificuldade.",
        "Como a escola acompanha a aprendizagem ao longo do ano? "
        "O que acontece quando um aluno fica para trás — há reforço "
        "ou recuperação? Como a família fica sabendo?",
    )

    rendimento = quadro["rendimento_municipio_rede"]
    if rendimento.get("etapas"):
        partes = []
        for etapa, dados in rendimento["etapas"].items():
            if dados.get("taxa_aprovacao") is not None:
                partes.append(
                    f"{ETAPAS[etapa][0]}: aprovação de "
                    f"{_fmt_numero(dados['taxa_aprovacao'])}% "
                    f"({rendimento['ano']})"
                )
            else:
                partes.append(
                    f"{ETAPAS[etapa][0]}: taxa não divulgada "
                    "(ausência não é zero)"
                )
        fato_rendimento = (
            "Rendimento do município e da rede desta escola "
            "(agregado oficial, não é a taxa desta escola): "
            + "; ".join(partes)
            + "."
        )
    else:
        fato_rendimento = (
            "Rendimento: "
            + rendimento.get(
                "motivo", "sem taxa divulgada para o recorte."
            )
        )
    adicionar(
        "rendimento",
        fato_rendimento,
        "A fonte das taxas é por município e rede, não por escola: "
        "a aprovação/reprovação/abandono desta escola não consta.",
        "Nesta escola, quantos alunos costumam ser aprovados, "
        "reprovados ou abandonar na etapa do meu filho? A escola "
        "mostra esses números para as famílias?",
    )

    if quadro["etapas_rotulos"]:
        fato_etapas = (
            f"Etapas com matrículas declaradas no Censo de {ano}: "
            + ", ".join(quadro["etapas_rotulos"])
            + "."
        )
    else:
        fato_etapas = quadro.get(
            "etapas_motivo",
            "Etapas não declaradas no Censo.",
        )
    adicionar(
        "etapas_e_continuidade",
        fato_etapas,
        "A fonte não diz turno de cada etapa, nem para onde o aluno "
        "vai quando a etapa termina nesta escola.",
        "Em quais turnos funciona cada etapa? Quando meu filho "
        "terminar esta etapa aqui, para qual escola ele costuma ir? "
        "A vaga é garantida na rede?",
    )
    adicionar(
        "transporte",
        "A fonte não traz endereço, bairro nem transporte da "
        "escola; nenhuma distância é calculada aqui.",
        "Transporte escolar, ponto de ônibus, entrada e saída dos "
        "alunos e segurança do entorno ficam fora da fonte.",
        "Há transporte escolar para o meu bairro? Como é a entrada "
        "e a saída dos alunos e quem acompanha as crianças menores?",
    )
    adicionar(
        "merenda_e_rotina",
        "A fonte não traz merenda, horário nem atividades fora do "
        "turno da escola.",
        "Cardápio, horário de entrada/saída, contraturno e "
        "comunicação com a família ficam fora da fonte.",
        "Como é a merenda e o horário da escola? Há atividades no "
        "contraturno? Como a escola se comunica com as famílias?",
    )
    return perguntas


def _cartao_textual_familia(
    quadros: list[dict[str, Any]],
    perguntas: list[dict[str, Any]],
    ano: int,
    ano_rendimento: int | None,
    base_tipo: str,
) -> str:
    """Cartão textual compartilhável, com anos, limites e links."""
    linhas = [
        "Comparação de escolas para a família — sem ranking e sem "
        "recomendação de matrícula",
        f"Censo Escolar de {ano} · IDEB mais recente divulgado por "
        "etapa (ano em cada linha)"
        + (
            f" · rendimento de {ano_rendimento} (município/rede, "
            "agregado)"
            if ano_rendimento
            else " · rendimento sem ano na base"
        )
        + f" · base {base_tipo}",
        "",
    ]
    for indice, quadro in enumerate(quadros, start=1):
        municipio = quadro["municipio"]
        linhas.append(
            f"{indice}. {quadro['nome']} — {municipio['nome']}/"
            f"{municipio['uf']} · rede {quadro['rede'] or 'não declarada'}"
            + (
                " · " + ", ".join(quadro["etapas_rotulos"])
                if quadro["etapas_rotulos"]
                else ""
            )
        )
        pressao = quadro["pressao"]
        linhas.append(
            "   Matrículas declaradas: "
            + (
                _fmt_numero(quadro["matriculas"]["total"], 0)
                if quadro["matriculas"]["total"] is not None
                else "sem informação (faltante, não é zero)"
            )
            + " · alunos por turma (média da escola, não é vaga): "
            + (
                _fmt_numero(pressao["alunos_por_turma"])
                if pressao["alunos_por_turma"] is not None
                else "indisponível"
            )
        )
        if quadro["ideb"]:
            for dados in quadro["ideb"].values():
                linhas.append(
                    f"   IDEB {dados['rotulo']}: "
                    + (
                        f"{_fmt_numero(dados['ideb'])} em {dados['ano']}"
                        if dados.get("ideb") is not None
                        else "sem IDEB divulgado (não é zero)"
                    )
                )
        infraestrutura = quadro["infraestrutura"]
        if infraestrutura["disponivel"]:
            resumo_infra = []
            for item in (
                "biblioteca",
                "laboratorio_informatica",
                "laboratorio_ciencias",
                "quadra_esportes",
                "internet",
                "banheiro_acessivel",
            ):
                situacao = infraestrutura["itens"][item]["situacao"]
                resumo_infra.append(
                    f"{ROTULOS_INFRAESTRUTURA[item]}: "
                    + {
                        "tem": "tem",
                        "nao_tem_declarado": "não tem",
                        "sem_informacao": "sem informação",
                    }[situacao]
                )
            linhas.append(
                f"   Infraestrutura declarada ({ano}): "
                + "; ".join(resumo_infra)
            )
        else:
            linhas.append(
                "   Infraestrutura: indisponível na base que "
                "respondeu (lacuna declarada, nada estimado)"
            )
        da_escola = perguntas[indice - 1]["perguntas"]
        for tema in ("turmas_e_vagas", "transporte"):
            pergunta = next(
                p for p in da_escola if p["tema"] == tema
            )
            linhas.append(
                f"   Pergunta para a visita ({tema.replace('_', ' ')}): "
                + pergunta["pergunta_sugerida"]
            )
        linhas.append("")
    linhas += [
        "Limites: IDEB reflete contexto socioeconômico e "
        "participação, não só a escola; faltante nunca é zero; "
        "rendimento é do município/rede, não da escola; sem "
        "endereço, bairro ou distância na fonte; ENEM por escola "
        "não é divulgado pelo INEP desde 2015. Visite as escolas "
        "antes de decidir — nenhum número aqui recomenda matrícula.",
        "Fonte: INEP — Censo Escolar, IDEB e Taxas de Rendimento "
        "Escolar (dados abertos).",
        f"Projeto: {_URL_PROJETO}",
        f"Página dos projetos: {_URL_VITRINE}",
    ]
    return "\n".join(linhas)


def _taxa_aprovacao_quadro(
    quadro: dict[str, Any], etapa: str
) -> tuple[float | None, int | None]:
    rendimento = quadro["rendimento_municipio_rede"]
    dados = (rendimento.get("etapas") or {}).get(etapa) or {}
    return dados.get("taxa_aprovacao"), rendimento.get("ano")


def _diferencas_familia(
    quadros: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Diferenças contra a primeira escola, só quando comparáveis.

    Mesmo indicador, mesmo recorte e — no IDEB e no rendimento — o
    mesmo ano dos dois lados. Faltante ou ano diferente recusa a
    diferença, sem campo de diferença e com o motivo; os valores de
    cada escola continuam no quadro, na ordem informada.
    """
    registros: list[dict[str, Any]] = []
    motivos: list[str] = []
    base_quadro = quadros[0]

    def registrar(
        quadro: dict[str, Any],
        indicador: str,
        valor_base: float | int | None,
        valor: float | int | None,
        *,
        ano_base: int | None = None,
        ano: int | None = None,
        motivo_faltante: str,
    ) -> None:
        registro: dict[str, Any] = {
            "escola": quadro["nome"],
            "codigo_inep": quadro["codigo_inep"],
            "base": base_quadro["nome"],
            "codigo_inep_base": base_quadro["codigo_inep"],
            "indicador": indicador,
            "valor_base": valor_base,
            "valor": valor,
        }
        if ano_base is not None or ano is not None:
            registro["ano_base"] = ano_base
            registro["ano"] = ano
        if valor_base is None or valor is None:
            registro["comparavel"] = False
            registro["motivo_recusa"] = motivo_faltante
        elif ano_base is not None and ano is not None and ano_base != ano:
            registro["comparavel"] = False
            registro["motivo_recusa"] = (
                f"anos diferentes dos dois lados ({ano_base} contra "
                f"{ano}); diferença entre ciclos diferentes não é "
                "comparação no mesmo recorte"
            )
        else:
            registro["comparavel"] = True
            registro["diferenca"] = round(valor - valor_base, 2)
        if not registro["comparavel"]:
            motivos.append(
                f"{indicador} de {quadro['nome']} contra "
                f"{base_quadro['nome']}: {registro['motivo_recusa']}"
            )
        registros.append(registro)

    for quadro in quadros[1:]:
        registrar(
            quadro,
            "matriculas_total",
            base_quadro["matriculas"]["total"],
            quadro["matriculas"]["total"],
            motivo_faltante=(
                "matrículas não declaradas em pelo menos uma das "
                "escolas; faltante nunca vira zero"
            ),
        )
        for indicador in ("alunos_por_turma", "alunos_por_docente"):
            registrar(
                quadro,
                indicador,
                base_quadro["pressao"][indicador],
                quadro["pressao"][indicador],
                motivo_faltante=(
                    "razão indisponível em pelo menos uma das "
                    "escolas (matrículas, turmas ou docentes "
                    "faltantes, ou lacuna da base); faltante nunca "
                    "vira zero"
                ),
            )
        etapas_ideb = [
            etapa
            for etapa in _ETAPAS_FICHA_SIMPLES
            if etapa in base_quadro["ideb"] or etapa in quadro["ideb"]
        ]
        for etapa in etapas_ideb:
            dados_base = base_quadro["ideb"].get(etapa) or {}
            dados = quadro["ideb"].get(etapa) or {}
            registrar(
                quadro,
                f"ideb_{etapa}",
                dados_base.get("ideb"),
                dados.get("ideb"),
                ano_base=dados_base.get("ano"),
                ano=dados.get("ano"),
                motivo_faltante=(
                    "IDEB não divulgado para esta etapa em pelo "
                    "menos uma das escolas; ausência não é zero"
                ),
            )
        etapas_rendimento = [
            etapa
            for etapa in _ETAPAS_FICHA_SIMPLES
            if etapa
            in (base_quadro["rendimento_municipio_rede"].get("etapas") or {})
            or etapa
            in (quadro["rendimento_municipio_rede"].get("etapas") or {})
        ]
        for etapa in etapas_rendimento:
            valor_base, ano_base = _taxa_aprovacao_quadro(
                base_quadro, etapa
            )
            valor, ano = _taxa_aprovacao_quadro(quadro, etapa)
            registrar(
                quadro,
                f"taxa_aprovacao_municipio_rede_{etapa}",
                valor_base,
                valor,
                ano_base=ano_base,
                ano=ano,
                motivo_faltante=(
                    "taxa de aprovação do município/rede não "
                    "divulgada para esta etapa em pelo menos um dos "
                    "lados; ausência não é zero (e a taxa é do "
                    "município/rede, não da escola)"
                ),
            )
    return registros, motivos


def comparar_escolas_da_familia(
    escolas: list[str] | str,
    cidade: str = "",
    uf: str = "",
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Compara 2 a 5 escolas pelo nome, com roteiro de visita.

    A família informa os nomes que conhece, com cidade/UF na entrada
    (``"Nome da Escola, Cidade/UF"``) ou nos parâmetros padrão quando
    o nome se repete; o código INEP também fecha a desambiguação.
    Nome ambíguo devolve as candidatas e nenhuma escola é escolhida
    sozinha; nome sem candidata é dito assim. Resolvidas as escolas,
    o quadro lado a lado (na ordem informada, sem ranking nem
    recomendação de matrícula) traz rede, etapas, matrículas, IDEB
    por etapa com ano e cobertura do município, rendimento do
    município/rede rotulado como agregado, infraestrutura declarada,
    pressão (alunos por turma/docente, totais da escola) e contexto
    da rede — cada indicador com ano, cobertura e faltantes, e
    faltante nunca vira zero. Diferença contra a primeira escola só
    quando comparável (mesmo recorte e, no IDEB/rendimento, mesmo
    ano). Termina com perguntas práticas para visitar cada escola
    (fato da fonte, lacuna da fonte e pergunta sugerida) e um cartão
    textual compartilhável com anos, limites e links. Responde sobre
    a base leve com o diretório de busca e sobre a completa; asset
    leve anterior à comparação declara infraestrutura e pressão
    indisponíveis nessa base, sem estimar nada.
    """
    if isinstance(escolas, str):
        entradas = [
            parte.strip() for parte in escolas.split(";") if parte.strip()
        ]
    else:
        entradas = [str(parte).strip() for parte in (escolas or [])]
    try:
        if not 2 <= len(entradas) <= 5:
            raise _ErroConsulta(
                "Informe de 2 a 5 escolas para comparar, pelo nome "
                "(com a cidade/UF quando o nome se repetir, por "
                "exemplo \"Escola Municipal Alfa, Vitória/ES\"), na "
                "ordem em que devem aparecer."
            )
        pedidos = [
            _interpretar_entrada_familia(entrada, cidade, uf)
            for entrada in entradas
        ]
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}

    def consultar(base: _Base) -> dict[str, Any]:
        ano = base.ano_censo(0)
        resolucoes = [
            _resolver_escola_familia(base, ano, pedido)
            for pedido in pedidos
        ]
        resolvidas = [
            resolucao["escola"]
            for resolucao in resolucoes
            if resolucao["situacao"] == "resolvida"
        ]
        codigos = [escola["codigo_inep"] for escola in resolvidas]
        repetida = len(set(codigos)) != len(codigos)
        resolucoes_publicas = [
            {
                chave: valor
                for chave, valor in resolucao.items()
                if chave != "escola"
            }
            | (
                {"escola": _candidata_resumida(resolucao["escola"])}
                if resolucao["situacao"] == "resolvida"
                else {}
            )
            for resolucao in resolucoes
        ]
        if len(resolvidas) != len(pedidos) or repetida:
            motivos = [
                f"{resolucao['entrada']}: {resolucao['motivo']}"
                for resolucao in resolucoes
                if resolucao["situacao"] != "resolvida"
            ]
            if repetida:
                motivos.append(
                    "a mesma escola foi resolvida mais de uma vez; "
                    "cada escola entra uma vez só na comparação"
                )
            return {
                "comparacao_disponivel": False,
                "ano_censo": ano,
                "escolas_pedidas": entradas,
                "resolucoes": resolucoes_publicas,
                "instrucao": (
                    "Desambigue as entradas acima (cidade/UF na "
                    "entrada ou código INEP de uma candidata) e "
                    "chame de novo; nenhuma escola foi escolhida no "
                    "escuro e nenhuma comparação foi montada com "
                    "escola trocada."
                ),
                "alertas": [
                    "Comparação não montada: pelo menos uma escola "
                    "não foi resolvida sem ambiguidade. Só escolas "
                    "em atividade no Censo mais recente entram; "
                    "escola paralisada ou extinta não aparece."
                ],
                "parcial": True,
                "parcial_motivos": motivos,
                "fonte": montar_fonte(
                    ano_censo=ano,
                    ano_ideb=base.ano_ideb(),
                    amostra=len(resolvidas),
                    metodo=(
                        "Resolução dos nomes pedidos no Censo mais "
                        "recente da base (base leve: diretório de "
                        "busca; base completa: tabela de escolas), "
                        "só escolas em atividade, todos os termos "
                        "do nome presentes sem acento nem caixa. "
                        "Nome exato único ou candidata única "
                        "resolve; nome ambíguo devolve candidatas "
                        "com cidade/UF/rede e nenhuma escola é "
                        "escolhida sozinha."
                    ),
                ),
            }

        infraestrutura_disponivel, pressao_disponivel = (
            _disponibilidade_comparacao(base)
        )
        quadros = [
            _quadro_escola_familia(
                base,
                escola,
                ano,
                infraestrutura_disponivel,
                pressao_disponivel,
            )
            for escola in resolvidas
        ]
        diferencas, motivos_recusa = _diferencas_familia(quadros)
        perguntas = [
            {
                "codigo_inep": quadro["codigo_inep"],
                "nome": quadro["nome"],
                "municipio": quadro["municipio"],
                "perguntas": _perguntas_visita_escola(quadro, ano),
            }
            for quadro in quadros
        ]
        anos_rendimento = base.anos_rendimento()
        ano_rendimento = anos_rendimento[-1] if anos_rendimento else None
        municipios: list[dict[str, Any]] = []
        for quadro in quadros:
            if quadro["municipio"] not in municipios:
                municipios.append(quadro["municipio"])
        alertas = [
            "Comparação sem ranking: as escolas aparecem na ordem "
            "informada, nenhum indicador ordena escola por "
            "qualidade e nada aqui recomenda matrícula. IDEB "
            "reflete contexto socioeconômico e participação, não só "
            "a escola; visite as escolas antes de decidir.",
            "Rendimento é o agregado do município e da rede de cada "
            "escola, rotulado como tal — não é a taxa da escola. "
            "Sem endereço, bairro ou distância na fonte, e ENEM por "
            "escola não é divulgado pelo INEP desde 2015.",
        ]
        if len(municipios) > 1:
            alertas.append(
                "Escolas de municípios diferentes lado a lado: "
                "rendimento, cobertura do IDEB e contexto da rede "
                "são de cada município, declarados em cada quadro."
            )
        parcial_motivos: list[str] = []
        if not infraestrutura_disponivel or not pressao_disponivel:
            parcial_motivos.append(
                "base leve anterior à comparação de escolas: "
                "infraestrutura e/ou pressão por escola "
                "indisponíveis nessa base, declaradas no quadro e "
                "nunca estimadas do agregado"
            )
            alertas.append(
                "A base leve em cache é anterior à comparação de "
                "escolas: infraestrutura e pressão por escola "
                "exigem o asset mais recente (quando a release nova "
                "trouxer o diretório ampliado) ou a base completa; "
                "o restante do quadro responde com os mesmos "
                "números."
            )
        resposta: dict[str, Any] = {
            "comparacao_disponivel": True,
            "ordem": "ordem informada, sem ranking",
            "ano_censo": ano,
            "ano_ideb_mais_recente_base": base.ano_ideb(),
            "ano_rendimento": ano_rendimento,
            "escolas_pedidas": entradas,
            "resolucoes": resolucoes_publicas,
            "municipios": municipios,
            "quadro_escolas": quadros,
            "diferencas_vs_primeira": diferencas,
            "comparabilidade": {
                "mesmo_ano_censo": True,
                "ordem": "ordem informada, sem ranking",
                "motivos_recusa": motivos_recusa,
            },
            "perguntas_para_visita": perguntas,
            "cartao_textual": _cartao_textual_familia(
                quadros, perguntas, ano, ano_rendimento, base.tipo
            ),
            "alertas": alertas,
            "cruzamento_sugerido": cruzamento_sugerido(
                municipios[0]["codigo_ibge"]
            ),
            "cruzamentos_sugeridos": [
                cruzamento_sugerido(municipio["codigo_ibge"])
                for municipio in municipios
            ],
            "fonte": montar_fonte(
                ano_censo=ano,
                ano_ideb=base.ano_ideb(),
                ano_rendimento=ano_rendimento,
                amostra=len(quadros),
                metodo=(
                    "Escolas resolvidas pelo nome (ou código INEP) "
                    "entre as em atividade do Censo mais recente da "
                    "base, na ordem informada e sem ranking: rede, "
                    "etapas derivadas de matrículas declaradas, "
                    "matrículas, IDEB mais recente divulgado por "
                    "etapa com ano e cobertura do município, "
                    "rendimento do município/rede rotulado como "
                    "agregado, infraestrutura declarada por item e "
                    "pressão por totais da escola. Cada indicador "
                    "declara ano, cobertura e faltantes; faltante "
                    "nunca vira zero e ausência de IDEB é explicada. "
                    "Diferença contra a primeira escola só quando "
                    "comparável (mesmo recorte e mesmo ano no "
                    "IDEB/rendimento); o restante recusa a "
                    "diferença com o motivo. As perguntas de visita "
                    "separam fato da fonte, lacuna da fonte e "
                    "pergunta sugerida."
                ),
            ),
        }
        if parcial_motivos:
            resposta["parcial"] = True
            resposta["parcial_motivos"] = parcial_motivos
        return resposta

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- escolas que avançaram

# Limiar declarado de cobertura: abaixo dele, as escolas comparáveis
# são minoria do universo e a leitura sai com alerta — avanço de
# poucas escolas não vira história da cidade inteira.
_LIMIAR_COBERTURA_AVANCO = 50.0
_LIMITE_AVANCO_PADRAO = 3
_LIMITE_AVANCO_MAXIMO = 20

_MOTIVOS_EXCLUSAO_AVANCO = {
    "sem_ideb_ciclo_anterior": (
        "com IDEB divulgado no ciclo mais recente, mas sem IDEB "
        "divulgado no ciclo anterior; pode ser escola ou etapa nova, "
        "participação ou tamanho da turma avaliada — a fonte não diz "
        "qual, e ausência nunca vira zero nem queda"
    ),
    "sem_ideb_ciclo_atual": (
        "com IDEB divulgado no ciclo anterior, mas sem IDEB "
        "divulgado no ciclo mais recente; ausência no ciclo atual "
        "nunca é queda nem zero, e o IDEB antigo não substitui o atual"
    ),
    "sem_ideb_nos_dois_ciclos": (
        "sem IDEB divulgado em nenhum dos dois ciclos comparados; "
        "ausência de IDEB nunca é zero nem nota baixa"
    ),
}


def _ciclos_ideb_cidade(
    base: _Base, codigo_ibge: str, etapa: str
) -> tuple[list[int], dict[int, dict[str, Any]]]:
    """Ciclos do IDEB com divulgação na cidade/etapa e sua cobertura.

    Anos em que pelo menos uma escola da cidade teve IDEB divulgado
    na etapa, do arquivo de escolas (base completa) ou da cobertura
    agregada (base leve), com o denominador do arquivo ao lado. Sem
    essa fonte, cai para os anos com IDEB municipal divulgado e a
    cobertura do arquivo sai indisponível, declarada — nunca zero.
    """
    cobertura: dict[int, dict[str, Any]] = {}
    if base.leve and "ideb_cobertura_municipio" in base.tabelas:
        linhas = base.conexao.execute(
            "SELECT ano, escolas_no_arquivo, escolas_com_ideb_divulgado "
            "FROM ideb_cobertura_municipio "
            "WHERE codigo_ibge = ? AND etapa = ? ORDER BY ano",
            (codigo_ibge, etapa),
        )
    elif not base.leve and "ideb_escola" in base.tabelas:
        linhas = base.conexao.execute(
            "SELECT ano, COUNT(DISTINCT codigo_inep), "
            "COUNT(DISTINCT CASE WHEN ideb IS NOT NULL "
            "THEN codigo_inep END) FROM ideb_escola "
            "WHERE codigo_ibge = ? AND etapa = ? "
            "GROUP BY ano ORDER BY ano",
            (codigo_ibge, etapa),
        )
    else:
        linhas = []
    for ano, total, com in linhas:
        if total:
            cobertura[ano] = {
                "ano": ano,
                "escopo": (
                    "escolas da cidade na etapa, todas as redes do "
                    "arquivo de divulgação do IDEB"
                ),
                "escolas_no_arquivo": total,
                "escolas_com_ideb_divulgado": com,
                "escolas_sem_ideb_divulgado": total - com,
                "percentual_com_ideb_divulgado": _percentual(com, total),
            }
    anos = [ano for ano, dados in sorted(cobertura.items())
            if dados["escolas_com_ideb_divulgado"]]
    if anos:
        return anos, cobertura
    if "ideb_municipio" in base.tabelas:
        anos = [
            linha[0]
            for linha in base.conexao.execute(
                "SELECT DISTINCT ano FROM ideb_municipio "
                "WHERE codigo_ibge = ? AND etapa = ? "
                "AND ideb IS NOT NULL ORDER BY ano",
                (codigo_ibge, etapa),
            )
        ]
    return anos, cobertura


def _contexto_rede_avanco(
    base: _Base,
    codigo_ibge: str,
    etapa: str,
    rede: str | None,
    ano_anterior: int | None,
    ano_atual: int | None,
) -> dict[str, Any]:
    """Movimento da rede no município entre os mesmos dois ciclos.

    Separa o avanço da escola do movimento geral da rede dela: IDEB
    oficial do município/rede/etapa nos dois ciclos comparados, com
    variação só quando os dois lados têm divulgação.
    """
    contexto: dict[str, Any] = {
        "escopo": (
            "rede no município, mesma etapa e mesmos dois ciclos "
            "(agregado oficial do INEP)"
        ),
        "rede": rede,
        "etapa": etapa,
        "rotulo": ETAPAS[etapa][0],
        "ano_anterior": ano_anterior,
        "ano_atual": ano_atual,
        "ideb_anterior": None,
        "ideb_atual": None,
        "comparavel": False,
        "nota_contexto": (
            "IDEB reflete contexto socioeconômico, seletividade e "
            "participação, não só a escola ou a rede; o nível "
            "socioeconômico das famílias não consta nesta base, "
            "então nenhum ajuste de contexto é feito nem estimado."
        ),
    }
    if not rede or ano_anterior is None or ano_atual is None:
        contexto["motivo_recusa"] = (
            "sem rede declarada ou sem dois ciclos para comparar; "
            "contexto da rede indisponível, nunca zero"
        )
        return contexto
    if "ideb_municipio" not in base.tabelas:
        contexto["motivo_recusa"] = (
            "a base local ainda não tem o IDEB municipal carregado; "
            "contexto da rede indisponível, nunca zero"
        )
        return contexto
    valores: dict[int, float | None] = {}
    for ano in (ano_anterior, ano_atual):
        linha = base.conexao.execute(
            "SELECT ideb FROM ideb_municipio WHERE codigo_ibge = ? "
            "AND rede = ? AND etapa = ? AND ano = ?",
            (codigo_ibge, rede, etapa, ano),
        ).fetchone()
        valores[ano] = linha[0] if linha else None
    contexto["ideb_anterior"] = valores[ano_anterior]
    contexto["ideb_atual"] = valores[ano_atual]
    if valores[ano_anterior] is None or valores[ano_atual] is None:
        contexto["motivo_recusa"] = (
            "IDEB da rede não divulgado em pelo menos um dos dois "
            "ciclos neste município e etapa; ausência não é zero e "
            "a variação da rede não é calculada"
        )
        return contexto
    contexto["comparavel"] = True
    contexto["variacao_pontos"] = round(
        valores[ano_atual] - valores[ano_anterior], 2
    )
    return contexto


def _rendimento_avanco(
    base: _Base, escola: dict[str, Any], etapa: str
) -> dict[str, Any]:
    """Rendimento do município/rede na etapa, rotulado como agregado."""
    rendimento = _rendimento_da_ficha(base, escola, [etapa])
    if "etapas" not in rendimento:
        return rendimento
    return {
        "escopo": (
            "município/rede (agregado; não é a taxa desta escola)"
        ),
        "ano": rendimento["ano"],
        "rede": rendimento["rede"],
        "etapa": etapa,
        "denominador": (
            "matrículas com situação informada "
            "(aprovado + reprovado + abandono)"
        ),
        **rendimento["etapas"].get(etapa, {}),
    }


def _infraestrutura_avanco(
    escola: dict[str, Any], ano_censo: int, disponivel: bool
) -> dict[str, Any]:
    """Infraestrutura resumida declarada, ao lado do avanço."""
    if not disponivel:
        return {
            "ano_censo": ano_censo,
            "disponivel": False,
            "motivo": (
                "a base que respondeu não traz infraestrutura por "
                "escola (lacuna da base, declarada); nenhum item é "
                "estimado do agregado por município"
            ),
        }
    itens = {
        item: (
            "sem_informacao"
            if valor is None
            else "tem"
            if valor
            else "nao_tem_declarado"
        )
        for item, valor in _infra_resumida(escola).items()
    }
    return {
        "ano_censo": ano_censo,
        "disponivel": True,
        "itens": itens,
        "nota": "declarado no Censo; sem informação não é 'não tem'",
    }


def _universo_avanco(
    base: _Base,
    municipio: Municipio,
    rede_ok: str | None,
    etapa: str,
    ano_censo: int,
    ano_anterior: int | None,
    ano_atual: int | None,
) -> list[dict[str, Any]] | None:
    """Escolas do denominador, no mesmo formato nas duas bases.

    Universo declarado: escolas em atividade no Censo mais recente
    da base, no município (e na rede pedida), com matrículas
    declaradas maiores que zero na etapa. Cada escola traz o IDEB
    divulgado nos dois ciclos comparados quando houver — faltante
    continua faltante. Devolve None quando a base leve em cache é
    anterior ao diretório de busca e nem o universo é conhecido.
    """
    campo_etapa = ETAPAS[etapa][1]
    condicoes = ["codigo_ibge = ?", f"{campo_etapa} > 0"]
    parametros: list[Any] = [municipio.codigo_ibge]
    if rede_ok == "publica":
        condicoes.append("rede IN ('federal', 'estadual', 'municipal')")
    elif rede_ok:
        condicoes.append("rede = ?")
        parametros.append(rede_ok)
    onde = " AND ".join(condicoes)

    if base.leve:
        if base_leve.TABELA_BUSCA not in base.tabelas:
            return None
        escolas = []
        for linha in base.conexao.execute(
            f"SELECT * FROM escolas_busca WHERE ano_censo = ? AND {onde} "
            "ORDER BY nome, codigo_inep",
            [ano_censo, *parametros],
        ):
            escola = dict(linha)
            for coluna in base_leve.COLUNAS_BUSCA_COMPARACAO:
                escola.setdefault(coluna, None)
            # O diretório guarda os dois ciclos mais recentes
            # divulgados da escola; só entram na comparação os
            # valores dos dois ciclos da cidade — IDEB de outro
            # ciclo não substitui o faltante.
            ideb_por_ano: dict[int, float] = {}
            for sufixo in ("", "_anterior"):
                ano = escola.get(f"ideb_{etapa}{sufixo}_ano")
                valor = escola.get(f"ideb_{etapa}{sufixo}")
                if ano is not None and valor is not None:
                    ideb_por_ano[ano] = valor
            escola["ideb_por_ano"] = ideb_por_ano
            escolas.append(escola)
        return escolas

    escolas = [
        dict(linha)
        for linha in base.conexao.execute(
            f"SELECT * FROM escolas WHERE ano_censo = ? AND {onde} "
            "AND situacao = 'em_atividade' ORDER BY nome, codigo_inep",
            [ano_censo, *parametros],
        )
    ]
    for escola in escolas:
        escola["ideb_por_ano"] = {}
    if (
        escolas
        and ano_anterior is not None
        and ano_atual is not None
        and "ideb_escola" in base.tabelas
    ):
        codigos = [escola["codigo_inep"] for escola in escolas]
        marcadores = ", ".join("?" for _codigo in codigos)
        por_codigo = {escola["codigo_inep"]: escola for escola in escolas}
        for codigo_inep, ano, ideb in base.conexao.execute(
            "SELECT codigo_inep, ano, ideb FROM ideb_escola "
            f"WHERE etapa = ? AND ano IN (?, ?) AND ideb IS NOT NULL "
            f"AND codigo_inep IN ({marcadores})",
            [etapa, ano_anterior, ano_atual, *codigos],
        ):
            por_codigo[codigo_inep]["ideb_por_ano"][ano] = ideb
    return escolas


def _escola_avanco(
    base: _Base,
    escola: dict[str, Any],
    etapa: str,
    ano_censo: int,
    ano_anterior: int,
    ano_atual: int,
    infraestrutura_disponivel: bool,
    contexto_rede: dict[str, Any],
) -> dict[str, Any]:
    """Uma escola comparável, com avanço e contexto ao lado."""
    ideb_anterior = escola["ideb_por_ano"][ano_anterior]
    ideb_atual = escola["ideb_por_ano"][ano_atual]
    variacao = round(ideb_atual - ideb_anterior, 2)
    faltantes: list[str] = []
    if escola.get("matriculas_total") is None:
        faltantes.append("matriculas_total")
    infraestrutura = _infraestrutura_avanco(
        escola, ano_censo, infraestrutura_disponivel
    )
    if not infraestrutura_disponivel:
        faltantes.append("infraestrutura")
    else:
        faltantes += [
            f"infra_{item}"
            for item, situacao in infraestrutura["itens"].items()
            if situacao == "sem_informacao"
        ]
    rendimento = _rendimento_avanco(base, escola, etapa)
    if "taxa_aprovacao" not in rendimento:
        faltantes.append("rendimento_municipio_rede")
    return {
        "codigo_inep": escola["codigo_inep"],
        "nome": escola["nome"],
        "rede": escola.get("rede"),
        "localizacao": escola.get("localizacao"),
        "etapa": etapa,
        "rotulo_etapa": ETAPAS[etapa][0],
        "ano_censo": ano_censo,
        "matriculas_total": escola.get("matriculas_total"),
        "matriculas_etapa": escola.get(ETAPAS[etapa][1]),
        "ideb_anterior": {"ano": ano_anterior, "ideb": ideb_anterior},
        "ideb_atual": {"ano": ano_atual, "ideb": ideb_atual},
        "variacao_pontos": variacao,
        "direcao": (
            "avanco" if variacao > 0 else "queda" if variacao < 0
            else "estavel"
        ),
        "rendimento_municipio_rede": rendimento,
        "infraestrutura_resumida": infraestrutura,
        "contexto_rede": {
            chave: contexto_rede[chave]
            for chave in (
                "rede",
                "ano_anterior",
                "ano_atual",
                "ideb_anterior",
                "ideb_atual",
                "comparavel",
                "variacao_pontos",
                "motivo_recusa",
            )
            if chave in contexto_rede
        },
        "faltantes": faltantes,
    }


def _secao_avanco(
    base: _Base,
    municipio: Municipio,
    rede_ok: str | None,
    etapa: str,
    ano_censo: int,
    limite: int,
    avanco_disponivel: bool,
    infraestrutura_disponivel: bool,
) -> dict[str, Any]:
    """Uma etapa: ciclos, denominador, avanço, queda e contexto."""
    anos, cobertura_arquivo = _ciclos_ideb_cidade(
        base, municipio.codigo_ibge, etapa
    )
    ano_atual = anos[-1] if anos else None
    ano_anterior = anos[-2] if len(anos) >= 2 else None
    universo = _universo_avanco(
        base, municipio, rede_ok, etapa, ano_censo,
        ano_anterior, ano_atual,
    )
    total_universo = len(universo) if universo is not None else None

    redes_contexto: list[str] = []
    if rede_ok == "publica":
        redes_contexto.append("publica")
    for rede in REDES:
        if universo and any(e.get("rede") == rede for e in universo):
            redes_contexto.append(rede)
    if rede_ok and rede_ok not in redes_contexto:
        redes_contexto.append(rede_ok)
    if not redes_contexto:
        redes_contexto = ["municipal", "estadual"]
    contextos = {
        rede: _contexto_rede_avanco(
            base, municipio.codigo_ibge, etapa, rede,
            ano_anterior, ano_atual,
        )
        for rede in redes_contexto
    }

    secao: dict[str, Any] = {
        "etapa": etapa,
        "rotulo": ETAPAS[etapa][0],
        "ciclos_comparados": {
            "ano_anterior": ano_anterior,
            "ano_atual": ano_atual,
            "anos_entre_ciclos": (
                ano_atual - ano_anterior
                if ano_anterior is not None and ano_atual is not None
                else None
            ),
            "metodo": (
                "dois ciclos mais recentes com IDEB divulgado para "
                "escolas da cidade nesta etapa; escola só entra na "
                "comparação com IDEB divulgado nos dois, e IDEB de "
                "outro ciclo não substitui o faltante"
            ),
            "cobertura_arquivo_ideb": [
                cobertura_arquivo.get(
                    ano,
                    {
                        "ano": ano,
                        "motivo": (
                            "cobertura do arquivo de escolas "
                            "indisponível nesta base para este "
                            "ciclo; ausência não é zero"
                        ),
                    },
                )
                for ano in (ano_anterior, ano_atual)
                if ano is not None
            ],
        },
        "denominador": {
            "universo": (
                "escolas em atividade no Censo mais recente da "
                f"base ({ano_censo}), no município"
                + (f", rede {rede_ok}" if rede_ok else "")
                + ", com matrículas declaradas maiores que zero "
                "na etapa"
            ),
            "escolas_no_universo": total_universo,
            "escolas_comparaveis": None,
            "escolas_excluidas": None,
            "excluidas_por_motivo": [],
        },
        "cobertura": {
            "percentual_comparaveis": None,
            "limiar_percentual_declarado": _LIMIAR_COBERTURA_AVANCO,
            "abaixo_do_limiar": None,
        },
        "contexto_redes": [contextos[rede] for rede in redes_contexto],
        "alertas": [],
    }
    if total_universo is None:
        secao["denominador"]["motivo"] = (
            "a base leve em cache é anterior ao diretório de busca "
            "por nome, então nem o universo de escolas da cidade é "
            "conhecido a partir dela; nenhum denominador é estimado "
            "do agregado por município"
        )
        secao["cobertura"]["motivo"] = secao["denominador"]["motivo"]
    elif not total_universo:
        secao["cobertura"]["motivo"] = (
            "nenhuma escola em atividade com matrículas declaradas "
            "na etapa neste recorte; cobertura percentual "
            "indisponível, não é zero"
        )

    if not avanco_disponivel:
        secao["comparacao_disponivel"] = False
        secao["motivo"] = (
            "a base que respondeu não traz o IDEB dos dois ciclos "
            "por escola (base leve anterior a esta ferramenta ou "
            "base sem o IDEB por escola carregado); avanço nenhum é "
            "calculado a partir do agregado por município e "
            "comparáveis/excluídas saem indisponíveis, nunca zero"
        )
        secao["contagens"] = {
            "avancaram": None,
            "cairam": None,
            "estaveis": None,
        }
        secao["escolas_que_avancaram"] = []
        secao["escolas_com_queda"] = []
        return secao
    if ano_anterior is None or ano_atual is None:
        secao["comparacao_disponivel"] = False
        secao["motivo"] = (
            "menos de dois ciclos com IDEB divulgado para escolas "
            "da cidade nesta etapa na base; sem par de ciclos não "
            "há avanço nem queda para calcular, e faltante nunca "
            "vira zero"
        )
        if total_universo is not None:
            secao["denominador"]["escolas_comparaveis"] = 0
            secao["denominador"]["escolas_excluidas"] = total_universo
            secao["denominador"]["excluidas_por_motivo"] = [
                {
                    "motivo": "sem_dois_ciclos_na_base",
                    "escolas": total_universo,
                    "explicacao": secao["motivo"],
                }
            ]
            secao["cobertura"]["percentual_comparaveis"] = (
                _percentual(0, total_universo)
            )
            secao["cobertura"]["abaixo_do_limiar"] = bool(total_universo)
        secao["contagens"] = {"avancaram": 0, "cairam": 0, "estaveis": 0}
        secao["escolas_que_avancaram"] = []
        secao["escolas_com_queda"] = []
        return secao

    comparaveis: list[dict[str, Any]] = []
    excluidas: dict[str, int] = {}
    for escola in universo or []:
        tem_anterior = ano_anterior in escola["ideb_por_ano"]
        tem_atual = ano_atual in escola["ideb_por_ano"]
        if tem_anterior and tem_atual:
            rede_escola = escola.get("rede")
            contexto = contextos.get(rede_escola) or (
                _contexto_rede_avanco(
                    base, municipio.codigo_ibge, etapa, rede_escola,
                    ano_anterior, ano_atual,
                )
            )
            comparaveis.append(
                _escola_avanco(
                    base, escola, etapa, ano_censo,
                    ano_anterior, ano_atual,
                    infraestrutura_disponivel, contexto,
                )
            )
        elif tem_atual:
            excluidas["sem_ideb_ciclo_anterior"] = (
                excluidas.get("sem_ideb_ciclo_anterior", 0) + 1
            )
        elif tem_anterior:
            excluidas["sem_ideb_ciclo_atual"] = (
                excluidas.get("sem_ideb_ciclo_atual", 0) + 1
            )
        else:
            excluidas["sem_ideb_nos_dois_ciclos"] = (
                excluidas.get("sem_ideb_nos_dois_ciclos", 0) + 1
            )

    avancaram = sorted(
        (e for e in comparaveis if e["variacao_pontos"] > 0),
        key=lambda e: (-e["variacao_pontos"], e["nome"] or "",
                       e["codigo_inep"]),
    )
    cairam = sorted(
        (e for e in comparaveis if e["variacao_pontos"] < 0),
        key=lambda e: (e["variacao_pontos"], e["nome"] or "",
                       e["codigo_inep"]),
    )
    estaveis = [e for e in comparaveis if e["variacao_pontos"] == 0]
    total_comparaveis = len(comparaveis)
    percentual = _percentual(total_comparaveis, total_universo or 0)
    abaixo = (
        percentual is not None and percentual < _LIMIAR_COBERTURA_AVANCO
    )

    secao["comparacao_disponivel"] = True
    secao["denominador"]["escolas_comparaveis"] = total_comparaveis
    secao["denominador"]["escolas_excluidas"] = sum(excluidas.values())
    secao["denominador"]["excluidas_por_motivo"] = [
        {
            "motivo": motivo,
            "escolas": excluidas[motivo],
            "explicacao": _MOTIVOS_EXCLUSAO_AVANCO[motivo],
        }
        for motivo in _MOTIVOS_EXCLUSAO_AVANCO
        if excluidas.get(motivo)
    ]
    secao["cobertura"]["percentual_comparaveis"] = percentual
    secao["cobertura"]["abaixo_do_limiar"] = abaixo
    secao["contagens"] = {
        "avancaram": len(avancaram),
        "cairam": len(cairam),
        "estaveis": len(estaveis),
        "percentual_que_avancou_entre_comparaveis": _percentual(
            len(avancaram), total_comparaveis
        ),
        "variacao_mediana_pontos": (
            round(
                _mediana(
                    [e["variacao_pontos"] for e in comparaveis]
                ),
                2,
            )
            if comparaveis
            else None
        ),
    }
    if not comparaveis:
        secao["contagens"]["motivo"] = (
            "nenhuma escola comparável nos dois ciclos neste "
            "recorte; mediana e percentual indisponíveis, nunca zero"
        )
    secao["ordem"] = (
        "escolas que avançaram ordenadas pela variação de IDEB "
        "entre os dois ciclos (maior avanço primeiro) e escolas "
        "com queda pela maior queda primeiro; ordem de variação "
        "não é ranking de qualidade, posição não é nota e nada "
        "aqui recomenda matrícula"
    )
    secao["escolas_que_avancaram"] = avancaram[:limite]
    secao["escolas_com_queda"] = cairam[:limite]
    secao["retornadas"] = {
        "avancaram": min(len(avancaram), limite),
        "cairam": min(len(cairam), limite),
        "limite_por_lista": limite,
        "pode_haver_mais_avancaram": len(avancaram) > limite,
        "pode_haver_mais_cairam": len(cairam) > limite,
    }
    if abaixo:
        secao["alertas"].append(
            f"Cobertura baixa nesta etapa: só {total_comparaveis} de "
            f"{total_universo} escolas do universo "
            f"({_fmt_numero(percentual)}%) têm IDEB divulgado nos "
            f"dois ciclos, abaixo do limiar declarado de "
            f"{_fmt_numero(_LIMIAR_COBERTURA_AVANCO, 0)}%; a história "
            "contada é a dessas escolas, não a da cidade inteira."
        )
    if 0 < total_comparaveis < 5:
        secao["alertas"].append(
            f"Poucas escolas comparáveis nesta etapa "
            f"({total_comparaveis}): o avanço ou a queda de uma "
            "escola pesa muito na leitura; trate como história "
            "dessas escolas, com o denominador ao lado."
        )
    if not avancaram and comparaveis:
        secao["alertas"].append(
            "Nenhuma escola comparável avançou entre os dois "
            "ciclos nesta etapa; estabilidade e queda vão contadas "
            "ao lado, sem linguagem de culpa."
        )
    return secao


def _cartao_compartilhavel_avanco(
    municipio: Municipio,
    secoes: list[dict[str, Any]],
    ano_censo: int,
    base_tipo: str,
    disponivel: bool,
) -> str:
    """Cartão textual compartilhável, com cobertura, limites e links."""
    linhas = [
        f"Escolas que avançaram em {municipio.nome}/{municipio.uf} "
        "— histórias de melhoria com contexto, sem ranking de "
        "qualidade e sem recomendação de matrícula",
        f"Censo Escolar de {ano_censo} · IDEB bienal, ciclos em "
        f"cada etapa · base {base_tipo}",
        "",
    ]
    if not disponivel:
        linhas += [
            "A base que respondeu ainda não traz o IDEB dos dois "
            "ciclos por escola, então nenhum avanço é calculado "
            "aqui — parcialidade declarada, nada estimado do "
            "agregado por município.",
            "",
        ]
    for secao in secoes:
        ciclos = secao["ciclos_comparados"]
        denominador = secao["denominador"]
        cobertura = secao["cobertura"]
        linhas.append(f"{secao['rotulo']}:")
        if ciclos["ano_anterior"] is not None:
            linhas.append(
                f"   Ciclos comparados: IDEB de "
                f"{ciclos['ano_anterior']} para {ciclos['ano_atual']}."
            )
        else:
            linhas.append(
                "   Sem dois ciclos com IDEB divulgado para "
                "comparar nesta etapa."
            )
        if denominador["escolas_comparaveis"] is not None:
            linhas.append(
                f"   Cobertura: {denominador['escolas_comparaveis']} "
                f"de {denominador['escolas_no_universo']} escolas "
                "do universo com IDEB divulgado nos dois ciclos"
                + (
                    f" ({_fmt_numero(cobertura['percentual_comparaveis'])}%)"
                    if cobertura["percentual_comparaveis"] is not None
                    else ""
                )
                + f"; {denominador['escolas_excluidas']} fora da "
                "comparação por ausência de IDEB num dos ciclos "
                "(ausência não é zero nem queda)."
            )
            if cobertura["abaixo_do_limiar"]:
                linhas.append(
                    "   Cobertura abaixo do limiar declarado de "
                    f"{_fmt_numero(_LIMIAR_COBERTURA_AVANCO, 0)}%: "
                    "a história é a das escolas comparáveis, não a "
                    "da cidade inteira."
                )
        else:
            linhas.append(
                "   Cobertura indisponível nesta base (nunca zero)."
            )
        for escola in secao["escolas_que_avancaram"][:3]:
            linhas.append(
                f"   Avançou: {escola['nome']} (rede "
                f"{escola['rede'] or 'não declarada'}) — IDEB de "
                f"{_fmt_numero(escola['ideb_anterior']['ideb'])} em "
                f"{escola['ideb_anterior']['ano']} para "
                f"{_fmt_numero(escola['ideb_atual']['ideb'])} em "
                f"{escola['ideb_atual']['ano']} "
                f"({_fmt_numero(escola['variacao_pontos'], 2)} "
                "pontos)."
            )
        contagens = secao["contagens"]
        if contagens.get("cairam"):
            linhas.append(
                f"   Também com o mesmo cuidado: "
                f"{contagens['cairam']} escola(s) comparável(is) "
                "com queda no período e "
                f"{contagens['estaveis']} estável(is) — queda é "
                "sinal para entender, não culpa."
            )
        linhas.append("")
    linhas += [
        "Limites: IDEB é bienal e reflete contexto socioeconômico "
        "e participação, não só a escola; faltante nunca é zero; "
        "rendimento é do município/rede, não da escola; sem "
        "endereço, bairro ou distância na fonte; ENEM por escola "
        "não é divulgado pelo INEP desde 2015. Ordem por variação "
        "não é ranking de qualidade nem recomenda matrícula.",
        "Fonte: INEP — Censo Escolar, IDEB e Taxas de Rendimento "
        "Escolar (dados abertos).",
        f"Projeto: {_URL_PROJETO}",
        f"Página dos projetos: {_URL_VITRINE}",
    ]
    return "\n".join(linhas)


def _roteiro_conselho_avanco(
    municipio: Municipio,
    secoes: list[dict[str, Any]],
    disponivel: bool,
) -> list[dict[str, str]]:
    """Perguntas para o conselho escolar entender o avanço, não só celebrá-lo."""
    comparaveis = sum(
        secao["denominador"]["escolas_comparaveis"] or 0
        for secao in secoes
    )
    universo = sum(
        secao["denominador"]["escolas_no_universo"] or 0
        for secao in secoes
    )
    excluidas = sum(
        secao["denominador"]["escolas_excluidas"] or 0
        for secao in secoes
    )
    cairam = sum(secao["contagens"].get("cairam") or 0 for secao in secoes)
    perguntas = [
        {
            "tema": "cobertura_e_denominador",
            "fato_da_fonte": (
                f"Em {municipio.nome}/{municipio.uf}, "
                f"{comparaveis} de {universo} escolas do universo "
                "(contagem por etapa; uma escola pode contar em "
                "mais de uma) têm IDEB divulgado nos dois ciclos "
                f"comparados e {excluidas} ficaram fora por "
                "ausência num dos ciclos."
                if disponivel
                else "A base que respondeu não traz o IDEB dos "
                "dois ciclos por escola, então comparáveis e "
                "excluídas estão indisponíveis nesta resposta."
            ),
            "lacuna_da_fonte": (
                "A fonte não diz por que cada escola ficou sem "
                "IDEB divulgado (participação, tamanho da turma "
                "avaliada, etapa nova) nem quem são as escolas "
                "fora da comparação."
            ),
            "pergunta_sugerida": (
                "Quais escolas ficaram fora da comparação e o que "
                "a rede sabe sobre elas — a história do avanço "
                "vale para a cidade ou só para as comparáveis?"
            ),
        },
        {
            "tema": "participacao_e_contexto",
            "fato_da_fonte": (
                "O IDEB combina aprendizagem e fluxo e reflete "
                "contexto socioeconômico e participação, não só "
                "a escola; o contexto da rede no mesmo período "
                "vai ao lado de cada escola nesta resposta."
            ),
            "lacuna_da_fonte": (
                "Nível socioeconômico das famílias, rotatividade "
                "de alunos e professores e participação detalhada "
                "por escola não constam nesta base."
            ),
            "pergunta_sugerida": (
                "O avanço veio acompanhado de mudança de "
                "participação, de público atendido ou de equipe "
                "— e o que a escola atribui à própria prática?"
            ),
        },
        {
            "tema": "rendimento_e_fluxo",
            "fato_da_fonte": (
                "Ao lado do avanço vai o rendimento (aprovação, "
                "reprovação e abandono) do município e da rede, "
                "rotulado como agregado — não é a taxa da escola."
            ),
            "lacuna_da_fonte": (
                "Taxa de rendimento por escola não consta nesta "
                "base; aprovação subindo sem aprendizagem também "
                "levanta o IDEB pelo componente de fluxo."
            ),
            "pergunta_sugerida": (
                "Como aprovação, reprovação e abandono da própria "
                "escola se moveram no período, e a aprendizagem "
                "acompanhou o fluxo?"
            ),
        },
        {
            "tema": "infraestrutura_e_condicoes",
            "fato_da_fonte": (
                "A infraestrutura resumida declarada no Censo "
                "(biblioteca, laboratórios, quadra, internet, "
                "banheiro acessível) vai ao lado de cada escola "
                "listada, com 'sem informação' dito assim."
            ),
            "lacuna_da_fonte": (
                "Declaração de existência não diz estado, uso, "
                "acervo, manutenção nem equipe para usar cada "
                "espaço."
            ),
            "pergunta_sugerida": (
                "Que condições materiais e de equipe sustentaram "
                "o avanço — e o que ainda falta para ele se "
                "manter?"
            ),
        },
        {
            "tema": "queda_sem_culpa",
            "fato_da_fonte": (
                f"{cairam} escola(s) comparável(is) tiveram queda "
                "entre os dois ciclos e vão listadas com o mesmo "
                "cuidado, sem linguagem de culpa."
                if disponivel
                else "Sem os dois ciclos por escola nesta base, "
                "queda nenhuma é calculada nem insinuada."
            ),
            "lacuna_da_fonte": (
                "A fonte não explica a queda: troca de direção, "
                "obra, mudança de público e participação também "
                "movem o IDEB."
            ),
            "pergunta_sugerida": (
                "O que mudou nas escolas com queda e que apoio a "
                "rede oferece antes de qualquer cobrança?"
            ),
        },
        {
            "tema": "sustentabilidade_e_transparencia",
            "fato_da_fonte": (
                "O avanço medido é entre dois ciclos bienais do "
                "IDEB, com ano explícito; o próximo ciclo pode "
                "confirmar ou reverter o movimento."
            ),
            "lacuna_da_fonte": (
                "Plano pedagógico, formação de professores, "
                "financiamento e metas da escola não constam "
                "nesta base."
            ),
            "pergunta_sugerida": (
                "Que práticas a escola quer manter e compartilhar "
                "com a rede, e como o conselho acompanha os "
                "próximos ciclos com a mesma cobertura declarada?"
            ),
        },
    ]
    return perguntas


def escolas_que_avancaram_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    etapa: str = "",
    rede: str = "",
    limite: int = _LIMITE_AVANCO_PADRAO,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Escolas que mais avançaram na cidade entre os dois ciclos do IDEB.

    Histórias de melhoria com contexto, sem ranking de qualidade e
    sem recomendação de matrícula: por etapa (anos iniciais, anos
    finais e ensino médio, ou a etapa pedida) e rede, as escolas com
    maior avanço de IDEB entre os dois ciclos mais recentes com
    divulgação na cidade e as com queda, ordenadas só pela variação,
    sempre com ano, cobertura e denominador explícitos — escolas
    comparáveis, excluídas e o motivo de cada exclusão, com alerta
    quando a cobertura fica abaixo do limiar declarado. Ao lado de
    cada escola vão rendimento do município/rede rotulado como
    agregado, infraestrutura declarada e o movimento da rede no
    mesmo período, para separar avanço da escola de movimento
    geral. Ausência de IDEB nunca vira zero nem queda: escola sem
    os dois ciclos fica fora da comparação e é contada. Termina com
    cartão compartilhável (cidade, etapa, ciclos, cobertura, fonte
    e links) e roteiro de perguntas para o conselho escolar e a
    sociedade civil entenderem o avanço, não só celebrá-lo.
    Responde sobre a base leve com o diretório ampliado (IDEB dos
    dois ciclos por escola) e sobre a completa com os mesmos
    números; asset leve anterior declara a parcialidade e não
    calcula avanço nenhum a partir do agregado.
    """
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
        etapa_ok = _resolver_etapa(etapa)
        if etapa_ok and etapa_ok not in _ETAPAS_FICHA_SIMPLES:
            raise _ErroConsulta(
                "IDEB só existe para anos_iniciais, anos_finais e "
                "ensino_medio; creche, pré-escola e EJA não têm IDEB."
            )
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}
    limite_ok = max(
        1, min(int(limite or _LIMITE_AVANCO_PADRAO), _LIMITE_AVANCO_MAXIMO)
    )
    etapas = [etapa_ok] if etapa_ok else list(_ETAPAS_FICHA_SIMPLES)

    def consultar(base: _Base) -> dict[str, Any]:
        ano_censo = base.ano_censo(0)
        if base.leve:
            avanco_disponivel = (
                base_leve.TABELA_BUSCA in base.tabelas
                and set(base_leve.COLUNAS_BUSCA_AVANCO)
                <= base.colunas(base_leve.TABELA_BUSCA)
            )
        else:
            avanco_disponivel = "ideb_escola" in base.tabelas
        infraestrutura_disponivel, _pressao = (
            _disponibilidade_comparacao(base)
        )
        secoes = [
            _secao_avanco(
                base, municipio, rede_ok, etapa_secao, ano_censo,
                limite_ok, avanco_disponivel,
                infraestrutura_disponivel,
            )
            for etapa_secao in etapas
        ]
        # Resumo plano das escolas listadas, para a exportação
        # CSV/Markdown sair em linhas limpas; o detalhe de cada
        # escola (rendimento, infraestrutura e contexto) vai nas
        # seções por etapa, sem duplicar a resposta inteira.
        escolas_listadas: list[dict[str, Any]] = []
        for secao in secoes:
            for lista, direcao in (
                ("escolas_que_avancaram", "avanco"),
                ("escolas_com_queda", "queda"),
            ):
                for posicao, escola in enumerate(
                    secao[lista], start=1
                ):
                    escolas_listadas.append(
                        {
                            "etapa": secao["etapa"],
                            "lista": direcao,
                            "posicao_na_lista": posicao,
                            "codigo_inep": escola["codigo_inep"],
                            "nome": escola["nome"],
                            "rede": escola["rede"],
                            "matriculas_etapa": escola[
                                "matriculas_etapa"
                            ],
                            "matriculas_total": escola[
                                "matriculas_total"
                            ],
                            "ano_anterior": escola["ideb_anterior"][
                                "ano"
                            ],
                            "ideb_anterior": escola["ideb_anterior"][
                                "ideb"
                            ],
                            "ano_atual": escola["ideb_atual"]["ano"],
                            "ideb_atual": escola["ideb_atual"]["ideb"],
                            "variacao_pontos": escola[
                                "variacao_pontos"
                            ],
                            "taxa_aprovacao_municipio_rede": escola[
                                "rendimento_municipio_rede"
                            ].get("taxa_aprovacao"),
                            "ano_rendimento": escola[
                                "rendimento_municipio_rede"
                            ].get("ano"),
                            "variacao_ideb_rede_municipio": escola[
                                "contexto_rede"
                            ].get("variacao_pontos"),
                        }
                    )
        anos_rendimento = base.anos_rendimento()
        ano_rendimento = anos_rendimento[-1] if anos_rendimento else None
        alertas = [
            "Histórias de melhoria com contexto, sem ranking de "
            "qualidade: a ordem das listas é só a variação de IDEB "
            "entre os dois ciclos, posição não é nota de qualidade "
            "e nada aqui recomenda matrícula. IDEB reflete "
            "contexto socioeconômico e participação, não só a "
            "escola.",
            "Escola sem IDEB divulgado num dos ciclos fica fora da "
            "comparação e é contada no denominador com o motivo; "
            "ausência nunca vira zero nem queda. Queda é listada "
            "com o mesmo cuidado, sem linguagem de culpa.",
            "Rendimento é o agregado do município e da rede, "
            "rotulado como tal — não é a taxa da escola. Sem "
            "endereço, bairro ou distância na fonte, e ENEM por "
            "escola não é divulgado pelo INEP desde 2015; o IDEB é "
            "bienal e o ano de cada ciclo vai declarado.",
        ]
        parcial_motivos: list[str] = []
        if not avanco_disponivel:
            parcial_motivos.append(
                "base sem o IDEB dos dois ciclos por escola (asset "
                "leve anterior a esta ferramenta ou base sem o "
                "IDEB por escola): avanço, comparáveis e excluídas "
                "indisponíveis nessa base, declarados e nunca "
                "estimados do agregado"
            )
            alertas.append(
                "A base que respondeu é anterior a esta "
                "ferramenta: apague o cache da base leve para "
                "baixar o asset mais recente na próxima consulta "
                "(quando a release nova trouxer o diretório com "
                "os dois ciclos por escola) ou gere a base "
                "completa com `escola-da-minha-cidade-atualizar`. "
                "Enquanto isso, denominador conhecido, contexto "
                "da rede e limites respondem, sem avanço calculado."
            )
        for secao in secoes:
            if secao["cobertura"]["abaixo_do_limiar"]:
                parcial_motivos.append(
                    f"cobertura baixa em {secao['etapa']}: "
                    f"{secao['denominador']['escolas_comparaveis']} "
                    f"de {secao['denominador']['escolas_no_universo']} "
                    "escolas comparáveis, abaixo do limiar "
                    "declarado; a leitura é a das comparáveis, "
                    "não a da cidade inteira"
                )
            elif avanco_disponivel and not secao["comparacao_disponivel"]:
                parcial_motivos.append(
                    f"sem comparação em {secao['etapa']}: "
                    + secao["motivo"]
                )
        if not infraestrutura_disponivel and avanco_disponivel:
            parcial_motivos.append(
                "base leve anterior à comparação de escolas: "
                "infraestrutura por escola indisponível nessa "
                "base, declarada em cada escola e nunca estimada "
                "do agregado"
            )
        for secao in secoes:
            alertas.extend(secao["alertas"])
        resposta: dict[str, Any] = {
            "municipio": _bloco_municipio(municipio),
            "ano_censo": ano_censo,
            "ano_rendimento": ano_rendimento,
            "filtro": {
                "etapa": etapa_ok,
                "rede": rede_ok,
                "limite_por_lista": limite_ok,
            },
            "comparacao_disponivel": avanco_disponivel,
            "limiar_cobertura_percentual": _LIMIAR_COBERTURA_AVANCO,
            "etapas": secoes,
            "escolas_listadas": escolas_listadas,
            "roteiro_conselho_escolar": _roteiro_conselho_avanco(
                municipio, secoes, avanco_disponivel
            ),
            "cartao_compartilhavel": _cartao_compartilhavel_avanco(
                municipio, secoes, ano_censo, base.tipo,
                avanco_disponivel,
            ),
            "alertas": alertas,
            "cruzamento_sugerido": cruzamento_sugerido(
                municipio.codigo_ibge
            ),
            "fonte": montar_fonte(
                ano_censo=ano_censo,
                ano_ideb=base.ano_ideb(),
                ano_rendimento=ano_rendimento,
                amostra=sum(
                    secao["denominador"]["escolas_comparaveis"] or 0
                    for secao in secoes
                ),
                metodo=(
                    "Escolas em atividade no Censo mais recente da "
                    "base, no município (e na rede pedida), com "
                    "matrículas declaradas na etapa, comparadas "
                    "entre os dois ciclos mais recentes com IDEB "
                    "divulgado para escolas da cidade na etapa. Só "
                    "entra quem tem IDEB divulgado nos dois ciclos; "
                    "excluídas são contadas por motivo e ausência "
                    "nunca vira zero nem queda. Listas ordenadas "
                    "só pela variação em pontos, sem ranking de "
                    "qualidade nem recomendação de matrícula, com "
                    "cobertura e limiar declarados, rendimento do "
                    "município/rede rotulado como agregado, "
                    "infraestrutura declarada e movimento da rede "
                    "no mesmo período ao lado de cada escola."
                ),
            ),
        }
        if parcial_motivos:
            resposta["parcial"] = True
            resposta["parcial_motivos"] = parcial_motivos
        return resposta

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- itens essenciais

# Lista declarada de itens essenciais (issue #11): recorte citável da
# infraestrutura declarada no Censo, não juízo de qualidade. Cada item
# aponta para a coluna da base; o de acessibilidade é derivado do campo
# "sem nenhum recurso de acessibilidade listado" invertido — declarou
# que não tem nenhum recurso é "não tem declarado", campo vazio é sem
# declaração, e os dois nunca se misturam.
_LIMITE_ESSENCIAIS_PADRAO = 20
_LIMITE_ESSENCIAIS_MAXIMO = 100
_LIMIAR_COBERTURA_ESSENCIAIS = 50.0
_ITENS_ESSENCIAIS: tuple[dict[str, Any], ...] = (
    {
        "item": "biblioteca",
        "rotulo": "Biblioteca",
        "coluna": "infra_biblioteca",
        "invertido": False,
        "definicao": (
            "biblioteca declarada no Censo Escolar; sala de leitura "
            "não consta nesta base e não é estimada"
        ),
    },
    {
        "item": "laboratorio_informatica",
        "rotulo": "Laboratório de informática",
        "coluna": "infra_laboratorio_informatica",
        "invertido": False,
        "definicao": (
            "laboratório de informática declarado no Censo Escolar; "
            "existência declarada não diz equipamento, uso nem equipe"
        ),
    },
    {
        "item": "laboratorio_ciencias",
        "rotulo": "Laboratório de ciências",
        "coluna": "infra_laboratorio_ciencias",
        "invertido": False,
        "definicao": (
            "laboratório de ciências declarado no Censo Escolar; "
            "existência declarada não diz equipamento, uso nem equipe"
        ),
    },
    {
        "item": "quadra_esportes",
        "rotulo": "Quadra de esportes",
        "coluna": "infra_quadra_esportes",
        "invertido": False,
        "definicao": (
            "quadra de esportes declarada no Censo Escolar; "
            "existência declarada não diz estado nem cobertura"
        ),
    },
    {
        "item": "internet",
        "rotulo": "Acesso à internet",
        "coluna": "infra_internet",
        "invertido": False,
        "definicao": (
            "acesso à internet declarado no Censo Escolar; a fonte "
            "nesta base não diz se é internet para alunos nem o uso "
            "pedagógico"
        ),
    },
    {
        "item": "banda_larga",
        "rotulo": "Internet banda larga",
        "coluna": "infra_banda_larga",
        "invertido": False,
        "definicao": (
            "internet banda larga declarada no Censo Escolar; "
            "velocidade e uso por alunos não constam nesta base"
        ),
    },
    {
        "item": "agua_potavel",
        "rotulo": "Água potável",
        "coluna": "infra_agua_potavel",
        "invertido": False,
        "definicao": "água potável declarada no Censo Escolar",
    },
    {
        "item": "banheiro_acessivel",
        "rotulo": "Banheiro acessível",
        "coluna": "infra_banheiro_acessivel",
        "invertido": False,
        "definicao": (
            "banheiro acessível declarado no Censo Escolar; "
            "existência declarada não diz estado nem adequação"
        ),
    },
    {
        "item": "acessibilidade_algum_recurso",
        "rotulo": "Acessibilidade — algum recurso listado",
        "coluna": "infra_acessibilidade_inexistente",
        "invertido": True,
        "definicao": (
            "derivado do campo do Censo 'sem nenhum recurso de "
            "acessibilidade listado': declarou esse campo é não ter "
            "nenhum recurso listado; não declarou é ter algum "
            "recurso listado, sem dizer qual nem a adequação"
        ),
    },
)
_APELIDOS_ITEM_ESSENCIAL = {
    "acessibilidade": "acessibilidade_algum_recurso",
    "lab_informatica": "laboratorio_informatica",
    "lab_ciencias": "laboratorio_ciencias",
    "quadra": "quadra_esportes",
}


def _resolver_item_essencial(item: str) -> str | None:
    texto = normalizar_nome(item or "").lower().replace(" ", "_")
    if not texto:
        return None
    texto = _APELIDOS_ITEM_ESSENCIAL.get(texto, texto)
    if texto in {definicao["item"] for definicao in _ITENS_ESSENCIAIS}:
        return texto
    raise _ErroConsulta(
        f"Item essencial desconhecido: {item!r}. Use um da lista "
        "declarada: "
        + ", ".join(d["item"] for d in _ITENS_ESSENCIAIS)
        + " (ou deixe vazio para todos)."
    )


def _situacao_item_essencial(
    escola: dict[str, Any], definicao: dict[str, Any]
) -> str:
    """'tem', 'nao_tem_declarado' ou 'sem_declaracao' — nunca misturar."""
    valor = escola.get(definicao["coluna"])
    if valor is None:
        return "sem_declaracao"
    tem = not valor if definicao["invertido"] else bool(valor)
    return "tem" if tem else "nao_tem_declarado"


def _resumo_denominador_essencial(
    universo: int, com: int, sem: int, sem_declaracao: int
) -> dict[str, Any]:
    """Denominador explícito de um item: universo, declararam, cobertura."""
    declararam = com + sem
    cobertura = (
        round(100 * declararam / universo, 1) if universo else None
    )
    resumo: dict[str, Any] = {
        "universo_escolas": universo,
        "escolas_que_declararam": declararam,
        "escolas_com_o_item": com,
        "escolas_sem_o_item_declarado": sem,
        "escolas_sem_declaracao": sem_declaracao,
        "cobertura_declaracao_percentual": cobertura,
        "percentual_sem_o_item_entre_as_que_declararam": (
            round(100 * sem / declararam, 1) if declararam else None
        ),
        "percentual_com_o_item_entre_as_que_declararam": (
            round(100 * com / declararam, 1) if declararam else None
        ),
        "abaixo_do_limiar_cobertura": bool(
            cobertura is not None
            and cobertura < _LIMIAR_COBERTURA_ESSENCIAIS
        ),
    }
    if not universo:
        resumo["percentuais_motivo"] = (
            "nenhuma escola em atividade neste recorte; percentual "
            "indisponível, nunca zero"
        )
    elif not declararam:
        resumo["percentuais_motivo"] = (
            "nenhuma escola do recorte declarou o item; percentual "
            "entre as que declararam indisponível, nunca zero, e "
            "sem declaração não é 'não tem'"
        )
    return resumo


def _contagens_essencial_linhas(
    linhas: list[dict[str, Any]], definicao: dict[str, Any]
) -> tuple[int, int, int, int]:
    com = sem = sem_declaracao = 0
    for escola in linhas:
        situacao = _situacao_item_essencial(escola, definicao)
        if situacao == "tem":
            com += 1
        elif situacao == "nao_tem_declarado":
            sem += 1
        else:
            sem_declaracao += 1
    return len(linhas), com, sem, sem_declaracao


def _contagens_essencial_agregado(
    linhas_agregado: list[dict[str, Any]], definicao: dict[str, Any]
) -> tuple[int, int, int, int]:
    """Denominador a partir dos agregados da base leve, sem lista nominal."""
    fonte = definicao["coluna"].removeprefix("infra_")
    com = sum(
        linha[f"infra_{fonte}_{'sem' if definicao['invertido'] else 'com'}"]
        or 0
        for linha in linhas_agregado
    )
    sem = sum(
        linha[f"infra_{fonte}_{'com' if definicao['invertido'] else 'sem'}"]
        or 0
        for linha in linhas_agregado
    )
    sem_declaracao = sum(
        linha[f"infra_{fonte}_sem_informacao"] or 0
        for linha in linhas_agregado
    )
    universo = sum(linha["escolas"] for linha in linhas_agregado)
    return universo, com, sem, sem_declaracao


def _escola_essencial(
    escola: dict[str, Any],
    definicao: dict[str, Any],
    situacao: str,
    ano_censo: int,
) -> dict[str, Any]:
    etapas = _etapas_da_escola(escola)
    return {
        "codigo_inep": escola["codigo_inep"],
        "nome": escola["nome"],
        "rede": escola.get("rede"),
        "localizacao": escola.get("localizacao"),
        "etapas": etapas,
        "etapas_rotulos": [ETAPAS[etapa][0] for etapa in etapas],
        "matriculas_total": escola.get("matriculas_total"),
        "item": definicao["item"],
        "situacao_item": situacao,
        "ano_censo": ano_censo,
    }


def _secao_item_essencial(
    definicao: dict[str, Any],
    *,
    linhas: list[dict[str, Any]] | None,
    base: _Base,
    municipio: Municipio,
    rede_ok: str | None,
    etapa_ok: str | None,
    ano_censo: int,
    limite: int,
) -> dict[str, Any]:
    """Um item essencial: denominador, por rede/etapa e listas separadas.

    Com linha por escola (base completa ou diretório leve com
    infraestrutura), as listas nomeiam quem declarou não ter e, à
    parte, quem não declarou — ordem alfabética neutra. Sem linha por
    escola (asset leve anterior), o denominador vem do agregado por
    município/rede/etapa e a lista nominal sai indisponível declarada,
    sem nome estimado do agregado.
    """
    recorte = etapa_ok or "todas"
    if linhas is not None:
        universo, com, sem, sem_declaracao = _contagens_essencial_linhas(
            linhas, definicao
        )
        por_rede = []
        for rede in sorted({e.get("rede") or "" for e in linhas}):
            do_grupo = [
                e for e in linhas if (e.get("rede") or "") == rede
            ]
            por_rede.append(
                {
                    "rede": rede or None,
                    **_resumo_denominador_essencial(
                        *_contagens_essencial_linhas(do_grupo, definicao)
                    ),
                }
            )
        etapas_breakdown = [etapa_ok] if etapa_ok else list(ETAPAS)
        por_etapa = []
        for etapa in etapas_breakdown:
            campo = ETAPAS[etapa][1]
            do_grupo = [
                e for e in linhas if (e.get(campo) or 0) > 0
            ]
            por_etapa.append(
                {
                    "etapa": etapa,
                    "rotulo": ETAPAS[etapa][0],
                    **_resumo_denominador_essencial(
                        *_contagens_essencial_linhas(do_grupo, definicao)
                    ),
                }
            )
        ordenadas = sorted(
            linhas,
            key=lambda e: (e.get("nome") or "", e["codigo_inep"]),
        )
        sem_item = [
            _escola_essencial(e, definicao, "nao_tem_declarado", ano_censo)
            for e in ordenadas
            if _situacao_item_essencial(e, definicao)
            == "nao_tem_declarado"
        ]
        sem_decl = [
            _escola_essencial(e, definicao, "sem_declaracao", ano_censo)
            for e in ordenadas
            if _situacao_item_essencial(e, definicao) == "sem_declaracao"
        ]
    else:
        agregado = _linhas_agregado(
            base, municipio, rede_ok, recorte, ano_censo
        )
        universo, com, sem, sem_declaracao = (
            _contagens_essencial_agregado(agregado, definicao)
        )
        por_rede = [
            {
                "rede": linha["rede"] or None,
                **_resumo_denominador_essencial(
                    *_contagens_essencial_agregado([linha], definicao)
                ),
            }
            for linha in agregado
            if linha["escolas"]
        ]
        etapas_breakdown = [etapa_ok] if etapa_ok else list(ETAPAS)
        por_etapa = []
        for etapa in etapas_breakdown:
            agregado_etapa = _linhas_agregado(
                base, municipio, rede_ok, etapa, ano_censo
            )
            por_etapa.append(
                {
                    "etapa": etapa,
                    "rotulo": ETAPAS[etapa][0],
                    **_resumo_denominador_essencial(
                        *_contagens_essencial_agregado(
                            agregado_etapa, definicao
                        )
                    ),
                }
            )
        sem_item = []
        sem_decl = []
    secao: dict[str, Any] = {
        "item": definicao["item"],
        "rotulo": definicao["rotulo"],
        "definicao": definicao["definicao"],
        "ano_censo": ano_censo,
        **_resumo_denominador_essencial(
            universo, com, sem, sem_declaracao
        ),
        "limiar_cobertura_percentual_declarado": (
            _LIMIAR_COBERTURA_ESSENCIAIS
        ),
        "por_rede": por_rede,
        "por_etapa": por_etapa,
        "por_etapa_nota": (
            "contagem por etapa derivada de matrículas declaradas "
            "maiores que zero; uma escola pode contar em mais de uma "
            "etapa, então as etapas não somam o universo"
        ),
        "lista_nominal_disponivel": linhas is not None,
        "escolas_sem_o_item": sem_item[:limite],
        "escolas_sem_declaracao_lista": sem_decl[:limite],
        "retornadas": {
            "sem_o_item": min(len(sem_item), limite),
            "sem_declaracao": min(len(sem_decl), limite),
            "limite_por_lista": limite,
            "pode_haver_mais_sem_o_item": len(sem_item) > limite,
            "pode_haver_mais_sem_declaracao": len(sem_decl) > limite,
        },
        "ordem": (
            "listas em ordem alfabética pelo nome da escola, neutra; "
            "não é ranking de qualidade, posição não é nota e nada "
            "aqui recomenda matrícula"
        ),
    }
    if linhas is None:
        secao["lista_nominal_motivo"] = (
            "a base que respondeu não traz infraestrutura por escola "
            "(asset leve anterior à comparação de escolas ou sem o "
            "diretório); denominador, por rede e por etapa vêm do "
            "agregado por município e nenhuma escola é nomeada a "
            "partir dele"
        )
    return secao


def _cartao_compartilhavel_essenciais(
    municipio: Municipio,
    secoes: list[dict[str, Any]],
    ano_censo: int,
    base_tipo: str,
    rede_ok: str | None,
    etapa_ok: str | None,
    lista_nominal: bool,
) -> str:
    """Cartão textual compartilhável, com denominador, limites e links."""
    recorte = []
    if rede_ok:
        recorte.append(f"rede {rede_ok}")
    if etapa_ok:
        recorte.append(ETAPAS[etapa_ok][0])
    linhas = [
        f"Escolas sem itens essenciais declarados em "
        f"{municipio.nome}/{municipio.uf} — lista citável para cobrar "
        "a secretaria e o conselho, sem ranking de qualidade e sem "
        "recomendação de matrícula",
        f"Censo Escolar de {ano_censo} · escolas em atividade"
        + (f" · {', '.join(recorte)}" if recorte else "")
        + f" · base {base_tipo}",
        "",
    ]
    if not lista_nominal:
        linhas += [
            "A base que respondeu ainda não traz infraestrutura por "
            "escola, então nenhuma escola é nomeada aqui — só o "
            "denominador do agregado, com parcialidade declarada.",
            "",
        ]
    for secao in secoes:
        universo = secao["universo_escolas"]
        if not universo:
            linhas.append(
                f"{secao['rotulo']}: nenhuma escola em atividade "
                "neste recorte no Censo declarado."
            )
            continue
        percentual = secao[
            "percentual_sem_o_item_entre_as_que_declararam"
        ]
        linhas.append(
            f"{secao['rotulo']}: "
            f"{secao['escolas_sem_o_item_declarado']} de "
            f"{secao['escolas_que_declararam']} escolas que declararam "
            "disseram não ter"
            + (
                f" ({_fmt_numero(percentual)}%)"
                if percentual is not None
                else ""
            )
            + f"; {secao['escolas_sem_declaracao']} sem declaração "
            f"de {universo} no universo (cobertura de declaração "
            f"{_fmt_numero(secao['cobertura_declaracao_percentual'])}"
            "%; sem declaração não é 'não tem')."
        )
        if secao["abaixo_do_limiar_cobertura"]:
            linhas.append(
                "   Cobertura de declaração abaixo do limiar "
                f"declarado de "
                f"{_fmt_numero(_LIMIAR_COBERTURA_ESSENCIAIS, 0)}%: a "
                "leitura é a das escolas que declararam, não a da "
                "cidade inteira."
            )
        for escola in secao["escolas_sem_o_item"][:3]:
            linhas.append(
                f"   Declarou não ter: {escola['nome']} (rede "
                f"{escola['rede'] or 'não declarada'})."
            )
    linhas += [
        "",
        "Limites: item é o declarado no Censo do ano citado — "
        "existência declarada não diz estado, uso, acervo, manutenção "
        "nem equipe, e ausência de declaração nunca vira 'não tem'. "
        "Internet declarada não diz se é para alunos; sala de leitura "
        "não consta nesta base. Sem endereço, bairro ou distância na "
        "fonte; ENEM por escola não é divulgado pelo INEP desde "
        "2015. Ordem alfabética neutra, sem ranking de qualidade nem "
        "recomendação de matrícula, e sem juízo sobre gestão sem "
        "documento.",
        "Fonte: INEP — Censo Escolar, IDEB e Taxas de Rendimento "
        "Escolar (dados abertos).",
        f"Projeto: {_URL_PROJETO}",
        f"Página dos projetos: {_URL_VITRINE}",
    ]
    return "\n".join(linhas)


def _roteiro_cobranca_essenciais(
    municipio: Municipio,
    secoes: list[dict[str, Any]],
    ano_censo: int,
    lista_nominal: bool,
) -> list[dict[str, str]]:
    """Roteiro para secretaria/conselho: fato, lacuna e documento a pedir."""
    por_item = {secao["item"]: secao for secao in secoes}

    def fato(item: str, padrao: str) -> str:
        secao = por_item.get(item)
        if secao is None or not secao["universo_escolas"]:
            return padrao
        percentual = secao[
            "percentual_sem_o_item_entre_as_que_declararam"
        ]
        return (
            f"No Censo de {ano_censo}, em {municipio.nome}/"
            f"{municipio.uf}, {secao['escolas_sem_o_item_declarado']} "
            f"de {secao['escolas_que_declararam']} escolas que "
            f"declararam disseram não ter {secao['rotulo'].lower()}"
            + (
                f" ({_fmt_numero(percentual)}% das que declararam)"
                if percentual is not None
                else ""
            )
            + f", e {secao['escolas_sem_declaracao']} ficaram sem "
            f"declaração de {secao['universo_escolas']} no universo."
        )

    perguntas = [
        {
            "tema": "denominador_e_cobertura",
            "fato_da_fonte": (
                "Cada item desta resposta traz universo, escolas que "
                "declararam, sem o item declarado, sem declaração e "
                "cobertura de declaração do Censo de "
                f"{ano_censo}, por rede e etapa."
                if lista_nominal
                else "A base que respondeu traz o denominador do "
                "agregado por município, mas não nomeia escolas; a "
                "lista nominal está indisponível nesta resposta, "
                "declarada e nunca estimada."
            ),
            "lacuna_da_fonte": (
                "A fonte não diz por que uma escola ficou sem "
                "declaração nem confirma a declaração com vistoria; "
                "sem declaração não é 'não tem' e declarado não é "
                "conferido."
            ),
            "documento_a_pedir": (
                "relação oficial da rede com a situação atual de cada "
                "escola sem declaração, com data e responsável pela "
                "conferência"
            ),
            "pergunta_sugerida": (
                "Quais escolas sem declaração já foram conferidas "
                "pela secretaria, e a declaração do próximo Censo "
                "vai sair completa?"
            ),
        },
        {
            "tema": "biblioteca_e_leitura",
            "fato_da_fonte": fato(
                "biblioteca",
                "Biblioteca não entrou neste recorte ou não há "
                "escola em atividade nele no Censo declarado.",
            ),
            "lacuna_da_fonte": (
                "Sala de leitura não consta nesta base, e biblioteca "
                "declarada não diz acervo, horário, mediação de "
                "leitura nem equipe."
            ),
            "documento_a_pedir": (
                "inventário de biblioteca/sala de leitura por escola "
                "(acervo, espaço, horário e responsável) e plano de "
                "implantação onde falta"
            ),
            "pergunta_sugerida": (
                "Onde não há biblioteca declarada, qual é o plano, "
                "o prazo e a fonte de recurso — e o que existe hoje "
                "para leitura dos alunos?"
            ),
        },
        {
            "tema": "internet_e_laboratorios",
            "fato_da_fonte": fato(
                "internet",
                "Internet não entrou neste recorte ou não há escola "
                "em atividade nele no Censo declarado.",
            ),
            "lacuna_da_fonte": (
                "Internet e banda larga declaradas não dizem se o "
                "acesso é para alunos, a velocidade, os equipamentos "
                "nem o uso pedagógico; laboratório declarado não diz "
                "uso nem manutenção."
            ),
            "documento_a_pedir": (
                "contrato e relatório de conectividade por escola "
                "(velocidade, pontos de acesso para alunos) e "
                "inventário de laboratórios com estado de uso"
            ),
            "pergunta_sugerida": (
                "Nas escolas sem internet ou laboratório declarados, "
                "o que falta é contrato, equipamento, espaço ou "
                "equipe — e qual é o cronograma de cada um?"
            ),
        },
        {
            "tema": "quadra_agua_e_estrutura",
            "fato_da_fonte": fato(
                "quadra_esportes",
                "Quadra de esportes não entrou neste recorte ou não "
                "há escola em atividade nele no Censo declarado.",
            ),
            "lacuna_da_fonte": (
                "Quadra e água potável declaradas não dizem estado, "
                "cobertura, manutenção nem regularidade do "
                "abastecimento; a fonte não traz foto nem vistoria."
            ),
            "documento_a_pedir": (
                "laudo ou relatório de manutenção predial por escola "
                "e plano de obras/reparos com prioridade, prazo e "
                "responsável"
            ),
            "pergunta_sugerida": (
                "Qual é a ordem de prioridade das obras e reparos "
                "entre as escolas sem o item, com que critério e "
                "prazo público?"
            ),
        },
        {
            "tema": "acessibilidade",
            "fato_da_fonte": fato(
                "acessibilidade_algum_recurso",
                "Acessibilidade não entrou neste recorte ou não há "
                "escola em atividade nele no Censo declarado.",
            ),
            "lacuna_da_fonte": (
                "Ter algum recurso listado não diz qual recurso nem "
                "se ele atende quem precisa; banheiro acessível "
                "declarado não diz estado nem adequação."
            ),
            "documento_a_pedir": (
                "diagnóstico de acessibilidade por escola (rotas, "
                "banheiros, sinalização) e plano de adequação com "
                "prazo e responsável"
            ),
            "pergunta_sugerida": (
                "Quais escolas declararam nenhum recurso de "
                "acessibilidade e qual é o plano de adequação de "
                "cada uma, ouvido o conselho e as famílias?"
            ),
        },
        {
            "tema": "plano_prazo_e_acompanhamento",
            "fato_da_fonte": (
                "A lista é do Censo de "
                f"{ano_censo} e separa quem declarou não ter de quem "
                "não declarou, por rede e etapa, sem ranking de "
                "qualidade."
            ),
            "lacuna_da_fonte": (
                "Plano, orçamento, obra em andamento e promessa de "
                "gestão não constam nesta base; nenhum juízo sobre "
                "gestão sai sem documento."
            ),
            "documento_a_pedir": (
                "ata do conselho/secretaria com plano, responsáveis, "
                "prazos, fonte de recurso e data de revisão pública "
                "do andamento"
            ),
            "pergunta_sugerida": (
                "A secretaria assume um plano público, item a item e "
                "escola a escola, com prazo e revisão no conselho — "
                "e como a sociedade civil acompanha?"
            ),
        },
    ]
    return perguntas


def escolas_sem_itens_essenciais_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
    item: str = "",
    limite: int = _LIMITE_ESSENCIAIS_PADRAO,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Escolas sem itens essenciais declarados na cidade, com denominador.

    Lista citável para cobrar a secretaria e o conselho: para cada
    item da lista declarada (biblioteca, laboratórios de informática
    e de ciências, quadra, internet, banda larga, água potável,
    banheiro acessível e acessibilidade — algum recurso listado),
    escolas em atividade do Censo mais recente que declararam não
    ter o item, separadas das que não declararam — ausência de
    declaração nunca vira "não tem". Cada item traz universo,
    escolas que declararam, com/sem o item, sem declaração,
    cobertura de declaração percentual com limiar declarado e
    percentual sem o item entre as que declararam, por rede e por
    etapa (filtro de rede/etapa/item opcional), em ordem alfabética
    neutra, sem ranking de qualidade nem recomendação de matrícula.
    Termina com cartão compartilhável e roteiro de cobrança cidadã
    (fato da fonte, lacuna da fonte, documento a pedir e pergunta
    sugerida). Responde na base leve com o diretório com
    infraestrutura e na completa com os mesmos números; asset leve
    anterior declara a parcialidade, mantém o denominador do
    agregado e não nomeia escola nenhuma a partir dele.
    """
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
        etapa_ok = _resolver_etapa(etapa)
        item_ok = _resolver_item_essencial(item)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}
    limite_ok = max(
        1, min(int(limite or _LIMITE_ESSENCIAIS_PADRAO),
               _LIMITE_ESSENCIAIS_MAXIMO)
    )
    definicoes = [
        definicao
        for definicao in _ITENS_ESSENCIAIS
        if item_ok is None or definicao["item"] == item_ok
    ]

    def consultar(base: _Base) -> dict[str, Any]:
        ano_censo = base.ano_censo(0)
        linhas: list[dict[str, Any]] | None = None
        if base.leve:
            colunas_busca = (
                base.colunas(base_leve.TABELA_BUSCA)
                if base_leve.TABELA_BUSCA in base.tabelas
                else set()
            )
            infra_no_diretorio = all(
                definicao["coluna"] in colunas_busca
                for definicao in _ITENS_ESSENCIAIS
            )
            ano_diretorio = None
            if base_leve.TABELA_BUSCA in base.tabelas:
                linha_ano = base.conexao.execute(
                    f"SELECT MAX(ano_censo) FROM {base_leve.TABELA_BUSCA}"
                ).fetchone()
                ano_diretorio = linha_ano[0] if linha_ano else None
            if infra_no_diretorio and ano_diretorio == ano_censo:
                condicoes = ["ano_censo = ?", "codigo_ibge = ?"]
                parametros: list[Any] = [ano_censo, municipio.codigo_ibge]
                if rede_ok == "publica":
                    condicoes.append(
                        "rede IN ('federal', 'estadual', 'municipal')"
                    )
                elif rede_ok:
                    condicoes.append("rede = ?")
                    parametros.append(rede_ok)
                if etapa_ok:
                    condicoes.append(f"{ETAPAS[etapa_ok][1]} > 0")
                linhas = [
                    dict(linha)
                    for linha in base.conexao.execute(
                        f"SELECT * FROM {base_leve.TABELA_BUSCA} WHERE "
                        + " AND ".join(condicoes)
                        + " ORDER BY nome, codigo_inep",
                        parametros,
                    )
                ]
        else:
            colunas_escola = base.colunas("escolas")
            faltando = [
                definicao["coluna"]
                for definicao in _ITENS_ESSENCIAIS
                if definicao["coluna"] not in colunas_escola
            ]
            if faltando:
                raise _ErroConsulta(
                    "A base completa local é anterior aos itens de "
                    "infraestrutura por escola e não traz "
                    + ", ".join(faltando)
                    + "; nenhum item é estimado.",
                    instrucao=_instrucao_atualizar(),
                )
            condicoes = [
                "ano_censo = ?",
                "codigo_ibge = ?",
                "situacao = 'em_atividade'",
            ]
            parametros = [ano_censo, municipio.codigo_ibge]
            if rede_ok == "publica":
                condicoes.append(
                    "rede IN ('federal', 'estadual', 'municipal')"
                )
            elif rede_ok:
                condicoes.append("rede = ?")
                parametros.append(rede_ok)
            if etapa_ok:
                condicoes.append(f"{ETAPAS[etapa_ok][1]} > 0")
            linhas = [
                dict(linha)
                for linha in base.conexao.execute(
                    "SELECT * FROM escolas WHERE "
                    + " AND ".join(condicoes)
                    + " ORDER BY nome, codigo_inep",
                    parametros,
                )
            ]
        secoes = [
            _secao_item_essencial(
                definicao,
                linhas=linhas,
                base=base,
                municipio=municipio,
                rede_ok=rede_ok,
                etapa_ok=etapa_ok,
                ano_censo=ano_censo,
                limite=limite_ok,
            )
            for definicao in definicoes
        ]
        lista_nominal = linhas is not None
        universo = secoes[0]["universo_escolas"] if secoes else 0
        # Resumo plano das escolas nomeadas, para a exportação
        # CSV/Markdown sair em linhas limpas; o detalhe de cada item
        # (denominador, por rede/etapa) vai nas seções.
        escolas_listadas: list[dict[str, Any]] = []
        for secao in secoes:
            for lista, rotulo_lista in (
                ("escolas_sem_o_item", "sem_o_item_declarado"),
                ("escolas_sem_declaracao_lista", "sem_declaracao"),
            ):
                for escola in secao[lista]:
                    escolas_listadas.append(
                        {
                            "item": secao["item"],
                            "rotulo_item": secao["rotulo"],
                            "lista": rotulo_lista,
                            "codigo_inep": escola["codigo_inep"],
                            "nome": escola["nome"],
                            "rede": escola["rede"],
                            "localizacao": escola["localizacao"],
                            "etapas": ";".join(escola["etapas"]),
                            "matriculas_total": escola[
                                "matriculas_total"
                            ],
                            "ano_censo": ano_censo,
                            "universo_escolas": secao[
                                "universo_escolas"
                            ],
                            "escolas_que_declararam": secao[
                                "escolas_que_declararam"
                            ],
                            "cobertura_declaracao_percentual": secao[
                                "cobertura_declaracao_percentual"
                            ],
                        }
                    )
        alertas = [
            "Lista citável sem ranking de qualidade: ordem "
            "alfabética neutra, posição não é nota e nada aqui "
            "recomenda matrícula nem julga gestão sem documento.",
            "Quem declarou não ter o item vai separado de quem não "
            "declarou: ausência de declaração nunca vira 'não tem', "
            "e percentual sem o item é entre as escolas que "
            "declararam, com o denominador ao lado.",
            "Item é o declarado no Censo do ano citado: existência "
            "declarada não diz estado, uso, acervo, manutenção nem "
            "equipe; internet declarada não diz se é para alunos e "
            "sala de leitura não consta nesta base. Sem endereço, "
            "bairro ou distância na fonte, e ENEM por escola não é "
            "divulgado pelo INEP desde 2015.",
        ]
        parcial_motivos: list[str] = []
        if not lista_nominal:
            parcial_motivos.append(
                "base leve anterior à infraestrutura por escola: "
                "lista nominal indisponível nessa base, declarada; "
                "denominador, por rede e por etapa vêm do agregado "
                "por município e nenhuma escola é nomeada a partir "
                "dele"
            )
            alertas.append(
                "A base que respondeu é anterior à infraestrutura "
                "por escola no diretório leve: apague o cache da "
                "base leve para baixar o asset mais recente na "
                "próxima consulta ou gere a base completa com "
                "`escola-da-minha-cidade-atualizar`. Enquanto isso, "
                "denominador e limites respondem, sem lista nominal."
            )
        abaixo = [
            secao["item"]
            for secao in secoes
            if secao["abaixo_do_limiar_cobertura"]
        ]
        if abaixo:
            parcial_motivos.append(
                "cobertura de declaração abaixo do limiar declarado "
                f"de {_fmt_numero(_LIMIAR_COBERTURA_ESSENCIAIS, 0)}% "
                "em: "
                + ", ".join(abaixo)
                + "; a leitura é a das escolas que declararam, não a "
                "da cidade inteira"
            )
            alertas.append(
                "Cobertura de declaração baixa em "
                + ", ".join(abaixo)
                + ": menos da metade do universo declarou o item; "
                "cobrar a declaração completa faz parte do roteiro."
            )
        truncadas = [
            secao["item"]
            for secao in secoes
            if secao["retornadas"]["pode_haver_mais_sem_o_item"]
            or secao["retornadas"]["pode_haver_mais_sem_declaracao"]
        ]
        pode_haver_mais = bool(truncadas)
        if pode_haver_mais:
            parcial_motivos.append(
                "lista nominal truncada pelo limite por lista em: "
                + ", ".join(truncadas)
                + "; as contagens do denominador são do recorte "
                "inteiro, aumente o limite para nomear mais escolas"
            )
        if not universo:
            alertas.append(
                "Nenhuma escola em atividade neste município e "
                f"recorte no Censo de {ano_censo} da base local; "
                "percentuais indisponíveis, nunca zero."
            )
        resposta: dict[str, Any] = {
            "municipio": _bloco_municipio(municipio),
            "ano_censo": ano_censo,
            "filtro": {
                "situacao": "em_atividade",
                "rede": rede_ok,
                "etapa": etapa_ok,
                "item": item_ok,
                "limite_por_lista": limite_ok,
            },
            "itens_essenciais_declarados": [
                {
                    "item": definicao["item"],
                    "rotulo": definicao["rotulo"],
                    "definicao": definicao["definicao"],
                }
                for definicao in _ITENS_ESSENCIAIS
            ],
            "lista_nominal_disponivel": lista_nominal,
            "limiar_cobertura_percentual": _LIMIAR_COBERTURA_ESSENCIAIS,
            "universo_escolas": universo,
            "itens": secoes,
            "escolas_listadas": escolas_listadas,
            "pode_haver_mais": pode_haver_mais,
            "roteiro_cobranca_secretaria_conselho": (
                _roteiro_cobranca_essenciais(
                    municipio, secoes, ano_censo, lista_nominal
                )
            ),
            "cartao_compartilhavel": _cartao_compartilhavel_essenciais(
                municipio, secoes, ano_censo, base.tipo,
                rede_ok, etapa_ok, lista_nominal,
            ),
            "alertas": alertas,
            "cruzamento_sugerido": cruzamento_sugerido(
                municipio.codigo_ibge
            ),
            "fonte": montar_fonte(
                ano_censo=ano_censo,
                amostra=universo,
                metodo=(
                    "Escolas em atividade no Censo mais recente da "
                    "base, no município (e na rede/etapa pedidas; "
                    "etapa derivada de matrículas declaradas maiores "
                    "que zero), para cada item da lista declarada de "
                    "itens essenciais. Quem declarou não ter vai "
                    "separado de quem não declarou; ausência de "
                    "declaração nunca vira 'não tem'. Denominador "
                    "explícito em cada item (universo, declararam, "
                    "com/sem o item e sem declaração), cobertura de "
                    "declaração com limiar declarado, percentual sem "
                    "o item entre as que declararam, por rede e por "
                    "etapa, ordem alfabética neutra, sem ranking de "
                    "qualidade nem recomendação de matrícula. Na "
                    "base leve sem infraestrutura por escola, o "
                    "denominador vem do agregado por município e a "
                    "lista nominal sai indisponível declarada."
                ),
            ),
        }
        if parcial_motivos:
            resposta["parcial"] = True
            resposta["parcial_motivos"] = parcial_motivos
        return resposta

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- tamanho das turmas

# Faixas declaradas da média de alunos por turma da escola (issue #15).
# A unidade é a escola: matrículas totais divididas pelas turmas
# declaradas da educação básica inteira. A fonte não traz o tamanho de
# cada turma nem turmas por etapa/turno, então a distribuição é entre
# escolas dessa média — nunca a turma de um aluno específico.
_LIMIAR_COBERTURA_TURMAS = 50.0
_FAIXAS_TURMAS: tuple[tuple[str, str, float | None, float | None], ...] = (
    ("ate_15", "Até 15", None, 15.0),
    ("mais_de_15_a_20", "Mais de 15 a 20", 15.0, 20.0),
    ("mais_de_20_a_25", "Mais de 20 a 25", 20.0, 25.0),
    ("mais_de_25_a_30", "Mais de 25 a 30", 25.0, 30.0),
    ("mais_de_30_a_35", "Mais de 30 a 35", 30.0, 35.0),
    ("acima_de_35", "Acima de 35", 35.0, None),
)


def _percentil_turmas(valores: list[float], fracao: float) -> float | None:
    """Percentil entre escolas, interpolação linear sobre os ordenados."""
    if not valores:
        return None
    ordenados = sorted(valores)
    if len(ordenados) == 1:
        return float(ordenados[0])
    posicao = fracao * (len(ordenados) - 1)
    inferior = int(posicao)
    superior = min(inferior + 1, len(ordenados) - 1)
    peso = posicao - inferior
    return ordenados[inferior] * (1 - peso) + ordenados[superior] * peso


def _resumo_tamanho_turmas(
    grupo: str, escolas: list[dict[str, Any]], ano_censo: int
) -> dict[str, Any]:
    """Distribuição da média de alunos por turma entre as escolas.

    Só entra no cálculo escola em atividade que declarou matrículas
    totais e turmas, os dois maiores que zero; quem ficou fora é
    contado por motivo exclusivo (na ordem: sem matrículas
    declaradas, matrículas zero declaradas, sem turmas declaradas,
    turmas zero declaradas) e nunca vira zero na distribuição.
    """
    no_calculo: list[tuple[dict[str, Any], float]] = []
    fora = {
        "sem_matriculas_declaradas": 0,
        "matriculas_zero_declaradas": 0,
        "sem_turmas_declaradas": 0,
        "turmas_zero_declaradas": 0,
    }
    for escola in escolas:
        matriculas = escola.get("matriculas_total")
        turmas = escola.get("turmas")
        if matriculas is None:
            fora["sem_matriculas_declaradas"] += 1
        elif matriculas == 0:
            fora["matriculas_zero_declaradas"] += 1
        elif turmas is None:
            fora["sem_turmas_declaradas"] += 1
        elif turmas == 0:
            fora["turmas_zero_declaradas"] += 1
        else:
            no_calculo.append((escola, matriculas / turmas))
    universo = len(escolas)
    quantidade = len(no_calculo)
    cobertura = (
        round(100 * quantidade / universo, 1) if universo else None
    )
    matriculas_no_calculo = (
        sum(e["matriculas_total"] for e, _razao in no_calculo)
        if no_calculo
        else None
    )
    turmas_no_calculo = (
        sum(e["turmas"] for e, _razao in no_calculo) if no_calculo else None
    )
    razoes = [razao for _escola, razao in no_calculo]
    mediana = _mediana(razoes)
    faixas: list[dict[str, Any]] = []
    for chave, rotulo, minimo, maximo in _FAIXAS_TURMAS:
        da_faixa = [
            escola
            for escola, razao in no_calculo
            if (minimo is None or razao > minimo)
            and (maximo is None or razao <= maximo)
        ]
        matriculas_faixa = sum(
            e["matriculas_total"] for e in da_faixa
        )
        faixas.append(
            {
                "faixa": chave,
                "rotulo": rotulo,
                "escolas": len(da_faixa),
                "percentual_escolas": _percentual(
                    len(da_faixa), quantidade
                ),
                "denominador_escolas": quantidade,
                "matriculas_nas_escolas_da_faixa": matriculas_faixa,
                "percentual_matriculas": _percentual(
                    matriculas_faixa, matriculas_no_calculo or 0
                ),
                "denominador_matriculas": matriculas_no_calculo,
                "turmas_nas_escolas_da_faixa": sum(
                    e["turmas"] for e in da_faixa
                ),
            }
        )
    resumo: dict[str, Any] = {
        "grupo": grupo,
        "ano_censo": ano_censo,
        "universo_escolas": universo,
        "escolas_no_calculo": quantidade,
        "escolas_fora_do_calculo": universo - quantidade,
        "fora_do_calculo_por_motivo": fora,
        "cobertura_calculo_percentual": cobertura,
        "abaixo_do_limiar_cobertura": bool(
            cobertura is not None
            and cobertura < _LIMIAR_COBERTURA_TURMAS
        ),
        "matriculas_no_calculo": matriculas_no_calculo,
        "turmas_no_calculo": turmas_no_calculo,
        "alunos_por_turma_razao_pareada": (
            round(matriculas_no_calculo / turmas_no_calculo, 2)
            if matriculas_no_calculo is not None and turmas_no_calculo
            else None
        ),
        "mediana_alunos_por_turma_entre_escolas": (
            round(mediana, 2) if mediana is not None else None
        ),
        "percentil_25_alunos_por_turma_entre_escolas": (
            round(_percentil_turmas(razoes, 0.25), 2)
            if razoes
            else None
        ),
        "percentil_75_alunos_por_turma_entre_escolas": (
            round(_percentil_turmas(razoes, 0.75), 2)
            if razoes
            else None
        ),
        "faixas": faixas,
    }
    if not universo:
        resumo["motivo_sem_distribuicao"] = (
            "nenhuma escola em atividade neste recorte no Censo "
            "declarado; distribuição indisponível, nunca zero"
        )
    elif not quantidade:
        resumo["motivo_sem_distribuicao"] = (
            "nenhuma escola do recorte declarou matrículas totais e "
            "turmas maiores que zero no Censo; mediana, percentis, "
            "razão pareada e percentuais das faixas indisponíveis, "
            "nunca zero"
        )
    return resumo


def _resumo_tamanho_turmas_agregado(
    grupo: str,
    linhas_agregado: list[dict[str, Any]],
    ano_censo: int,
) -> dict[str, Any]:
    """Denominador do agregado da base leve, sem distribuição inventada.

    Asset leve anterior ao diretório com turmas por escola: o agregado
    por município guarda somas e contagens de sem-declaração, mas não
    a média de cada escola — mediana, percentis e faixas saem
    indisponíveis declarados e nenhuma razão mistura somas de
    conjuntos diferentes de escolas.
    """
    universo = sum(linha["escolas"] for linha in linhas_agregado)
    return {
        "grupo": grupo,
        "ano_censo": ano_censo,
        "universo_escolas": universo,
        "escolas_no_calculo": None,
        "escolas_fora_do_calculo": None,
        "matriculas_declaradas_soma": _soma_agregada(
            linhas_agregado, "matriculas_total_soma"
        ),
        "turmas_declaradas_soma": _soma_agregada(
            linhas_agregado, "turmas_soma"
        ),
        "escolas_sem_matriculas_declaradas": sum(
            linha["matriculas_total_escolas_sem"] or 0
            for linha in linhas_agregado
        ),
        "escolas_sem_turmas_declaradas": sum(
            linha["turmas_escolas_sem"] or 0
            for linha in linhas_agregado
        ),
        "cobertura_calculo_percentual": None,
        "abaixo_do_limiar_cobertura": False,
        "matriculas_no_calculo": None,
        "turmas_no_calculo": None,
        "alunos_por_turma_razao_pareada": None,
        "mediana_alunos_por_turma_entre_escolas": None,
        "percentil_25_alunos_por_turma_entre_escolas": None,
        "percentil_75_alunos_por_turma_entre_escolas": None,
        "faixas": [],
        "motivo_sem_distribuicao": (
            "a base leve que respondeu é anterior às turmas por "
            "escola no diretório: o agregado por município não "
            "guarda a média de cada escola, então mediana, "
            "percentis, faixas e razão pareada estão indisponíveis "
            "nesta resposta, declarados e nunca estimados do "
            "agregado"
        ),
    }


def _cartao_compartilhavel_turmas(
    municipio: Municipio,
    resumo: dict[str, Any],
    ano_censo: int,
    rede_ok: str | None,
    etapa_ok: str | None,
    distribuicao_disponivel: bool,
) -> str:
    """Cartão textual compartilhável de até 700 caracteres, com limites."""
    recorte = []
    if rede_ok:
        recorte.append(f"rede {rede_ok}")
    if etapa_ok:
        recorte.append(ETAPAS[etapa_ok][0].lower())
    linhas = [
        f"Tamanho das turmas em {municipio.nome}/{municipio.uf} — "
        f"Censo Escolar de {ano_censo} (INEP)"
        + (f" · {', '.join(recorte)}" if recorte else "")
    ]
    if distribuicao_disponivel and resumo["escolas_no_calculo"]:
        linhas.append(
            "Mediana entre escolas: "
            f"{_fmt_numero(resumo['mediana_alunos_por_turma_entre_escolas'], 2)} "
            "alunos por turma (média da escola inteira); razão pareada "
            f"{_fmt_numero(resumo['alunos_por_turma_razao_pareada'], 2)} "
            f"({resumo['matriculas_no_calculo']} matrículas / "
            f"{resumo['turmas_no_calculo']} turmas, "
            f"{resumo['escolas_no_calculo']} de "
            f"{resumo['universo_escolas']} escolas no cálculo)."
        )
        linhas.append(
            "Faixas de escolas: "
            + " · ".join(
                f"{faixa['rotulo'].lower()}: "
                f"{_fmt_numero(faixa['percentual_escolas'])}%"
                for faixa in resumo["faixas"]
            )
            + "."
        )
    elif distribuicao_disponivel:
        linhas.append(
            "Nenhuma escola do recorte declarou matrículas e turmas "
            "maiores que zero neste Censo: distribuição indisponível, "
            "nunca zero "
            f"({resumo['universo_escolas']} escolas em atividade no "
            "universo)."
        )
    else:
        linhas.append(
            "A base que respondeu ainda não traz turmas por escola: "
            "distribuição indisponível nesta resposta, com "
            "parcialidade declarada "
            f"({resumo['universo_escolas']} escolas em atividade no "
            "universo do agregado)."
        )
    linhas += [
        "Não é o tamanho da turma de cada aluno nem vaga livre: "
        "turmas são totais da escola, sem etapa nem turno; ausência "
        "nunca vira zero. Sem endereço/bairro na fonte; ENEM por "
        "escola não divulgado desde 2015. Sem ranking nem "
        "recomendação de matrícula.",
        f"Fonte: INEP — Censo Escolar. Projeto: {_URL_PROJETO}",
    ]
    cartao = "\n".join(linhas)
    # Teto declarado da issue: se um nome de município muito longo
    # estourar, sai a linha das faixas antes de qualquer limite.
    if len(cartao) > 700 and len(linhas) > 3:
        linhas = [linhas[0], linhas[1], *linhas[3:]]
        cartao = "\n".join(linhas)
    return cartao[:700].rstrip()


def _roteiro_perguntas_turmas(
    municipio: Municipio,
    resumo: dict[str, Any],
    ano_censo: int,
    distribuicao_disponivel: bool,
) -> list[dict[str, str]]:
    """Roteiro para famílias e conselho: fato, lacuna e documento."""
    if distribuicao_disponivel and resumo["escolas_no_calculo"]:
        fato_mediana = (
            f"No Censo de {ano_censo}, em {municipio.nome}/"
            f"{municipio.uf}, a mediana entre escolas foi de "
            f"{_fmt_numero(resumo['mediana_alunos_por_turma_entre_escolas'], 2)} "
            "alunos por turma (média da escola inteira), com razão "
            "pareada de "
            f"{_fmt_numero(resumo['alunos_por_turma_razao_pareada'], 2)} "
            f"({resumo['matriculas_no_calculo']} matrículas / "
            f"{resumo['turmas_no_calculo']} turmas) e "
            f"{resumo['escolas_no_calculo']} de "
            f"{resumo['universo_escolas']} escolas no cálculo."
        )
    elif distribuicao_disponivel:
        fato_mediana = (
            f"No Censo de {ano_censo}, em {municipio.nome}/"
            f"{municipio.uf}, nenhuma escola do recorte declarou "
            "matrículas e turmas maiores que zero; a distribuição "
            "está indisponível, nunca zero."
        )
    else:
        fato_mediana = (
            "A base que respondeu ainda não traz turmas por escola; "
            "só o denominador do agregado por município responde, "
            "com parcialidade declarada."
        )
    return [
        {
            "tema": "mediana_faixas_e_denominador",
            "fato_da_fonte": fato_mediana,
            "lacuna_da_fonte": (
                "A média da escola inteira não diz o tamanho de cada "
                "turma: turmas de etapas e turnos diferentes entram "
                "no mesmo total, e a distribuição entre escolas não "
                "é a distribuição das turmas dos alunos."
            ),
            "documento_a_pedir": (
                "relação oficial de turmas por escola, etapa e turno "
                "com o número de alunos de cada turma, com data e "
                "responsável pela conferência"
            ),
            "pergunta_sugerida": (
                "Quantas turmas da rede têm mais alunos do que a "
                "mediana da cidade, em quais etapas e turnos, e o "
                "que está planejado para elas?"
            ),
        },
        {
            "tema": "etapa_turno_e_turma_do_aluno",
            "fato_da_fonte": (
                "Por etapa, esta resposta mostra matrículas da etapa "
                "e a média total das escolas que a oferecem; turmas "
                "por etapa não constam na fonte e nenhum tamanho de "
                "turma da etapa é calculado."
            ),
            "lacuna_da_fonte": (
                "A fonte não diz em qual turma o aluno está, o "
                "turno, a sala nem o critério de formação das "
                "turmas."
            ),
            "documento_a_pedir": (
                "quadro de turmas da escola por etapa e turno, com "
                "alunos por turma e critério de matrícula e de "
                "formação das turmas"
            ),
            "pergunta_sugerida": (
                "Na etapa do meu filho, quantos alunos tem cada "
                "turma em cada turno, e como as turmas são formadas?"
            ),
        },
        {
            "tema": "cobertura_e_declaracao",
            "fato_da_fonte": (
                "Cada recorte traz universo, escolas no cálculo, "
                "fora do cálculo por motivo e cobertura do cálculo "
                f"do Censo de {ano_censo}; ausência nunca vira zero."
            ),
            "lacuna_da_fonte": (
                "A fonte não diz por que uma escola ficou sem "
                "matrículas ou turmas declaradas nem confirma a "
                "declaração com vistoria."
            ),
            "documento_a_pedir": (
                "relação oficial da rede com a situação atual das "
                "escolas fora do cálculo, com data e responsável "
                "pela conferência"
            ),
            "pergunta_sugerida": (
                "Quais escolas ficaram fora do cálculo por falta de "
                "declaração, e a declaração do próximo Censo vai "
                "sair completa?"
            ),
        },
        {
            "tema": "rede_planejamento_e_vagas",
            "fato_da_fonte": (
                "A distribuição sai por rede, sem ranking de "
                "qualidade e sem recomendação de matrícula; "
                "matrícula por turma não é vaga livre."
            ),
            "lacuna_da_fonte": (
                "Fila de espera, vaga aberta, endereço/bairro, obra "
                "em andamento e plano de expansão não constam nesta "
                "base."
            ),
            "documento_a_pedir": (
                "plano de atendimento da rede por etapa e região, "
                "com vagas, fila, obras e prazos públicos"
            ),
            "pergunta_sugerida": (
                "Onde a média de alunos por turma é maior, o plano "
                "é abrir turma, contratar, construir ou remanejar — "
                "com que prazo e fonte de recurso?"
            ),
        },
        {
            "tema": "evolucao_e_acompanhamento",
            "fato_da_fonte": (
                "A evolução entre anos do Censo só sai quando a "
                "base local acumula mais de um ano no mesmo recorte; "
                "com um ano só, a ausência é declarada e nada é "
                "estimado."
            ),
            "lacuna_da_fonte": (
                "Dado anual não descreve o ano corrente: turma "
                "aberta, fechada ou remanejada depois do Censo não "
                "aparece aqui."
            ),
            "documento_a_pedir": (
                "ata do conselho/secretaria com a série anual de "
                "turmas e matrículas por rede e etapa, responsáveis, "
                "prazos e data de revisão pública"
            ),
            "pergunta_sugerida": (
                "A secretaria assume acompanhar a mediana e as "
                "faixas ano a ano, com revisão pública no conselho "
                "— e como a sociedade civil acompanha?"
            ),
        },
    ]


def tamanho_das_turmas_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Tamanho das turmas na cidade: distribuição entre escolas.

    Mediana, percentis 25/75 e faixas declaradas (até 15, mais de
    15 a 20, 20 a 25, 25 a 30, 30 a 35 e acima de 35) da média de
    alunos por turma de cada escola em atividade — matrículas
    totais divididas pelas turmas declaradas da educação básica
    inteira —, por rede e por etapa, sempre com denominador
    (universo, escolas no cálculo, fora do cálculo por motivo e
    cobertura com limiar declarado). A fonte não traz turmas por
    etapa nem o tamanho de cada turma: por etapa sai a média total
    das escolas que a oferecem, rotulada como tal, e nenhum tamanho
    de turma da etapa é inventado. Filtro de rede/etapa opcional
    (etapa estreita o universo às escolas que a oferecem).
    Evolução entre anos do Censo acumulados na base completa, no
    mesmo recorte; com um ano só ou na base leve (diretório do ano
    mais recente), a ausência é declarada. Cartão compartilhável de
    até 700 caracteres e roteiro de perguntas para famílias e
    conselho escolar, sem ranking nem recomendação de matrícula.
    Responde na base leve com o diretório com turmas por escola e
    na completa com os mesmos números; asset leve anterior declara
    a parcialidade, mantém o denominador do agregado e não estima
    distribuição nenhuma a partir dele.
    """
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
        etapa_ok = _resolver_etapa(etapa)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}

    def linhas_do_recorte(
        base: _Base, ano: int, *, com_etapa: bool
    ) -> list[dict[str, Any]] | None:
        """Escolas do município/rede (e etapa), ou None sem diretório.

        Base completa: linha por escola do ano pedido. Base leve:
        diretório do Censo mais recente, só quando traz turmas por
        escola e o ano confere; asset anterior devolve None e a
        resposta cai no denominador do agregado, com parcialidade.
        """
        condicoes_rede: list[str] = []
        parametros_rede: list[Any] = []
        if rede_ok == "publica":
            condicoes_rede.append(
                "rede IN ('federal', 'estadual', 'municipal')"
            )
        elif rede_ok:
            condicoes_rede.append("rede = ?")
            parametros_rede.append(rede_ok)
        condicao_etapa = (
            [f"{ETAPAS[etapa_ok][1]} > 0"]
            if com_etapa and etapa_ok
            else []
        )
        if base.leve:
            colunas_busca = (
                base.colunas(base_leve.TABELA_BUSCA)
                if base_leve.TABELA_BUSCA in base.tabelas
                else set()
            )
            ano_diretorio = None
            if base_leve.TABELA_BUSCA in base.tabelas:
                linha_ano = base.conexao.execute(
                    f"SELECT MAX(ano_censo) FROM {base_leve.TABELA_BUSCA}"
                ).fetchone()
                ano_diretorio = linha_ano[0] if linha_ano else None
            if (
                "turmas" not in colunas_busca
                or "matriculas_total" not in colunas_busca
                or ano_diretorio != ano
            ):
                return None
            condicoes = ["ano_censo = ?", "codigo_ibge = ?"]
            parametros: list[Any] = [ano, municipio.codigo_ibge]
            condicoes += condicoes_rede + condicao_etapa
            parametros += parametros_rede
            return [
                dict(linha)
                for linha in base.conexao.execute(
                    f"SELECT * FROM {base_leve.TABELA_BUSCA} WHERE "
                    + " AND ".join(condicoes)
                    + " ORDER BY nome, codigo_inep",
                    parametros,
                )
            ]
        colunas_escola = base.colunas("escolas")
        faltando = [
            coluna
            for coluna in ("matriculas_total", "turmas")
            if coluna not in colunas_escola
        ]
        if faltando:
            raise _ErroConsulta(
                "A base completa local é anterior às matrículas e "
                "turmas por escola e não traz "
                + ", ".join(faltando)
                + "; nenhuma distribuição é estimada.",
                instrucao=_instrucao_atualizar(),
            )
        condicoes = [
            "ano_censo = ?",
            "codigo_ibge = ?",
            "situacao = 'em_atividade'",
        ]
        parametros = [ano, municipio.codigo_ibge]
        condicoes += condicoes_rede + condicao_etapa
        parametros += parametros_rede
        return [
            dict(linha)
            for linha in base.conexao.execute(
                "SELECT * FROM escolas WHERE "
                + " AND ".join(condicoes)
                + " ORDER BY nome, codigo_inep",
                parametros,
            )
        ]

    def consultar(base: _Base) -> dict[str, Any]:
        ano_censo = base.ano_censo(0)
        anos = base.anos_censo()
        linhas = linhas_do_recorte(base, ano_censo, com_etapa=True)
        distribuicao_disponivel = linhas is not None
        if distribuicao_disponivel:
            assert linhas is not None
            linhas_rede = linhas_do_recorte(
                base, ano_censo, com_etapa=False
            )
            assert linhas_rede is not None
            resumo = _resumo_tamanho_turmas(
                rede_ok or "total", linhas, ano_censo
            )
            grupos = _grupos_de_rede(linhas, rede_ok, com_total=False)
            por_rede = [
                {
                    **_resumo_tamanho_turmas(chave, do_grupo, ano_censo),
                    "rede": chave,
                }
                for chave, do_grupo in grupos
            ]
            por_etapa = []
            etapas = [etapa_ok] if etapa_ok else list(ETAPAS)
            for chave_etapa in etapas:
                rotulo, campo = ETAPAS[chave_etapa]
                oferecem = [
                    e for e in linhas_rede if (e.get(campo) or 0) > 0
                ]
                sem_informacao = sum(
                    1 for e in linhas_rede if e.get(campo) is None
                )
                if oferecem:
                    matriculas_etapa: int | None = sum(
                        e[campo] for e in oferecem
                    )
                elif any(e.get(campo) is not None for e in linhas_rede):
                    matriculas_etapa = 0
                else:
                    matriculas_etapa = None
                por_etapa.append(
                    {
                        **_resumo_tamanho_turmas(
                            chave_etapa, oferecem, ano_censo
                        ),
                        "etapa": chave_etapa,
                        "rotulo": rotulo,
                        "escolas_que_oferecem": len(oferecem),
                        "escolas_em_atividade_no_recorte": len(
                            linhas_rede
                        ),
                        "percentual_escolas_que_oferecem": _percentual(
                            len(oferecem), len(linhas_rede)
                        ),
                        "denominador_escolas": len(linhas_rede),
                        "sem_informacao_etapa": sem_informacao,
                        "matriculas_etapa": matriculas_etapa,
                        "tamanho_turma_da_etapa_disponivel": False,
                        "motivo_tamanho_turma_da_etapa": (
                            "turmas na fonte são totais da educação "
                            "básica da escola, não por etapa: a "
                            "distribuição desta linha é a média "
                            "total das escolas que oferecem a "
                            "etapa, não o tamanho da turma da etapa"
                        ),
                    }
                )
        else:
            recorte = etapa_ok or "todas"
            linhas_agregado = _linhas_agregado(
                base, municipio, rede_ok, recorte, ano_censo
            )
            resumo = _resumo_tamanho_turmas_agregado(
                rede_ok or "total", linhas_agregado, ano_censo
            )
            por_rede = [
                {
                    **_resumo_tamanho_turmas_agregado(
                        linha["rede"] or "sem_rede_declarada",
                        [linha],
                        ano_censo,
                    ),
                    "rede": linha["rede"] or "sem_rede_declarada",
                }
                for linha in linhas_agregado
                if linha["escolas"]
            ]
            por_etapa = []
            etapas = [etapa_ok] if etapa_ok else list(ETAPAS)
            for chave_etapa in etapas:
                rotulo, _campo = ETAPAS[chave_etapa]
                agregado_etapa = _linhas_agregado(
                    base, municipio, rede_ok, chave_etapa, ano_censo
                )
                oferecem = sum(
                    linha["escolas"] for linha in agregado_etapa
                )
                universo_rede = sum(
                    linha["escolas"]
                    for linha in _linhas_agregado(
                        base, municipio, rede_ok, "todas", ano_censo
                    )
                )
                por_etapa.append(
                    {
                        **_resumo_tamanho_turmas_agregado(
                            chave_etapa, agregado_etapa, ano_censo
                        ),
                        "etapa": chave_etapa,
                        "rotulo": rotulo,
                        "escolas_que_oferecem": oferecem,
                        "escolas_em_atividade_no_recorte": universo_rede,
                        "percentual_escolas_que_oferecem": _percentual(
                            oferecem, universo_rede
                        ),
                        "denominador_escolas": universo_rede,
                        "sem_informacao_etapa": None,
                        "matriculas_etapa": (
                            _soma_agregada(
                                agregado_etapa,
                                f"matriculas_{chave_etapa}_soma",
                            )
                            if oferecem
                            else 0
                        ),
                        "tamanho_turma_da_etapa_disponivel": False,
                        "motivo_tamanho_turma_da_etapa": (
                            "turmas na fonte são totais da educação "
                            "básica da escola, não por etapa, e a "
                            "base que respondeu ainda não traz "
                            "turmas por escola: nenhum tamanho de "
                            "turma da etapa é calculado"
                        ),
                    }
                )

        # Evolução entre anos do Censo acumulados na base completa,
        # mesmo recorte de rede/etapa; na base leve o diretório é só
        # do ano mais recente e a ausência é declarada.
        if not base.leve and len(anos) > 1:
            serie = []
            for ano_serie in anos:
                linhas_ano = linhas_do_recorte(
                    base, ano_serie, com_etapa=True
                )
                assert linhas_ano is not None
                resumo_ano = _resumo_tamanho_turmas(
                    rede_ok or "total", linhas_ano, ano_serie
                )
                serie.append(
                    {
                        "ano_censo": ano_serie,
                        "universo_escolas": resumo_ano[
                            "universo_escolas"
                        ],
                        "escolas_no_calculo": resumo_ano[
                            "escolas_no_calculo"
                        ],
                        "cobertura_calculo_percentual": resumo_ano[
                            "cobertura_calculo_percentual"
                        ],
                        "matriculas_no_calculo": resumo_ano[
                            "matriculas_no_calculo"
                        ],
                        "turmas_no_calculo": resumo_ano[
                            "turmas_no_calculo"
                        ],
                        "alunos_por_turma_razao_pareada": resumo_ano[
                            "alunos_por_turma_razao_pareada"
                        ],
                        "mediana_alunos_por_turma_entre_escolas": (
                            resumo_ano[
                                "mediana_alunos_por_turma_entre_escolas"
                            ]
                        ),
                    }
                )
            primeira, ultima = serie[0], serie[-1]
            if (
                primeira["mediana_alunos_por_turma_entre_escolas"]
                is None
                or ultima["mediana_alunos_por_turma_entre_escolas"]
                is None
            ):
                variacao: dict[str, Any] = {
                    "comparavel": False,
                    "ano_inicial": primeira["ano_censo"],
                    "ano_final": ultima["ano_censo"],
                    "motivo_recusa": (
                        "mediana sem denominador declarado em pelo "
                        "menos um dos anos no mesmo recorte; variação "
                        "não calculada e campo de variação omitido, "
                        "nunca zero"
                    ),
                }
            else:
                variacao = {
                    "comparavel": True,
                    "ano_inicial": primeira["ano_censo"],
                    "ano_final": ultima["ano_censo"],
                    "variacao_mediana_alunos_por_turma": round(
                        ultima[
                            "mediana_alunos_por_turma_entre_escolas"
                        ]
                        - primeira[
                            "mediana_alunos_por_turma_entre_escolas"
                        ],
                        2,
                    ),
                    "variacao_razao_pareada_alunos_por_turma": (
                        round(
                            ultima["alunos_por_turma_razao_pareada"]
                            - primeira[
                                "alunos_por_turma_razao_pareada"
                            ],
                            2,
                        )
                        if primeira["alunos_por_turma_razao_pareada"]
                        is not None
                        and ultima["alunos_por_turma_razao_pareada"]
                        is not None
                        else None
                    ),
                }
            evolucao: dict[str, Any] = {
                "disponivel": True,
                "recorte": (
                    f"rede {rede_ok}" if rede_ok else "cidade (todas as redes)"
                )
                + (f", etapa {etapa_ok}" if etapa_ok else ""),
                "serie": serie,
                "variacao_primeiro_ultimo_ano": variacao,
            }
        else:
            evolucao = {
                "disponivel": False,
                "motivo": (
                    "a base leve guarda o diretório de escolas só do "
                    f"Censo mais recente ({ano_censo}); evolução da "
                    "distribuição entre anos exige a base completa "
                    "com mais de um ano acumulado e não é estimada "
                    "do agregado"
                    if base.leve
                    else f"a base local só tem o Censo de {ano_censo} "
                    "acumulado; evolução entre anos exige mais de um "
                    "ano na base e não é estimada a partir de um "
                    "ano só"
                ),
                "serie": [],
            }

        alertas = [
            "A unidade é a escola: alunos por turma aqui é a média "
            "da escola inteira (matrículas totais / turmas "
            "declaradas da educação básica), e a distribuição é "
            "entre escolas dessa média — não é o tamanho de cada "
            "turma nem a turma de um aluno específico.",
            "Turmas na fonte são totais da escola, não por etapa "
            "nem por turno: por etapa sai a média total das escolas "
            "que a oferecem, rotulada como tal, sem tamanho de "
            "turma da etapa inventado. Matrícula por turma não é "
            "vaga livre: a fonte não informa fila de espera nem "
            "vaga aberta.",
            "Sem ranking de qualidade nem recomendação de "
            "matrícula: rede ou etapa com média maior não é pior "
            "sem contexto. Sem endereço, bairro ou CEP na fonte, e "
            "ENEM por escola não é divulgado pelo INEP desde 2015.",
        ]
        parcial_motivos: list[str] = []
        if not distribuicao_disponivel:
            parcial_motivos.append(
                "base leve anterior às turmas por escola: "
                "distribuição indisponível nessa base, declarada; "
                "denominador, por rede e por etapa vêm do agregado "
                "por município e nenhuma mediana ou faixa é "
                "estimada a partir dele"
            )
            alertas.append(
                "A base que respondeu é anterior às turmas por "
                "escola no diretório leve: apague o cache da base "
                "leve para baixar o asset mais recente na próxima "
                "consulta ou gere a base completa com "
                "`escola-da-minha-cidade-atualizar`. Enquanto isso, "
                "denominador e limites respondem, sem distribuição."
            )
        if resumo["abaixo_do_limiar_cobertura"]:
            parcial_motivos.append(
                "cobertura do cálculo abaixo do limiar declarado "
                f"de {_fmt_numero(_LIMIAR_COBERTURA_TURMAS, 0)}% "
                f"({resumo['escolas_no_calculo']} de "
                f"{resumo['universo_escolas']} escolas no cálculo); "
                "a leitura é a das escolas que declararam "
                "matrículas e turmas, não a da cidade inteira"
            )
            alertas.append(
                "Cobertura do cálculo baixa: menos da metade do "
                "universo declarou matrículas e turmas maiores que "
                "zero; cobrar a declaração completa faz parte do "
                "roteiro."
            )
        if not resumo["universo_escolas"]:
            alertas.append(
                "Nenhuma escola em atividade neste município e "
                f"recorte no Censo de {ano_censo} da base local; "
                "distribuição indisponível, nunca zero."
            )
        resposta: dict[str, Any] = {
            "municipio": _bloco_municipio(municipio),
            "ano_censo": ano_censo,
            "anos_disponiveis": anos,
            "filtro": {
                "situacao": "em_atividade",
                "rede": rede_ok,
                "etapa": etapa_ok,
            },
            "distribuicao_disponivel": distribuicao_disponivel,
            "limiar_cobertura_percentual": _LIMIAR_COBERTURA_TURMAS,
            "faixas_declaradas": [
                {"faixa": chave, "rotulo": rotulo}
                for chave, rotulo, _minimo, _maximo in _FAIXAS_TURMAS
            ],
            "universo_escolas": resumo["universo_escolas"],
            "resumo": resumo,
            "faixas": resumo["faixas"],
            "por_rede": por_rede,
            "por_etapa": por_etapa,
            "evolucao_entre_anos": evolucao,
            "roteiro_perguntas_familias_conselho": (
                _roteiro_perguntas_turmas(
                    municipio, resumo, ano_censo,
                    distribuicao_disponivel,
                )
            ),
            "cartao_compartilhavel": _cartao_compartilhavel_turmas(
                municipio, resumo, ano_censo, rede_ok, etapa_ok,
                distribuicao_disponivel,
            ),
            "alertas": alertas,
            "cruzamento_sugerido": cruzamento_sugerido(
                municipio.codigo_ibge
            ),
            "fonte": montar_fonte(
                ano_censo=ano_censo,
                amostra=resumo["universo_escolas"],
                metodo=(
                    "Escolas em atividade no Censo mais recente da "
                    "base, no município (e na rede/etapa pedidas; "
                    "etapa derivada de matrículas declaradas "
                    "maiores que zero e estreita o universo às "
                    "escolas que a oferecem). Alunos por turma de "
                    "cada escola é matrículas totais divididas "
                    "pelas turmas declaradas da educação básica "
                    "inteira; só entra no cálculo escola que "
                    "declarou os dois lados maiores que zero, com "
                    "fora do cálculo contado por motivo e "
                    "cobertura com limiar declarado. Mediana e "
                    "percentis 25/75 são entre escolas (percentil "
                    "por interpolação linear), razão pareada soma "
                    "matrículas e turmas das mesmas escolas, e as "
                    "faixas declaradas contam escolas e matrículas "
                    "com denominador explícito. Turmas não são por "
                    "etapa nem por turno: por etapa vai a média "
                    "total das escolas que a oferecem, sem tamanho "
                    "de turma da etapa inventado. Ausência nunca "
                    "vira zero, ordem neutra por rede e etapa, sem "
                    "ranking de qualidade nem recomendação de "
                    "matrícula. Na base leve sem turmas por escola, "
                    "o denominador vem do agregado por município e "
                    "a distribuição sai indisponível declarada."
                ),
            ),
        }
        if parcial_motivos:
            resposta["parcial"] = True
            resposta["parcial_motivos"] = parcial_motivos
        return resposta

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )



# ---------------------------------------------------------------- inclusão

# Inclusão e educação especial na cidade (issue #12). Só agregados:
# matrículas de educação especial (alunos com alguma deficiência,
# transtorno do espectro autista ou altas habilidades/superdotação,
# na definição da fonte) no total, em classes comuns do ensino
# regular/EJA e em classes exclusivas, por rede e por etapa, com o
# denominador comparável pareado (só escolas que declararam os dois
# lados), oferta de atendimento educacional especializado (AEE)
# declarada e contexto de acessibilidade quando a fonte declara.
# Nenhuma escola é nomeada nem classificada como "inclusiva" e
# nenhum aluno é identificado; ausência nunca vira zero.
_LIMIAR_COBERTURA_INCLUSAO = 50.0
_ITENS_CONTEXTO_INCLUSAO = (
    "sala_recursos_aee",
    "classe_especial_exclusiva",
    "material_pedagogico_educacao_especial",
    "banheiro_acessivel",
    "acessibilidade_inexistente",
    "acessibilidade_rampas",
    "acessibilidade_elevador",
    "acessibilidade_pisos_tateis",
    "acessibilidade_vao_livre",
    "acessibilidade_corrimao",
    "acessibilidade_sinal_sonoro",
    "acessibilidade_sinal_tatil",
    "acessibilidade_sinal_visual",
)


def _contagens_inclusao_linhas(
    escolas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Contagens agregadas de inclusão das escolas em atividade.

    Mesmo desenho das colunas agregadas da base leve
    (`base_leve.COLUNAS_AGREGADO_INCLUSAO`), para os números da base
    completa e da leve serem os mesmos: somas pareadas só das
    escolas que declararam os dois lados, soma sem nenhum valor
    declarado é None e escola sem declaração é contada à parte.
    """
    esp = "matriculas_educacao_especial"
    comum = "matriculas_educacao_especial_classe_comum"
    exclusiva = "matriculas_educacao_especial_classe_exclusiva"
    docentes_esp = "docentes_educacao_especial"

    def soma(campo: str, condicao: Callable[[dict[str, Any]], bool] | None = None) -> int | None:
        valores = [
            e[campo]
            for e in escolas
            if e.get(campo) is not None and (condicao is None or condicao(e))
        ]
        return sum(valores) if valores else None

    def conta(condicao: Callable[[dict[str, Any]], bool]) -> int:
        return sum(1 for e in escolas if condicao(e))

    def declarado(*campos: str) -> Callable[[dict[str, Any]], bool]:
        return lambda e: all(e.get(campo) is not None for campo in campos)

    pareado_cc_ce = declarado(esp, comum, exclusiva)
    contagens: dict[str, Any] = {
        "incl_esp_soma": soma(esp),
        "incl_esp_escolas_sem": conta(lambda e: e.get(esp) is None),
        "incl_esp_escolas_com_alguma": conta(lambda e: (e.get(esp) or 0) > 0),
        "incl_esp_pareado_soma": soma(esp, declarado(esp, "matriculas_total")),
        "incl_matriculas_total_pareado_soma": soma(
            "matriculas_total", declarado(esp, "matriculas_total")
        ),
        "incl_esp_pareado_escolas": conta(declarado(esp, "matriculas_total")),
        "incl_classe_comum_soma": soma(comum),
        "incl_classe_comum_escolas_sem": conta(lambda e: e.get(comum) is None),
        "incl_classe_exclusiva_soma": soma(exclusiva),
        "incl_classe_exclusiva_escolas_sem": conta(
            lambda e: e.get(exclusiva) is None
        ),
        "incl_classe_comum_pareado_soma": soma(comum, pareado_cc_ce),
        "incl_classe_exclusiva_pareado_soma": soma(exclusiva, pareado_cc_ce),
        "incl_esp_pareado_cc_ce_soma": soma(esp, pareado_cc_ce),
        "incl_cc_ce_pareado_escolas": conta(pareado_cc_ce),
        "incl_docentes_esp_soma": soma(docentes_esp),
        "incl_docentes_esp_escolas_sem": conta(
            lambda e: e.get(docentes_esp) is None
        ),
        "incl_docentes_esp_escolas_com_algum": conta(
            lambda e: (e.get(docentes_esp) or 0) > 0
        ),
        "incl_docentes_esp_classe_comum_soma": soma(
            "docentes_educacao_especial_classe_comum"
        ),
        "incl_docentes_esp_classe_exclusiva_soma": soma(
            "docentes_educacao_especial_classe_exclusiva"
        ),
        "incl_esp_pareado_docentes_soma": soma(
            esp, declarado(esp, docentes_esp)
        ),
        "incl_docentes_esp_pareado_soma": soma(
            docentes_esp, declarado(esp, docentes_esp)
        ),
        "incl_docentes_pareado_escolas": conta(declarado(esp, docentes_esp)),
        "incl_aee_nao_oferece": conta(lambda e: e.get("aee_oferta_codigo") == 0),
        "incl_aee_oferece_nao_exclusivamente": conta(
            lambda e: e.get("aee_oferta_codigo") == 1
        ),
        "incl_aee_oferece_exclusivamente": conta(
            lambda e: e.get("aee_oferta_codigo") == 2
        ),
        "incl_aee_sem_informacao": conta(
            lambda e: e.get("aee_oferta_codigo") is None
        ),
        "incl_com_esp_aee_oferece": conta(
            lambda e: (e.get(esp) or 0) > 0
            and e.get("aee_oferta_codigo") in (1, 2)
        ),
        "incl_com_esp_aee_nao_oferece": conta(
            lambda e: (e.get(esp) or 0) > 0
            and e.get("aee_oferta_codigo") == 0
        ),
        "incl_com_esp_aee_sem_informacao": conta(
            lambda e: (e.get(esp) or 0) > 0
            and e.get("aee_oferta_codigo") is None
        ),
    }
    for item in base_leve.ITENS_CONTEXTO_INCLUSAO:
        coluna = f"infra_{item}"
        contagens[f"incl_com_esp_infra_{item}_com"] = conta(
            lambda e, c=coluna: (e.get(esp) or 0) > 0 and e.get(c) == 1
        )
        contagens[f"incl_com_esp_infra_{item}_sem"] = conta(
            lambda e, c=coluna: (e.get(esp) or 0) > 0 and e.get(c) == 0
        )
        contagens[f"incl_com_esp_infra_{item}_sem_informacao"] = conta(
            lambda e, c=coluna: (e.get(esp) or 0) > 0 and e.get(c) is None
        )
    for etapa, (_rotulo, campo_matriculas) in ETAPAS.items():
        campo_esp = f"matriculas_educacao_especial_{etapa}"
        pareado = declarado(campo_esp, campo_matriculas)
        contagens[f"incl_esp_{etapa}_soma"] = soma(campo_esp)
        contagens[f"incl_esp_{etapa}_escolas_sem"] = conta(
            lambda e, c=campo_esp: e.get(c) is None
        )
        contagens[f"incl_esp_{etapa}_escolas_com_alguma"] = conta(
            lambda e, c=campo_esp: (e.get(c) or 0) > 0
        )
        contagens[f"incl_esp_{etapa}_pareado_soma"] = soma(campo_esp, pareado)
        contagens[f"incl_matriculas_{etapa}_pareado_soma"] = soma(
            campo_matriculas, pareado
        )
        contagens[f"incl_esp_{etapa}_pareado_escolas"] = conta(pareado)
    # Contexto de acessibilidade do recorte inteiro, no mesmo desenho
    # do agregado leve (com/sem/sem-informação por item).
    for item in _ITENS_CONTEXTO_INCLUSAO:
        coluna = f"infra_{item}"
        contagens[f"infra_{item}_com"] = conta(lambda e, c=coluna: e.get(c) == 1)
        contagens[f"infra_{item}_sem"] = conta(lambda e, c=coluna: e.get(c) == 0)
        contagens[f"infra_{item}_sem_informacao"] = conta(
            lambda e, c=coluna: e.get(c) is None
        )
    return contagens


def _contagens_inclusao_agregado(
    linhas: list[dict[str, Any]],
) -> dict[str, Any]:
    """Soma as colunas agregadas da base leve, faltante preservado.

    Coluna ausente no asset antigo ou soma sem nenhum valor declarado
    é None — indisponível declarado, nunca zero.
    """
    contagens: dict[str, Any] = {}
    for coluna in base_leve.COLUNAS_AGREGADO_INCLUSAO:
        contagens[coluna] = _soma_agregada(linhas, coluna) if linhas else None
    for item in _ITENS_CONTEXTO_INCLUSAO:
        for sufixo in ("com", "sem", "sem_informacao"):
            coluna = f"infra_{item}_{sufixo}"
            contagens[coluna] = (
                _soma_agregada(linhas, coluna)
                if linhas and all(coluna in linha for linha in linhas)
                else None
            )
    return contagens


def _contexto_inclusao(
    contagens: dict[str, Any], *, entre_com_esp: bool = False
) -> list[dict[str, Any]]:
    """Itens de acessibilidade/AEE com denominador, do agregado."""
    itens = []
    nomes = (
        base_leve.ITENS_CONTEXTO_INCLUSAO
        if entre_com_esp
        else _ITENS_CONTEXTO_INCLUSAO
    )
    for item in nomes:
        prefixo = (
            f"incl_com_esp_infra_{item}" if entre_com_esp else f"infra_{item}"
        )
        com = contagens.get(f"{prefixo}_com")
        sem = contagens.get(f"{prefixo}_sem")
        sem_informacao = contagens.get(f"{prefixo}_sem_informacao")
        disponivel = com is not None and sem is not None
        denominador = (com + sem) if disponivel else None
        itens.append(
            {
                "item": item,
                "rotulo": ROTULOS_INFRAESTRUTURA[item],
                "disponivel_na_base": disponivel,
                "escolas_com": com if disponivel else None,
                "escolas_sem": sem if disponivel else None,
                "sem_informacao": sem_informacao if disponivel else None,
                "denominador": denominador,
                "percentual": (
                    _percentual(com, denominador)
                    if disponivel and denominador
                    else None
                ),
            }
        )
    return itens


def _resumo_inclusao(
    grupo: str,
    universo: int,
    contagens: dict[str, Any],
    ano_censo: int,
) -> dict[str, Any]:
    """Resumo de inclusão de um recorte, só com agregados declarados."""
    sem_declaracao = contagens.get("incl_esp_escolas_sem")
    disponivel = sem_declaracao is not None or not universo
    declaradas = (
        universo - sem_declaracao if sem_declaracao is not None else None
    )
    cobertura = (
        _percentual(declaradas, universo) if declaradas is not None else None
    )
    com_alguma = contagens.get("incl_esp_escolas_com_alguma")
    esp_pareado = contagens.get("incl_esp_pareado_soma")
    total_pareado = contagens.get("incl_matriculas_total_pareado_soma")
    comum_pareado = contagens.get("incl_classe_comum_pareado_soma")
    exclusiva_pareado = contagens.get("incl_classe_exclusiva_pareado_soma")
    esp_cc_ce_pareado = contagens.get("incl_esp_pareado_cc_ce_soma")
    soma_cc_ce = (
        comum_pareado + exclusiva_pareado
        if comum_pareado is not None and exclusiva_pareado is not None
        else None
    )
    aee_nao = contagens.get("incl_aee_nao_oferece")
    aee_nao_exclusivo = contagens.get("incl_aee_oferece_nao_exclusivamente")
    aee_exclusivo = contagens.get("incl_aee_oferece_exclusivamente")
    aee_sem = contagens.get("incl_aee_sem_informacao")
    aee_oferece = (
        aee_nao_exclusivo + aee_exclusivo
        if aee_nao_exclusivo is not None and aee_exclusivo is not None
        else None
    )
    aee_denominador = (
        aee_oferece + aee_nao
        if aee_oferece is not None and aee_nao is not None
        else None
    )
    com_esp_aee_oferece = contagens.get("incl_com_esp_aee_oferece")
    com_esp_aee_nao = contagens.get("incl_com_esp_aee_nao_oferece")
    com_esp_aee_sem = contagens.get("incl_com_esp_aee_sem_informacao")
    com_esp_aee_denominador = (
        com_esp_aee_oferece + com_esp_aee_nao
        if com_esp_aee_oferece is not None and com_esp_aee_nao is not None
        else None
    )
    docentes_esp = contagens.get("incl_docentes_esp_soma")
    esp_pareado_docentes = contagens.get("incl_esp_pareado_docentes_soma")
    docentes_pareado = contagens.get("incl_docentes_esp_pareado_soma")
    resumo: dict[str, Any] = {
        "grupo": grupo,
        "ano_censo": ano_censo,
        "disponivel": disponivel,
        "universo_escolas": universo,
        "escolas_com_matriculas_educacao_especial_declaradas": declaradas,
        "escolas_sem_declaracao_matriculas_educacao_especial": sem_declaracao,
        "cobertura_declaracao_percentual": cobertura,
        "abaixo_do_limiar_cobertura": bool(
            cobertura is not None and cobertura < _LIMIAR_COBERTURA_INCLUSAO
        ),
        "escolas_com_alguma_matricula_educacao_especial": com_alguma,
        "percentual_escolas_com_alguma_matricula_educacao_especial": (
            _percentual(com_alguma, declaradas)
            if com_alguma is not None and declaradas
            else None
        ),
        "denominador_escolas_declaradas": declaradas,
        "matriculas_educacao_especial": contagens.get("incl_esp_soma"),
        "matriculas_educacao_especial_pareado": esp_pareado,
        "matriculas_total_pareado": total_pareado,
        "escolas_pareado_total": contagens.get("incl_esp_pareado_escolas"),
        "percentual_educacao_especial_sobre_total_pareado": (
            _percentual(esp_pareado, total_pareado)
            if esp_pareado is not None and total_pareado
            else None
        ),
        "classe_comum": {
            "matriculas": contagens.get("incl_classe_comum_soma"),
            "escolas_sem_declaracao": contagens.get(
                "incl_classe_comum_escolas_sem"
            ),
            "matriculas_pareado": comum_pareado,
            "percentual_sobre_classe_comum_mais_exclusiva_pareado": (
                _percentual(comum_pareado, soma_cc_ce)
                if comum_pareado is not None and soma_cc_ce
                else None
            ),
        },
        "classe_exclusiva": {
            "matriculas": contagens.get("incl_classe_exclusiva_soma"),
            "escolas_sem_declaracao": contagens.get(
                "incl_classe_exclusiva_escolas_sem"
            ),
            "matriculas_pareado": exclusiva_pareado,
            "percentual_sobre_classe_comum_mais_exclusiva_pareado": (
                _percentual(exclusiva_pareado, soma_cc_ce)
                if exclusiva_pareado is not None and soma_cc_ce
                else None
            ),
        },
        "classe_comum_mais_exclusiva_pareado": soma_cc_ce,
        "matriculas_educacao_especial_pareado_classe_comum_exclusiva": (
            esp_cc_ce_pareado
        ),
        "escolas_pareado_classe_comum_exclusiva": contagens.get(
            "incl_cc_ce_pareado_escolas"
        ),
        "diferenca_classe_comum_mais_exclusiva_menos_total_pareado": (
            soma_cc_ce - esp_cc_ce_pareado
            if soma_cc_ce is not None and esp_cc_ce_pareado is not None
            else None
        ),
        "atendimento_educacional_especializado": {
            "escolas_nao_oferecem_declarado": aee_nao,
            "escolas_oferecem_nao_exclusivamente": aee_nao_exclusivo,
            "escolas_oferecem_exclusivamente": aee_exclusivo,
            "escolas_oferecem": aee_oferece,
            "escolas_sem_informacao": aee_sem,
            "denominador_escolas_que_declararam": aee_denominador,
            "percentual_oferecem_sobre_declararam": (
                _percentual(aee_oferece, aee_denominador)
                if aee_oferece is not None and aee_denominador
                else None
            ),
            "entre_escolas_com_matricula_educacao_especial": {
                "escolas": com_alguma,
                "oferecem": com_esp_aee_oferece,
                "nao_oferecem_declarado": com_esp_aee_nao,
                "sem_informacao": com_esp_aee_sem,
                "denominador_escolas_que_declararam": (
                    com_esp_aee_denominador
                ),
                "percentual_oferecem_sobre_declararam": (
                    _percentual(com_esp_aee_oferece, com_esp_aee_denominador)
                    if com_esp_aee_oferece is not None
                    and com_esp_aee_denominador
                    else None
                ),
                "percentual_nao_oferecem_sobre_declararam": (
                    _percentual(com_esp_aee_nao, com_esp_aee_denominador)
                    if com_esp_aee_nao is not None
                    and com_esp_aee_denominador
                    else None
                ),
            },
        },
        "docentes_educacao_especial": {
            "docentes": docentes_esp,
            "escolas_sem_declaracao": contagens.get(
                "incl_docentes_esp_escolas_sem"
            ),
            "escolas_com_algum_docente": contagens.get(
                "incl_docentes_esp_escolas_com_algum"
            ),
            "docentes_classe_comum": contagens.get(
                "incl_docentes_esp_classe_comum_soma"
            ),
            "docentes_classe_exclusiva": contagens.get(
                "incl_docentes_esp_classe_exclusiva_soma"
            ),
            "matriculas_educacao_especial_pareado": esp_pareado_docentes,
            "docentes_pareado": docentes_pareado,
            "escolas_pareado": contagens.get("incl_docentes_pareado_escolas"),
            "alunos_educacao_especial_por_docente_pareado": (
                round(esp_pareado_docentes / docentes_pareado, 2)
                if esp_pareado_docentes is not None and docentes_pareado
                else None
            ),
        },
        "contexto_acessibilidade": _contexto_inclusao(contagens),
        "contexto_entre_escolas_com_matricula_educacao_especial": (
            _contexto_inclusao(contagens, entre_com_esp=True)
        ),
    }
    if not disponivel:
        resumo["motivo_indisponivel"] = (
            "a base que respondeu ainda não traz as matrículas de "
            "educação especial agregadas; nenhum número de inclusão "
            "é estimado a partir dela"
        )
    elif not universo:
        resumo["motivo_sem_matriculas"] = (
            "nenhuma escola em atividade neste recorte no Censo "
            "declarado; agregados indisponíveis, nunca zero"
        )
    return resumo


def _etapa_inclusao(
    etapa: str,
    rotulo: str,
    *,
    universo_rede: int,
    escolas_que_oferecem: int,
    matriculas_etapa: int | None,
    contagens: dict[str, Any],
    ano_censo: int,
) -> dict[str, Any]:
    """Linha por etapa: educação especial da etapa, denominador pareado."""
    sem_declaracao = contagens.get(f"incl_esp_{etapa}_escolas_sem")
    disponivel = sem_declaracao is not None or not universo_rede
    declaradas = (
        universo_rede - sem_declaracao if sem_declaracao is not None else None
    )
    com_alguma = contagens.get(f"incl_esp_{etapa}_escolas_com_alguma")
    esp_pareado = contagens.get(f"incl_esp_{etapa}_pareado_soma")
    matriculas_pareado = contagens.get(
        f"incl_matriculas_{etapa}_pareado_soma"
    )
    return {
        "etapa": etapa,
        "rotulo": rotulo,
        "ano_censo": ano_censo,
        "disponivel": disponivel,
        "escolas_que_oferecem": escolas_que_oferecem,
        "escolas_em_atividade_no_recorte": universo_rede,
        "percentual_escolas_que_oferecem": _percentual(
            escolas_que_oferecem, universo_rede
        ),
        "denominador_escolas": universo_rede,
        "matriculas_etapa_nas_escolas_que_oferecem": matriculas_etapa,
        "escolas_com_matriculas_educacao_especial_etapa_declaradas": (
            declaradas
        ),
        "escolas_sem_declaracao_matriculas_educacao_especial_etapa": (
            sem_declaracao
        ),
        "cobertura_declaracao_percentual": (
            _percentual(declaradas, universo_rede)
            if declaradas is not None
            else None
        ),
        "escolas_com_alguma_matricula_educacao_especial_etapa": com_alguma,
        "matriculas_educacao_especial_etapa": contagens.get(
            f"incl_esp_{etapa}_soma"
        ),
        "matriculas_educacao_especial_etapa_pareado": esp_pareado,
        "matriculas_etapa_pareado": matriculas_pareado,
        "escolas_pareado_etapa": contagens.get(
            f"incl_esp_{etapa}_pareado_escolas"
        ),
        "percentual_educacao_especial_etapa_sobre_matriculas_etapa_pareado": (
            _percentual(esp_pareado, matriculas_pareado)
            if esp_pareado is not None and matriculas_pareado
            else None
        ),
    }


def _cartao_compartilhavel_inclusao(
    municipio: Municipio,
    resumo: dict[str, Any],
    ano_censo: int,
    rede_ok: str | None,
    etapa_ok: str | None,
) -> str:
    """Cartão textual compartilhável de até 700 caracteres, com limites."""
    recorte = []
    if rede_ok:
        recorte.append(f"rede {rede_ok}")
    if etapa_ok:
        recorte.append(
            f"escolas que oferecem {ETAPAS[etapa_ok][0].lower()}"
        )
    linhas = [
        f"Inclusão e educação especial em {municipio.nome}/"
        f"{municipio.uf} — Censo Escolar de {ano_censo} (INEP)"
        + (f" · {', '.join(recorte)}" if recorte else "")
    ]
    if resumo["disponivel"] and resumo["universo_escolas"]:
        aee = resumo["atendimento_educacional_especializado"][
            "entre_escolas_com_matricula_educacao_especial"
        ]
        linhas.append(
            f"{resumo['matriculas_educacao_especial']} matrículas de "
            "educação especial declaradas "
            f"({_fmt_numero(resumo['percentual_educacao_especial_sobre_total_pareado'])}% "
            f"de {resumo['matriculas_total_pareado']} pareadas); "
            "classe comum "
            f"{_fmt_numero(resumo['classe_comum']['percentual_sobre_classe_comum_mais_exclusiva_pareado'])}%, "
            "exclusiva "
            f"{_fmt_numero(resumo['classe_exclusiva']['percentual_sobre_classe_comum_mais_exclusiva_pareado'])}% "
            "do pareado. Escolas com alguma: "
            f"{resumo['escolas_com_alguma_matricula_educacao_especial']} "
            f"de {resumo['denominador_escolas_declaradas']} que "
            "declararam; entre elas, AEE oferecido em "
            f"{aee['oferecem']}, não oferecido em "
            f"{aee['nao_oferecem_declarado']} "
            f"(denominador {aee['denominador_escolas_que_declararam']})."
        )
    elif resumo["disponivel"]:
        linhas.append(
            "Nenhuma escola em atividade neste recorte no Censo "
            "declarado: agregados indisponíveis, nunca zero."
        )
    else:
        linhas.append(
            "A base que respondeu ainda não traz as matrículas de "
            "educação especial agregadas: números indisponíveis "
            "nesta resposta, com parcialidade declarada "
            f"({resumo['universo_escolas']} escolas em atividade no "
            "universo do agregado)."
        )
    linhas += [
        "Só agregados: sem identificar aluno/escola, diagnóstico, "
        "lista de 'inclusivas' ou recomendação; AEE declarado não "
        "garante vaga/atendimento; ausência nunca vira zero. Sem "
        "endereço/bairro; ENEM por escola não divulgado desde 2015.",
        f"Fonte: INEP — Censo Escolar. Projeto: {_URL_PROJETO}",
    ]
    cartao = "\n".join(linhas)
    if len(cartao) > 700 and ". Escolas com alguma:" in linhas[1]:
        # Sai o detalhe de escolas/AEE antes de qualquer limite; o
        # cartão continua com fonte e limites.
        linhas[1] = linhas[1].split(". Escolas com alguma:")[0] + "."
        cartao = "\n".join(linhas)
    if len(cartao) > 700 and "; classe comum" in linhas[1]:
        linhas[1] = linhas[1].split("; classe comum")[0] + "."
        cartao = "\n".join(linhas)
    return cartao[:700].rstrip()


def _roteiro_perguntas_inclusao(
    municipio: Municipio,
    resumo: dict[str, Any],
    ano_censo: int,
) -> list[dict[str, str]]:
    """Roteiro para famílias e conselho: fato, lacuna e documento."""
    if resumo["disponivel"] and resumo["universo_escolas"]:
        aee = resumo["atendimento_educacional_especializado"][
            "entre_escolas_com_matricula_educacao_especial"
        ]
        fato_matriculas = (
            f"No Censo de {ano_censo}, em {municipio.nome}/"
            f"{municipio.uf}, foram declaradas "
            f"{resumo['matriculas_educacao_especial']} matrículas de "
            "educação especial "
            f"({_fmt_numero(resumo['percentual_educacao_especial_sobre_total_pareado'])}% "
            "das matrículas pareadas), com classe comum em "
            f"{_fmt_numero(resumo['classe_comum']['percentual_sobre_classe_comum_mais_exclusiva_pareado'])}% "
            "do pareado classe comum + exclusiva."
        )
        fato_aee = (
            "Entre as "
            f"{aee['escolas']} escolas com alguma matrícula de "
            "educação especial declarada, o AEE foi declarado como "
            f"oferecido em {aee['oferecem']} e como não oferecido em "
            f"{aee['nao_oferecem_declarado']} "
            f"(denominador {aee['denominador_escolas_que_declararam']} "
            "que declararam a oferta)."
        )
    elif resumo["disponivel"]:
        fato_matriculas = (
            f"No Censo de {ano_censo}, em {municipio.nome}/"
            f"{municipio.uf}, não há escola em atividade neste "
            "recorte; os agregados estão indisponíveis, nunca zero."
        )
        fato_aee = fato_matriculas
    else:
        fato_matriculas = (
            "A base que respondeu ainda não traz as matrículas de "
            "educação especial agregadas; só o denominador e o "
            "contexto de acessibilidade do agregado respondem, com "
            "parcialidade declarada."
        )
        fato_aee = fato_matriculas
    return [
        {
            "tema": "matriculas_e_denominador",
            "fato_da_fonte": fato_matriculas,
            "lacuna_da_fonte": (
                "O agregado não diz quem são os alunos, o tipo de "
                "deficiência, a demanda reprimida nem quem está fora "
                "da escola; percentual maior ou menor não é nota de "
                "inclusão da rede."
            ),
            "documento_a_pedir": (
                "relatório oficial da rede com matrículas de "
                "educação especial por etapa e rede, fila de espera "
                "por atendimento e data de atualização"
            ),
            "pergunta_sugerida": (
                "Quantas crianças e adolescentes aguardam avaliação "
                "ou atendimento hoje, por etapa, e qual é o prazo "
                "médio até o atendimento começar?"
            ),
        },
        {
            "tema": "classe_comum_e_classe_exclusiva",
            "fato_da_fonte": (
                "Classe comum e classe exclusiva saem somadas só "
                "das escolas que declararam os três campos, com a "
                "diferença para o total pareado declarada; a "
                "distribuição é fato da fonte, não juízo sobre onde "
                "cada aluno deveria estar."
            ),
            "lacuna_da_fonte": (
                "A fonte não diz o plano educacional individual, os "
                "apoios em sala, a formação da equipe nem a "
                "participação da família nas decisões."
            ),
            "documento_a_pedir": (
                "diretriz oficial da rede sobre matrícula em classe "
                "comum e classe exclusiva, apoios oferecidos e "
                "critérios de encaminhamento, com participação da "
                "família"
            ),
            "pergunta_sugerida": (
                "Como a rede decide, com a família, entre classe "
                "comum com apoios e classe exclusiva, e como essa "
                "decisão é revisada?"
            ),
        },
        {
            "tema": "aee_e_sala_de_recursos",
            "fato_da_fonte": fato_aee,
            "lacuna_da_fonte": (
                "AEE declarado como oferecido não diz carga "
                "horária, profissionais, fila nem se o atendimento "
                "acontece na própria escola ou em outro endereço; "
                "declarado como não oferecido também não diz se há "
                "atendimento em centro ou escola vizinha."
            ),
            "documento_a_pedir": (
                "relação oficial dos pontos de AEE da rede, com "
                "endereço, etapas atendidas, profissionais, vagas "
                "e fila, com data e responsável pela conferência"
            ),
            "pergunta_sugerida": (
                "Onde cada aluno com matrícula de educação "
                "especial é atendido no AEE, com quantas horas por "
                "semana e qual é a fila hoje?"
            ),
        },
        {
            "tema": "acessibilidade_e_materiais",
            "fato_da_fonte": (
                "Sala de recursos, material pedagógico para a "
                "educação especial, banheiro acessível e recursos "
                "de acessibilidade saem com percentual e "
                "denominador, no recorte inteiro e entre as escolas "
                "com matrícula de educação especial declarada."
            ),
            "lacuna_da_fonte": (
                "Item declarado não diz estado, funcionamento nem "
                "rota acessível completa; sem declaração nunca é "
                "'não tem' e nenhum item, sozinho, torna a escola "
                "acessível."
            ),
            "documento_a_pedir": (
                "diagnóstico oficial de acessibilidade por escola "
                "(rotas, banheiros, sinalização e materiais), com "
                "plano de adequação, prazos e fonte de recurso"
            ),
            "pergunta_sugerida": (
                "Quais escolas com alunos da educação especial "
                "ainda não têm rota acessível completa, e qual é o "
                "plano de adequação de cada uma, com prazo?"
            ),
        },
        {
            "tema": "docentes_e_acompanhamento",
            "fato_da_fonte": (
                "Docentes da educação especial saem somados como "
                "declarados, com alunos por docente só no pareado "
                "das escolas que declararam matrículas e docentes; "
                "docente em duas escolas conta nas duas."
            ),
            "lacuna_da_fonte": (
                "A fonte não diz formação específica, vínculo, "
                "carga horária nem profissionais de apoio "
                "(cuidadores, intérpretes, mediadores)."
            ),
            "documento_a_pedir": (
                "quadro oficial de profissionais da educação "
                "especial e de apoio por rede e etapa, com "
                "formação, vagas abertas e plano de contratação"
            ),
            "pergunta_sugerida": (
                "A rede assume acompanhar matrículas, AEE, "
                "acessibilidade e profissionais ano a ano, com "
                "revisão pública no conselho — e como as famílias "
                "acompanham?"
            ),
        },
    ]


def inclusao_educacao_especial_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Inclusão e educação especial na cidade, só com agregados.

    Matrículas de educação especial declaradas no Censo — alunos com
    alguma deficiência, transtorno do espectro autista ou altas
    habilidades/superdotação, na definição da fonte — no total, em
    classes comuns e em classes exclusivas, por rede e por etapa,
    sempre com denominador: universo de escolas em atividade,
    escolas que declararam, cobertura de declaração com limiar
    declarado e percentual sobre as matrículas totais pareadas (só
    escolas que declararam os dois lados). Oferta de atendimento
    educacional especializado (AEE) declarada, inclusive entre as
    escolas com alguma matrícula de educação especial, docentes da
    educação especial e contexto de acessibilidade (sala de
    recursos, material pedagógico, banheiro acessível e recursos de
    acessibilidade) com denominador. Filtro de rede/etapa opcional
    (etapa estreita o universo às escolas que a oferecem; a linha
    por etapa traz as matrículas de educação especial daquela
    etapa). Evolução entre anos do Censo acumulados na base
    completa, no mesmo recorte; com um ano só ou na base leve, a
    ausência é declarada. Cartão compartilhável de até 700
    caracteres e roteiro de perguntas para famílias e conselho
    escolar. Sem diagnóstico, sem lista de escolas "inclusivas",
    sem ranking nem recomendação de matrícula, e nenhum aluno ou
    escola identificado. Responde na base leve com os agregados por
    município e na completa com os mesmos números; asset leve
    anterior declara a parcialidade, mantém denominador e contexto
    de acessibilidade do agregado e não estima matrícula nenhuma.
    """
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
        etapa_ok = _resolver_etapa(etapa)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}

    def linhas_do_recorte(
        base: _Base, ano: int, *, com_etapa: bool
    ) -> list[dict[str, Any]]:
        """Escolas em atividade do município/rede (e etapa), base completa."""
        condicoes = [
            "ano_censo = ?",
            "codigo_ibge = ?",
            "situacao = 'em_atividade'",
        ]
        parametros: list[Any] = [ano, municipio.codigo_ibge]
        if rede_ok == "publica":
            condicoes.append(
                "rede IN ('federal', 'estadual', 'municipal')"
            )
        elif rede_ok:
            condicoes.append("rede = ?")
            parametros.append(rede_ok)
        if com_etapa and etapa_ok:
            condicoes.append(f"{ETAPAS[etapa_ok][1]} > 0")
        return [
            dict(linha)
            for linha in base.conexao.execute(
                "SELECT * FROM escolas WHERE "
                + " AND ".join(condicoes)
                + " ORDER BY nome, codigo_inep",
                parametros,
            )
        ]

    def consultar(base: _Base) -> dict[str, Any]:
        ano_censo = base.ano_censo(0)
        anos = base.anos_censo()
        if base.leve:
            recorte = etapa_ok or "todas"
            linhas_agregado = _linhas_agregado(
                base, municipio, rede_ok, recorte, ano_censo
            )
            linhas_todas = _linhas_agregado(
                base, municipio, rede_ok, "todas", ano_censo
            )
            universo = sum(linha["escolas"] for linha in linhas_agregado)
            universo_rede = sum(linha["escolas"] for linha in linhas_todas)
            contagens = _contagens_inclusao_agregado(linhas_agregado)
            contagens_todas = _contagens_inclusao_agregado(linhas_todas)
            resumo = _resumo_inclusao(
                rede_ok or "total", universo, contagens, ano_censo
            )
            if rede_ok == "publica":
                por_rede = [
                    {
                        **resumo,
                        "grupo": "publica",
                        "rede": "publica",
                    }
                ]
            elif rede_ok:
                por_rede = [{**resumo, "rede": rede_ok}]
            else:
                por_rede = [
                    {
                        **_resumo_inclusao(
                            linha["rede"] or "sem_rede_declarada",
                            linha["escolas"],
                            _contagens_inclusao_agregado([linha]),
                            ano_censo,
                        ),
                        "rede": linha["rede"] or "sem_rede_declarada",
                    }
                    for linha in sorted(
                        linhas_agregado,
                        key=lambda linha: (
                            REDES.index(linha["rede"])
                            if linha["rede"] in REDES
                            else len(REDES)
                        ),
                    )
                    if linha["escolas"]
                ]
            por_etapa = []
            etapas = [etapa_ok] if etapa_ok else list(ETAPAS)
            for chave_etapa in etapas:
                rotulo, _campo = ETAPAS[chave_etapa]
                oferecem = sum(
                    linha[f"escolas_com_{chave_etapa}"] or 0
                    for linha in linhas_todas
                )
                por_etapa.append(
                    _etapa_inclusao(
                        chave_etapa,
                        rotulo,
                        universo_rede=universo_rede,
                        escolas_que_oferecem=oferecem,
                        matriculas_etapa=(
                            _soma_agregada(
                                linhas_todas,
                                f"matriculas_{chave_etapa}_soma",
                            )
                            if oferecem
                            else 0
                        ),
                        contagens=contagens_todas,
                        ano_censo=ano_censo,
                    )
                )
            evolucao: dict[str, Any] = {
                "disponivel": False,
                "motivo": (
                    "a base leve guarda os agregados de inclusão só "
                    f"do Censo mais recente ({ano_censo}); evolução "
                    "entre anos exige a base completa com mais de "
                    "um ano acumulado e não é estimada do agregado"
                ),
                "serie": [],
            }
        else:
            colunas_escola = base.colunas("escolas")
            obrigatorias = [
                "matriculas_educacao_especial",
                "matriculas_educacao_especial_classe_comum",
                "matriculas_educacao_especial_classe_exclusiva",
                "aee_oferta_codigo",
            ]
            faltando = [
                coluna for coluna in obrigatorias
                if coluna not in colunas_escola
            ]
            if faltando:
                raise _ErroConsulta(
                    "A base completa local é anterior às matrículas "
                    "de educação especial e não traz "
                    + ", ".join(faltando)
                    + "; nenhum agregado de inclusão é estimado. "
                    "Atualize a base para ingerir as colunas novas "
                    "do Censo.",
                    instrucao=_instrucao_atualizar(),
                )
            linhas = linhas_do_recorte(base, ano_censo, com_etapa=True)
            linhas_rede = linhas_do_recorte(
                base, ano_censo, com_etapa=False
            )
            contagens = _contagens_inclusao_linhas(linhas)
            contagens_todas = _contagens_inclusao_linhas(linhas_rede)
            resumo = _resumo_inclusao(
                rede_ok or "total", len(linhas), contagens, ano_censo
            )
            por_rede = [
                {
                    **_resumo_inclusao(
                        chave,
                        len(do_grupo),
                        _contagens_inclusao_linhas(do_grupo),
                        ano_censo,
                    ),
                    "rede": chave,
                }
                for chave, do_grupo in _grupos_de_rede(
                    linhas, rede_ok, com_total=False
                )
            ]
            por_etapa = []
            etapas = [etapa_ok] if etapa_ok else list(ETAPAS)
            for chave_etapa in etapas:
                rotulo, campo = ETAPAS[chave_etapa]
                oferecem = [
                    e for e in linhas_rede if (e.get(campo) or 0) > 0
                ]
                por_etapa.append(
                    _etapa_inclusao(
                        chave_etapa,
                        rotulo,
                        universo_rede=len(linhas_rede),
                        escolas_que_oferecem=len(oferecem),
                        matriculas_etapa=(
                            sum(e[campo] for e in oferecem)
                            if oferecem
                            else 0
                        ),
                        contagens=contagens_todas,
                        ano_censo=ano_censo,
                    )
                )
            if len(anos) > 1:
                serie = []
                for ano_serie in anos:
                    linhas_ano = linhas_do_recorte(
                        base, ano_serie, com_etapa=True
                    )
                    resumo_ano = _resumo_inclusao(
                        rede_ok or "total",
                        len(linhas_ano),
                        _contagens_inclusao_linhas(linhas_ano),
                        ano_serie,
                    )
                    serie.append(
                        {
                            "ano_censo": ano_serie,
                            "universo_escolas": resumo_ano[
                                "universo_escolas"
                            ],
                            "cobertura_declaracao_percentual": resumo_ano[
                                "cobertura_declaracao_percentual"
                            ],
                            "matriculas_educacao_especial": resumo_ano[
                                "matriculas_educacao_especial"
                            ],
                            "percentual_educacao_especial_sobre_total_pareado": resumo_ano[
                                "percentual_educacao_especial_sobre_total_pareado"
                            ],
                            "percentual_classe_comum_pareado": resumo_ano[
                                "classe_comum"
                            ][
                                "percentual_sobre_classe_comum_mais_exclusiva_pareado"
                            ],
                            "escolas_com_alguma_matricula_educacao_especial": resumo_ano[
                                "escolas_com_alguma_matricula_educacao_especial"
                            ],
                        }
                    )
                primeira, ultima = serie[0], serie[-1]
                if (
                    primeira[
                        "percentual_educacao_especial_sobre_total_pareado"
                    ]
                    is None
                    or ultima[
                        "percentual_educacao_especial_sobre_total_pareado"
                    ]
                    is None
                ):
                    variacao: dict[str, Any] = {
                        "comparavel": False,
                        "ano_inicial": primeira["ano_censo"],
                        "ano_final": ultima["ano_censo"],
                        "motivo_recusa": (
                            "percentual sem denominador pareado "
                            "declarado em pelo menos um dos anos no "
                            "mesmo recorte; variação não calculada e "
                            "campo de variação omitido, nunca zero"
                        ),
                    }
                else:
                    variacao = {
                        "comparavel": True,
                        "ano_inicial": primeira["ano_censo"],
                        "ano_final": ultima["ano_censo"],
                        "variacao_percentual_educacao_especial_pontos": round(
                            ultima[
                                "percentual_educacao_especial_sobre_total_pareado"
                            ]
                            - primeira[
                                "percentual_educacao_especial_sobre_total_pareado"
                            ],
                            1,
                        ),
                        "variacao_percentual_classe_comum_pontos": (
                            round(
                                ultima["percentual_classe_comum_pareado"]
                                - primeira[
                                    "percentual_classe_comum_pareado"
                                ],
                                1,
                            )
                            if primeira["percentual_classe_comum_pareado"]
                            is not None
                            and ultima["percentual_classe_comum_pareado"]
                            is not None
                            else None
                        ),
                    }
                evolucao = {
                    "disponivel": True,
                    "recorte": (
                        f"rede {rede_ok}"
                        if rede_ok
                        else "cidade (todas as redes)"
                    )
                    + (f", etapa {etapa_ok}" if etapa_ok else ""),
                    "serie": serie,
                    "variacao_primeiro_ultimo_ano": variacao,
                }
            else:
                evolucao = {
                    "disponivel": False,
                    "motivo": (
                        f"a base local só tem o Censo de {ano_censo} "
                        "acumulado; evolução entre anos exige mais "
                        "de um ano na base e não é estimada a "
                        "partir de um ano só"
                    ),
                    "serie": [],
                }

        alertas = [
            "Só agregados declarados no Censo: matrícula de "
            "educação especial é a de aluno com alguma deficiência, "
            "transtorno do espectro autista ou altas "
            "habilidades/superdotação, na definição da fonte; "
            "nenhum aluno é identificado e nenhuma escola é "
            "nomeada ou classificada como 'inclusiva'.",
            "Percentual de classe comum ou de educação especial "
            "não é nota de inclusão nem recomendação de matrícula: "
            "a fonte não diz plano individual, apoios em sala, "
            "demanda reprimida nem quem está fora da escola. AEE "
            "declarado como oferecido não garante vaga, carga "
            "horária nem atendimento na própria escola; declarado "
            "como não oferecido não diz se há atendimento em "
            "centro ou escola vizinha.",
            "Sem endereço, bairro ou CEP na fonte, e ENEM por "
            "escola não é divulgado pelo INEP desde 2015. Item de "
            "acessibilidade declarado não diz estado nem rota "
            "acessível completa; sem declaração nunca é 'não tem'.",
        ]
        parcial_motivos: list[str] = []
        if not resumo["disponivel"]:
            parcial_motivos.append(
                "base leve anterior às matrículas de educação "
                "especial agregadas: números de inclusão "
                "indisponíveis nessa base, declarados; denominador, "
                "por rede e por etapa e o contexto de "
                "acessibilidade que o agregado já traz respondem, "
                "sem estimar matrícula nenhuma a partir dele"
            )
            alertas.append(
                "A base que respondeu é anterior às matrículas de "
                "educação especial agregadas: apague o cache da "
                "base leve para baixar o asset mais recente na "
                "próxima consulta ou gere a base completa com "
                "`escola-da-minha-cidade-atualizar`. Enquanto isso, "
                "denominador e limites respondem, sem os números "
                "de inclusão."
            )
        if resumo["abaixo_do_limiar_cobertura"]:
            parcial_motivos.append(
                "cobertura de declaração abaixo do limiar declarado "
                f"de {_fmt_numero(_LIMIAR_COBERTURA_INCLUSAO, 0)}% "
                f"({resumo['denominador_escolas_declaradas']} de "
                f"{resumo['universo_escolas']} escolas declararam "
                "as matrículas de educação especial); a leitura é "
                "a das escolas que declararam, não a da cidade "
                "inteira"
            )
            alertas.append(
                "Cobertura de declaração baixa: menos da metade do "
                "universo declarou as matrículas de educação "
                "especial; cobrar a declaração completa faz parte "
                "do roteiro."
            )
        if not resumo["universo_escolas"]:
            alertas.append(
                "Nenhuma escola em atividade neste município e "
                f"recorte no Censo de {ano_censo} da base local; "
                "agregados indisponíveis, nunca zero."
            )
        resposta: dict[str, Any] = {
            "municipio": _bloco_municipio(municipio),
            "ano_censo": ano_censo,
            "anos_disponiveis": anos,
            "filtro": {
                "situacao": "em_atividade",
                "rede": rede_ok,
                "etapa": etapa_ok,
            },
            "inclusao_disponivel": resumo["disponivel"],
            "limiar_cobertura_percentual": _LIMIAR_COBERTURA_INCLUSAO,
            "universo_escolas": resumo["universo_escolas"],
            "resumo": resumo,
            "por_rede": por_rede,
            "por_etapa": por_etapa,
            "evolucao_entre_anos": evolucao,
            "roteiro_perguntas_familias_conselho": (
                _roteiro_perguntas_inclusao(municipio, resumo, ano_censo)
            ),
            "cartao_compartilhavel": _cartao_compartilhavel_inclusao(
                municipio, resumo, ano_censo, rede_ok, etapa_ok
            ),
            "alertas": alertas,
            "cruzamento_sugerido": cruzamento_sugerido(
                municipio.codigo_ibge
            ),
            "fonte": montar_fonte(
                ano_censo=ano_censo,
                amostra=resumo["universo_escolas"],
                metodo=(
                    "Escolas em atividade no Censo mais recente da "
                    "base, no município (e na rede/etapa pedidas; "
                    "etapa derivada de matrículas declaradas "
                    "maiores que zero e estreita o universo às "
                    "escolas que a oferecem). Matrículas de "
                    "educação especial como declaradas na fonte "
                    "(alunos com alguma deficiência, transtorno do "
                    "espectro autista ou altas "
                    "habilidades/superdotação), no total, em "
                    "classes comuns do ensino regular/EJA e em "
                    "classes exclusivas, e por etapa; percentual "
                    "sobre as matrículas totais pareadas soma só "
                    "as escolas que declararam os dois lados, e o "
                    "percentual de classe comum/exclusiva usa o "
                    "pareado das escolas que declararam total, "
                    "classe comum e classe exclusiva, com a "
                    "diferença para o total declarada. Oferta de "
                    "AEE como declarada (não oferece, oferece não "
                    "exclusivamente, oferece exclusivamente), "
                    "também entre as escolas com alguma matrícula "
                    "de educação especial, sem nomear escola. "
                    "Docentes da educação especial somados como "
                    "declarados (docente em duas escolas conta nas "
                    "duas), alunos por docente só no pareado. "
                    "Acessibilidade com denominador explícito por "
                    "item. Ausência nunca vira zero, ordem neutra "
                    "por rede e etapa, sem diagnóstico, sem lista "
                    "de escolas 'inclusivas', sem ranking nem "
                    "recomendação de matrícula. Na base leve sem "
                    "os agregados de educação especial, o "
                    "denominador e o contexto de acessibilidade "
                    "vêm do agregado por município e os números "
                    "de inclusão saem indisponíveis declarados."
                ),
            ),
        }
        if parcial_motivos:
            resposta["parcial"] = True
            resposta["parcial_motivos"] = parcial_motivos
        return resposta

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- IDEB da cidade


def ideb_da_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    etapa: str = "",
    rede: str = "",
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """IDEB das redes do município por etapa, com série histórica e contexto."""
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
        etapa_ok = _resolver_etapa(etapa)
        if etapa_ok and etapa_ok not in ("anos_iniciais", "anos_finais", "ensino_medio"):
            raise _ErroConsulta(
                "IDEB só existe para anos_iniciais, anos_finais e ensino_medio; "
                "creche, pré-escola e EJA não têm IDEB."
            )
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}

    def consultar(base: _Base) -> dict[str, Any]:
        condicoes = ["codigo_ibge = ?"]
        parametros: list[Any] = [municipio.codigo_ibge]
        if etapa_ok:
            condicoes.append("etapa = ?")
            parametros.append(etapa_ok)
        if rede_ok:
            condicoes.append("rede = ?")
            parametros.append(rede_ok)
        linhas = [
            dict(linha)
            for linha in base.conexao.execute(
                "SELECT etapa, rede, ano, ideb, indicador_rendimento, "
                f"nota_saeb_media FROM ideb_municipio WHERE {' AND '.join(condicoes)} "
                "ORDER BY etapa, rede, ano",
                parametros,
            )
        ]
        series: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for linha in linhas:
            series.setdefault((linha["etapa"], linha["rede"]), []).append(
                {
                    "ano": linha["ano"],
                    "ideb": linha["ideb"],
                    "indicador_rendimento": linha["indicador_rendimento"],
                    "nota_saeb_media": linha["nota_saeb_media"],
                }
            )
        resultado_series = []
        for (etapa_serie, rede_serie), serie in sorted(series.items()):
            com_ideb = [ponto for ponto in serie if ponto["ideb"] is not None]
            variacao = None
            if len(com_ideb) >= 2:
                variacao = round(com_ideb[-1]["ideb"] - com_ideb[-2]["ideb"], 2)
            resultado_series.append(
                {
                    "etapa": etapa_serie,
                    "rotulo": ETAPAS[etapa_serie][0],
                    "rede": rede_serie,
                    "serie": serie,
                    "ultimo_ano_com_ideb": com_ideb[-1]["ano"] if com_ideb else None,
                    "ultimo_ideb": com_ideb[-1]["ideb"] if com_ideb else None,
                    "variacao_ultimo_ciclo": variacao,
                }
            )

        # Cobertura por escola na edição mais recente da base, com
        # denominador: quantas escolas da cidade têm IDEB divulgado.
        ano_ideb = base.ano_ideb()
        cobertura_escolas = []
        if ano_ideb:
            for etapa_cobertura in ("anos_iniciais", "anos_finais", "ensino_medio"):
                if etapa_ok and etapa_cobertura != etapa_ok:
                    continue
                if base.leve:
                    linha = base.conexao.execute(
                        "SELECT escolas_no_arquivo, "
                        "escolas_com_ideb_divulgado "
                        "FROM ideb_cobertura_municipio "
                        "WHERE codigo_ibge = ? AND etapa = ? AND ano = ?",
                        (municipio.codigo_ibge, etapa_cobertura, ano_ideb),
                    ).fetchone()
                else:
                    linha = base.conexao.execute(
                        "SELECT COUNT(DISTINCT codigo_inep), "
                        "COUNT(DISTINCT CASE WHEN ideb IS NOT NULL THEN codigo_inep END) "
                        "FROM ideb_escola WHERE codigo_ibge = ? AND etapa = ? AND ano = ?",
                        (municipio.codigo_ibge, etapa_cobertura, ano_ideb),
                    ).fetchone()
                if linha and linha[0]:
                    cobertura_escolas.append(
                        {
                            "etapa": etapa_cobertura,
                            "ano": ano_ideb,
                            "escolas_no_arquivo": linha[0],
                            "escolas_com_ideb_divulgado": linha[1],
                            "escolas_sem_ideb_divulgado": linha[0] - linha[1],
                        }
                    )
        alertas = [
            "IDEB reflete contexto socioeconômico, seletividade e "
            "participação, não só a escola ou a rede; não ordene escolas "
            "nem cidades por qualidade a partir dele.",
        ]
        if not resultado_series:
            alertas.append(
                "Nenhuma série de IDEB deste município nos arquivos da base "
                "para o recorte pedido; ausência não é zero."
            )
        return {
            "municipio": _bloco_municipio(municipio),
            "filtro": {"etapa": etapa_ok, "rede": rede_ok},
            "series": resultado_series,
            "cobertura_escolas": cobertura_escolas,
            "alertas": alertas,
            "fonte": montar_fonte(
                ano_ideb=ano_ideb,
                amostra=len(linhas),
                metodo=(
                    "IDEB oficial por município e rede, série histórica do "
                    "arquivo de divulgação. Ano sem valor é ano sem IDEB "
                    "divulgado para a rede, nunca zero. Componentes "
                    "(rendimento e nota média do Saeb) só aparecem quando "
                    "o arquivo os traz."
                ),
            ),
        }

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- evolução do IDEB


def evolucao_ideb_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    etapa: str = "",
    rede: str = "",
    ano_inicial: int = 0,
    ano_final: int = 0,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Evolução do IDEB do município entre ciclos, por etapa e rede.

    Série completa de cada etapa×rede no período pedido, variação em
    pontos entre ciclos consecutivos e no período inteiro, sempre com
    a cobertura de escolas com IDEB divulgado ao lado (por etapa e ano,
    todas as redes do arquivo de escolas). Ciclo sem divulgação recusa
    a variação daquele passo — sem campo de variação e com o motivo —
    e nunca vira zero; os valores absolutos dos demais ciclos
    continuam na resposta. Sem ranking: a leitura é da própria cidade
    ao longo do tempo, com contexto, não uma nota de qualidade.
    """
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
        etapa_ok = _resolver_etapa(etapa)
        if etapa_ok and etapa_ok not in ("anos_iniciais", "anos_finais", "ensino_medio"):
            raise _ErroConsulta(
                "IDEB só existe para anos_iniciais, anos_finais e ensino_medio; "
                "creche, pré-escola e EJA não têm IDEB."
            )
        ano_inicial = int(ano_inicial or 0)
        ano_final = int(ano_final or 0)
        if ano_inicial and ano_final and ano_inicial > ano_final:
            raise _ErroConsulta(
                f"Período invertido: ano_inicial {ano_inicial} é depois de "
                f"ano_final {ano_final}."
            )
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}

    def consultar(base: _Base) -> dict[str, Any]:
        condicoes = ["codigo_ibge = ?"]
        parametros: list[Any] = [municipio.codigo_ibge]
        if etapa_ok:
            condicoes.append("etapa = ?")
            parametros.append(etapa_ok)
        if rede_ok:
            condicoes.append("rede = ?")
            parametros.append(rede_ok)
        if ano_inicial:
            condicoes.append("ano >= ?")
            parametros.append(ano_inicial)
        if ano_final:
            condicoes.append("ano <= ?")
            parametros.append(ano_final)
        linhas = [
            dict(linha)
            for linha in base.conexao.execute(
                "SELECT etapa, rede, ano, ideb, indicador_rendimento, "
                f"nota_saeb_media FROM ideb_municipio WHERE {' AND '.join(condicoes)} "
                "ORDER BY etapa, rede, ano",
                parametros,
            )
        ]

        # Cobertura por etapa e ano no arquivo de escolas: quantas
        # escolas da cidade têm IDEB divulgado em cada ciclo. O arquivo
        # de escolas não separa a cobertura por rede nesta base, então
        # o escopo vai declarado em cada ponto.
        cobertura: dict[tuple[str, int], dict[str, Any]] = {}
        consulta_cobertura = (
            "SELECT etapa, ano, escolas_no_arquivo, "
            "escolas_com_ideb_divulgado FROM ideb_cobertura_municipio "
            "WHERE codigo_ibge = ?"
            if base.leve
            else "SELECT etapa, ano, COUNT(DISTINCT codigo_inep), "
            "COUNT(DISTINCT CASE WHEN ideb IS NOT NULL THEN codigo_inep END) "
            "FROM ideb_escola WHERE codigo_ibge = ? GROUP BY etapa, ano"
        )
        for linha in base.conexao.execute(
            consulta_cobertura,
            (municipio.codigo_ibge,),
        ):
            total, com = linha[2], linha[3]
            cobertura[(linha[0], linha[1])] = {
                "escopo": "escolas da cidade na etapa, todas as redes do arquivo",
                "escolas_no_arquivo": total,
                "escolas_com_ideb_divulgado": com,
                "escolas_sem_ideb_divulgado": total - com,
                "percentual_com_ideb_divulgado": (
                    round(100 * com / total, 1) if total else None
                ),
            }

        def cobertura_do_ponto(etapa_serie: str, ano: int) -> dict[str, Any]:
            return cobertura.get(
                (etapa_serie, ano),
                {
                    "escopo": "escolas da cidade na etapa, todas as redes do arquivo",
                    "escolas_no_arquivo": None,
                    "escolas_com_ideb_divulgado": None,
                    "escolas_sem_ideb_divulgado": None,
                    "percentual_com_ideb_divulgado": None,
                    "motivo": (
                        "sem linhas de escola desta etapa neste ano na base; "
                        "cobertura indisponível, não é zero"
                    ),
                },
            )

        series_brutas: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for linha in linhas:
            series_brutas.setdefault((linha["etapa"], linha["rede"]), []).append(linha)

        series: list[dict[str, Any]] = []
        ciclos: list[dict[str, Any]] = []
        motivos_recusa: list[str] = []
        for (etapa_serie, rede_serie), pontos_brutos in sorted(series_brutas.items()):
            pontos = [
                {
                    "ano": ponto["ano"],
                    "ideb": ponto["ideb"],
                    "indicador_rendimento": ponto["indicador_rendimento"],
                    "nota_saeb_media": ponto["nota_saeb_media"],
                    "cobertura_escolas": cobertura_do_ponto(
                        etapa_serie, ponto["ano"]
                    ),
                }
                for ponto in pontos_brutos
            ]
            variacoes: list[dict[str, Any]] = []
            for anterior, atual in zip(pontos, pontos[1:]):
                registro: dict[str, Any] = {
                    "ano_anterior": anterior["ano"],
                    "ano": atual["ano"],
                    "anos_entre_ciclos": atual["ano"] - anterior["ano"],
                    "ideb_anterior": anterior["ideb"],
                    "ideb": atual["ideb"],
                    "cobertura_percentual_anterior": anterior["cobertura_escolas"][
                        "percentual_com_ideb_divulgado"
                    ],
                    "cobertura_percentual": atual["cobertura_escolas"][
                        "percentual_com_ideb_divulgado"
                    ],
                }
                if anterior["ideb"] is None or atual["ideb"] is None:
                    registro["comparavel"] = False
                    registro["motivo_recusa"] = (
                        "IDEB não divulgado em pelo menos um dos dois ciclos "
                        "para esta etapa/rede; ausência não é zero e a "
                        "variação do passo não é calculada"
                    )
                    motivos_recusa.append(
                        f"{etapa_serie}/{rede_serie} "
                        f"{anterior['ano']}→{atual['ano']}: "
                        + registro["motivo_recusa"]
                    )
                else:
                    registro["comparavel"] = True
                    registro["variacao_pontos"] = round(
                        atual["ideb"] - anterior["ideb"], 2
                    )
                    if (
                        registro["cobertura_percentual_anterior"] is not None
                        and registro["cobertura_percentual"] is not None
                    ):
                        registro["cobertura_diferenca_pontos_percentuais"] = round(
                            registro["cobertura_percentual"]
                            - registro["cobertura_percentual_anterior"],
                            1,
                        )
                variacoes.append(registro)
                ciclos.append(
                    {
                        "etapa": etapa_serie,
                        "rotulo": ETAPAS[etapa_serie][0],
                        "rede": rede_serie,
                        "ano": atual["ano"],
                        "ideb": atual["ideb"],
                        "indicador_rendimento": atual["indicador_rendimento"],
                        "nota_saeb_media": atual["nota_saeb_media"],
                        "escolas_no_arquivo": atual["cobertura_escolas"][
                            "escolas_no_arquivo"
                        ],
                        "escolas_com_ideb_divulgado": atual["cobertura_escolas"][
                            "escolas_com_ideb_divulgado"
                        ],
                        "escolas_sem_ideb_divulgado": atual["cobertura_escolas"][
                            "escolas_sem_ideb_divulgado"
                        ],
                        "cobertura_percentual_com_ideb_divulgado": atual[
                            "cobertura_escolas"
                        ]["percentual_com_ideb_divulgado"],
                        "ano_anterior": anterior["ano"],
                        "ideb_anterior": anterior["ideb"],
                        "comparavel_com_ciclo_anterior": registro["comparavel"],
                        **(
                            {"variacao_pontos": registro["variacao_pontos"]}
                            if registro["comparavel"]
                            else {"motivo_recusa": registro["motivo_recusa"]}
                        ),
                    }
                )
            if pontos:
                primeiro = pontos[0]
                ciclos.insert(
                    len(ciclos) - len(variacoes),
                    {
                        "etapa": etapa_serie,
                        "rotulo": ETAPAS[etapa_serie][0],
                        "rede": rede_serie,
                        "ano": primeiro["ano"],
                        "ideb": primeiro["ideb"],
                        "indicador_rendimento": primeiro["indicador_rendimento"],
                        "nota_saeb_media": primeiro["nota_saeb_media"],
                        "escolas_no_arquivo": primeiro["cobertura_escolas"][
                            "escolas_no_arquivo"
                        ],
                        "escolas_com_ideb_divulgado": primeiro["cobertura_escolas"][
                            "escolas_com_ideb_divulgado"
                        ],
                        "escolas_sem_ideb_divulgado": primeiro["cobertura_escolas"][
                            "escolas_sem_ideb_divulgado"
                        ],
                        "cobertura_percentual_com_ideb_divulgado": primeiro[
                            "cobertura_escolas"
                        ]["percentual_com_ideb_divulgado"],
                        "ano_anterior": None,
                        "ideb_anterior": None,
                        "comparavel_com_ciclo_anterior": None,
                        "motivo_recusa": "primeiro ciclo do período pedido",
                    },
                )

            com_ideb = [ponto for ponto in pontos if ponto["ideb"] is not None]
            if len(com_ideb) >= 2:
                variacao_periodo: dict[str, Any] = {
                    "comparavel": True,
                    "ano_inicial_com_ideb": com_ideb[0]["ano"],
                    "ano_final_com_ideb": com_ideb[-1]["ano"],
                    "ideb_inicial": com_ideb[0]["ideb"],
                    "ideb_final": com_ideb[-1]["ideb"],
                    "variacao_pontos": round(
                        com_ideb[-1]["ideb"] - com_ideb[0]["ideb"], 2
                    ),
                    "ciclos_com_ideb": len(com_ideb),
                    "ciclos_sem_ideb_divulgado": len(pontos) - len(com_ideb),
                }
                variacao_periodo["direcao"] = (
                    "alta"
                    if variacao_periodo["variacao_pontos"] > 0
                    else "queda"
                    if variacao_periodo["variacao_pontos"] < 0
                    else "estavel"
                )
            else:
                variacao_periodo = {
                    "comparavel": False,
                    "ciclos_com_ideb": len(com_ideb),
                    "ciclos_sem_ideb_divulgado": len(pontos) - len(com_ideb),
                    "motivo_recusa": (
                        "menos de dois ciclos com IDEB divulgado no período; "
                        "sem variação de período, e faltante nunca vira zero"
                    ),
                }
                motivos_recusa.append(
                    f"{etapa_serie}/{rede_serie} no período: "
                    + variacao_periodo["motivo_recusa"]
                )
            series.append(
                {
                    "etapa": etapa_serie,
                    "rotulo": ETAPAS[etapa_serie][0],
                    "rede": rede_serie,
                    "serie": pontos,
                    "variacoes_entre_ciclos": variacoes,
                    "variacao_periodo": variacao_periodo,
                    "primeiro_ano_com_ideb": com_ideb[0]["ano"] if com_ideb else None,
                    "ultimo_ano_com_ideb": com_ideb[-1]["ano"] if com_ideb else None,
                    "ultimo_ideb": com_ideb[-1]["ideb"] if com_ideb else None,
                }
            )

        anos = sorted({linha["ano"] for linha in linhas})
        alertas = [
            "IDEB reflete contexto socioeconômico, seletividade e "
            "participação, não só a escola ou a rede; evolução entre "
            "ciclos é leitura da própria cidade ao longo do tempo, sem "
            "ranking de qualidade.",
            "Variação acompanhada de mudança na cobertura de escolas com "
            "IDEB divulgado não é só desempenho: leia os dois lado a lado.",
        ]
        if motivos_recusa:
            alertas.append(
                "Há passo(s) sem variação calculada por falta de divulgação "
                "num dos ciclos; o motivo vai declarado e faltante nunca "
                "vira zero."
            )
        if not series:
            alertas.append(
                "Nenhuma série de IDEB deste município nos arquivos da base "
                "para o recorte e período pedidos; ausência não é zero."
            )
        return {
            "municipio": _bloco_municipio(municipio),
            "filtro": {
                "etapa": etapa_ok,
                "rede": rede_ok,
                "ano_inicial": ano_inicial or None,
                "ano_final": ano_final or None,
            },
            "periodo_coberto": {
                "primeiro_ano": anos[0] if anos else None,
                "ultimo_ano": anos[-1] if anos else None,
                "ciclos": anos,
            },
            "series": series,
            "ciclos": ciclos,
            "comparabilidade": {
                "mesma_etapa_e_rede_em_cada_serie": True,
                "variacao": "pontos de IDEB entre ciclos consecutivos da série",
                "motivos_recusa": motivos_recusa,
            },
            "alertas": alertas,
            "cruzamento_sugerido": cruzamento_sugerido(municipio.codigo_ibge),
            "fonte": montar_fonte(
                ano_ideb=base.ano_ideb(),
                amostra=len(linhas),
                metodo=(
                    "IDEB oficial por município e rede, série histórica do "
                    "arquivo de divulgação, por etapa×rede no período "
                    "pedido. Variação em pontos entre ciclos consecutivos "
                    "e entre o primeiro e o último ciclo com divulgação; "
                    "ciclo sem valor recusa a variação do passo, sem campo "
                    "de variação, e nunca vira zero. Cobertura é das "
                    "escolas da cidade na etapa e ano, todas as redes do "
                    "arquivo de escolas, com denominador declarado; ano "
                    "sem linhas de escola sai com cobertura indisponível. "
                    "Componentes (rendimento e nota média do Saeb) só "
                    "aparecem quando o arquivo os traz. Sem ranking."
                ),
            ),
        }

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- rendimento escolar

ETAPAS_RENDIMENTO = ("anos_iniciais", "anos_finais", "ensino_medio")
# Ordem neutra e declarada das redes, como a fonte as publica; não é
# ranking de qualidade entre redes.
REDES_RENDIMENTO = ("total", "publica", "federal", "estadual", "municipal", "privada")
_DENOMINADOR_RENDIMENTO = (
    "matrículas com situação informada na segunda etapa do Censo "
    "Escolar (Situação do Aluno): aprovado + reprovado + abandono = "
    "100%; matrícula sem situação informada fica fora do denominador"
)


def _instrucao_rendimento() -> str:
    return (
        "Rode `escola-da-minha-cidade-atualizar` para baixar as Taxas "
        "de Rendimento Escolar por município do INEP e carregá-las na "
        "base local, preservando Censo, IDEB e anos já acumulados "
        "(`--sem-censo --sem-ideb` carrega só as taxas; "
        "`--rendimento-arquivo <arquivo>` usa um ZIP/planilha já "
        "baixado em vez de baixar)."
    )


def rendimento_escolar_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    etapa: str = "",
    rede: str = "",
    ano: int = 0,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Aprovação, reprovação e abandono do município, por rede e etapa.

    Taxas oficiais do INEP em percentual, com ano, rede e etapa
    declarados e o denominador explícito (matrículas com situação
    informada). Taxa faltante na fonte (`--`) sai sem o campo da taxa e
    com o motivo, nunca como zero; base sem as taxas carregadas recusa
    com a instrução de como carregar, sem inventar número. Sem ranking
    entre redes ou cidades.
    """
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = (
            "total"
            if rede and normalizar_nome(rede).lower() == "total"
            else _resolver_rede(rede)
        )
        etapa_ok = _resolver_etapa(etapa)
        if etapa_ok and etapa_ok not in ETAPAS_RENDIMENTO:
            raise _ErroConsulta(
                "Taxas de rendimento só existem para anos_iniciais, "
                "anos_finais e ensino_medio; creche, pré-escola e EJA "
                "ficam fora do cálculo da fonte."
            )
        ano = int(ano or 0)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}

    def consultar(base: _Base) -> dict[str, Any]:
        anos = base.anos_rendimento()
        if not anos:
            raise _ErroConsulta(
                "A base local ainda não tem as taxas de rendimento "
                "escolar carregadas, então não há aprovação, reprovação "
                "nem abandono para consultar.",
                instrucao=_instrucao_rendimento(),
            )
        if ano and ano not in anos:
            raise _ErroConsulta(
                f"A base local não tem taxas de rendimento de {ano}; "
                f"anos disponíveis: {anos}."
            )
        ano_ok = ano or anos[-1]
        condicoes = ["ano = ?", "codigo_ibge = ?"]
        parametros: list[Any] = [ano_ok, municipio.codigo_ibge]
        if etapa_ok:
            condicoes.append("etapa = ?")
            parametros.append(etapa_ok)
        if rede_ok:
            condicoes.append("rede = ?")
            parametros.append(rede_ok)
        linhas = [
            dict(linha)
            for linha in base.conexao.execute(
                "SELECT etapa, rede, taxa_aprovacao, taxa_reprovacao, "
                "taxa_abandono, taxa_nao_resposta FROM rendimento_municipio "
                f"WHERE {' AND '.join(condicoes)}",
                parametros,
            )
        ]
        linhas.sort(
            key=lambda linha: (
                ETAPAS_RENDIMENTO.index(linha["etapa"])
                if linha["etapa"] in ETAPAS_RENDIMENTO
                else len(ETAPAS_RENDIMENTO),
                REDES_RENDIMENTO.index(linha["rede"])
                if linha["rede"] in REDES_RENDIMENTO
                else len(REDES_RENDIMENTO),
            )
        )
        taxas: list[dict[str, Any]] = []
        alertas: list[str] = [
            "Reprovação e abandono refletem contexto socioeconômico, "
            "oferta e permanência, não só a rede ou a escola; não ordene "
            "redes nem cidades por qualidade a partir das taxas."
        ]
        for linha in linhas:
            registro: dict[str, Any] = {
                "etapa": linha["etapa"],
                "rotulo": ETAPAS[linha["etapa"]][0],
                "rede": linha["rede"],
                "ano": ano_ok,
                "denominador": _DENOMINADOR_RENDIMENTO,
            }
            faltantes = []
            for campo in (
                "taxa_aprovacao",
                "taxa_reprovacao",
                "taxa_abandono",
                "taxa_nao_resposta",
            ):
                if linha[campo] is None:
                    faltantes.append(campo)
                else:
                    registro[campo] = linha[campo]
            if faltantes:
                registro["faltantes"] = faltantes
                registro["motivo_faltante"] = (
                    "taxa não divulgada para esta etapa/rede na fonte "
                    "(`--` na planilha oficial); ausência não é zero e o "
                    "campo da taxa não é devolvido"
                )
            presentes = [
                linha[campo]
                for campo in ("taxa_aprovacao", "taxa_reprovacao", "taxa_abandono")
                if linha[campo] is not None
            ]
            if len(presentes) == 3:
                soma = round(sum(presentes), 1)
                registro["soma_aprovacao_reprovacao_abandono"] = soma
                if abs(soma - 100.0) > 0.6:
                    alertas.append(
                        f"Soma das três taxas de {linha['etapa']}/"
                        f"{linha['rede']} é {soma}%, fora do esperado "
                        "(100% do denominador); confira a planilha da fonte."
                    )
            taxas.append(registro)
        if not taxas:
            alertas.append(
                "Nenhuma taxa de rendimento deste município na base para "
                f"o recorte pedido em {ano_ok}; ausência não é zero."
            )
        if any("taxa_nao_resposta" in registro.get("faltantes", []) for registro in taxas):
            alertas.append(
                "Taxa de não resposta indisponível em pelo menos um "
                "recorte: sem ela, não dá para saber quanto do "
                "denominador ficou de fora por falta de situação informada."
            )
        return {
            "municipio": _bloco_municipio(municipio),
            "ano_rendimento": ano_ok,
            "anos_disponiveis": anos,
            "filtro": {"etapa": etapa_ok, "rede": rede_ok},
            "denominador": _DENOMINADOR_RENDIMENTO,
            "taxas": taxas,
            "alertas": alertas,
            "cruzamento_sugerido": cruzamento_sugerido(municipio.codigo_ibge),
            "fonte": montar_fonte(
                ano_rendimento=ano_ok,
                amostra=len(taxas),
                metodo=(
                    "Taxas de Rendimento Escolar oficiais do INEP por "
                    "município, localização total e dependência "
                    "administrativa, nas etapas anos iniciais, anos "
                    "finais e ensino médio (total da etapa). Denominador: "
                    + _DENOMINADOR_RENDIMENTO
                    + ". EJA e classe especial fora do cálculo da fonte. "
                    "Taxa faltante sai sem o campo e com o motivo, nunca "
                    "zero. Ordem neutra por etapa e rede, sem ranking."
                ),
            ),
        }

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- infraestrutura


def infraestrutura_escolar(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    ano_censo: int = 0,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Infraestrutura das escolas em atividade, percentual com denominador."""
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}

    def consultar(base: _Base) -> dict[str, Any]:
        ano = base.ano_censo(ano_censo)
        if base.leve:
            linhas = _linhas_agregado(base, municipio, rede_ok, "todas", ano)
            total = sum(linha["escolas"] for linha in linhas)
            contagens_infra = {}
            for item in COLUNAS_INFRAESTRUTURA:
                if linhas and all(
                    f"infra_{item}_com" in linha for linha in linhas
                ):
                    contagens_infra[item] = (
                        sum(
                            linha[f"infra_{item}_com"] or 0
                            for linha in linhas
                        ),
                        sum(
                            linha[f"infra_{item}_sem"] or 0
                            for linha in linhas
                        ),
                        sum(
                            linha[f"infra_{item}_sem_informacao"] or 0
                            for linha in linhas
                        ),
                    )
                else:
                    # Item posterior ao asset (contexto de inclusão):
                    # indisponível declarado, nunca zero.
                    contagens_infra[item] = None
        else:
            condicoes = ["ano_censo = ?", "codigo_ibge = ?", "situacao = 'em_atividade'"]
            parametros: list[Any] = [ano, municipio.codigo_ibge]
            if rede_ok == "publica":
                condicoes.append("rede IN ('federal', 'estadual', 'municipal')")
            elif rede_ok:
                condicoes.append("rede = ?")
                parametros.append(rede_ok)
            onde = " AND ".join(condicoes)
            total = base.conexao.execute(
                f"SELECT COUNT(*) FROM escolas WHERE {onde}", parametros
            ).fetchone()[0]
            contagens_infra = {}
            colunas_escola = base.colunas("escolas")
            for item in COLUNAS_INFRAESTRUTURA:
                coluna = f"infra_{item}"
                if coluna not in colunas_escola:
                    contagens_infra[item] = None
                    continue
                contagens_infra[item] = base.conexao.execute(
                    f"SELECT SUM(CASE WHEN {coluna} = 1 THEN 1 ELSE 0 END), "
                    f"SUM(CASE WHEN {coluna} = 0 THEN 1 ELSE 0 END), "
                    f"SUM(CASE WHEN {coluna} IS NULL THEN 1 ELSE 0 END) "
                    f"FROM escolas WHERE {onde}",
                    parametros,
                ).fetchone()
        itens = []
        indisponiveis = []
        for item in COLUNAS_INFRAESTRUTURA:
            contagem = contagens_infra[item]
            if contagem is None:
                indisponiveis.append(ROTULOS_INFRAESTRUTURA[item])
                itens.append(
                    {
                        "item": item,
                        "rotulo": ROTULOS_INFRAESTRUTURA[item],
                        "disponivel_na_base": False,
                        "escolas_com": None,
                        "escolas_sem": None,
                        "sem_informacao": None,
                        "denominador": None,
                        "percentual": None,
                    }
                )
                continue
            com, sem, sem_informacao = contagem
            com, sem, sem_informacao = com or 0, sem or 0, sem_informacao or 0
            denominador = com + sem
            itens.append(
                {
                    "item": item,
                    "rotulo": ROTULOS_INFRAESTRUTURA[item],
                    "disponivel_na_base": True,
                    "escolas_com": com,
                    "escolas_sem": sem,
                    "sem_informacao": sem_informacao,
                    "denominador": denominador,
                    "percentual": (
                        round(100 * com / denominador, 1) if denominador else None
                    ),
                }
            )
        alertas = []
        if indisponiveis:
            alertas.append(
                "Item(ns) ainda não trazido(s) pela base que "
                "respondeu, indisponível(is) declarado(s) e nunca "
                "zero: " + ", ".join(indisponiveis) + ". Atualize a "
                "base completa ou apague o cache da base leve para "
                "baixar o asset mais recente."
            )
        if not total:
            alertas.append(
                "Nenhuma escola em atividade neste município e recorte no "
                f"Censo de {ano} da base local."
            )
        return {
            "municipio": _bloco_municipio(municipio),
            "ano_censo": ano,
            "filtro": {"situacao": "em_atividade", "rede": rede_ok},
            "total_escolas_em_atividade": total,
            "itens": itens,
            "alertas": alertas,
            "fonte": montar_fonte(
                ano_censo=ano,
                amostra=total,
                metodo=(
                    "Percentual sobre as escolas em atividade com o campo "
                    "preenchido (denominador declarado em cada item); "
                    "campo vazio é sem informação, nunca ausência do item."
                ),
            ),
        }

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


# ---------------------------------------------------------------- raio-x


def raio_x_educacao_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    ano_censo: int = 0,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Raio-x combinado da educação do município, numa resposta só.

    Junta, sem recalcular por outro caminho, as seções das ferramentas
    do MVP: rede de escolas em atividade por rede e etapa, matrículas,
    docentes e turmas; IDEB por etapa e rede com cobertura de escolas;
    taxas de rendimento (aprovação, reprovação e abandono) por etapa e
    rede; e infraestrutura com denominador explícito. Falha numa seção não
    derruba as outras: a seção vem com o erro declarado e a resposta
    sai parcial, com o motivo. Sem ranking, faltante nunca vira zero e
    os anos do Censo e do IDEB vão declarados lado a lado, porque nem
    sempre coincidem.
    """
    caminho, erro_resolucao = _resolver_ou_erro(caminho_base)
    if erro_resolucao is not None:
        return erro_resolucao
    escolas = escolas_da_cidade(
        cidade, uf, codigo_ibge, limite=LIMITE_MAXIMO,
        ano_censo=ano_censo, caminho_base=caminho,
    )
    ideb = ideb_da_cidade(cidade, uf, codigo_ibge, caminho_base=caminho)
    rendimento = rendimento_escolar_cidade(
        cidade, uf, codigo_ibge, caminho_base=caminho
    )
    infraestrutura = infraestrutura_escolar(
        cidade, uf, codigo_ibge, ano_censo=ano_censo, caminho_base=caminho
    )
    secoes = {
        "rede_escolar": escolas,
        "ideb": ideb,
        "rendimento_escolar": rendimento,
        "infraestrutura": infraestrutura,
    }
    falhas = {
        nome: secao["erro"]
        for nome, secao in secoes.items()
        if "erro" in secao
    }
    if len(falhas) == len(secoes):
        # Sem base (ou município inválido), o erro é um só, com instrução.
        return escolas

    municipio = next(
        (secao["municipio"] for secao in secoes.values() if "municipio" in secao),
        None,
    )
    ano_censo_ok = escolas.get("ano_censo") or infraestrutura.get("ano_censo")
    ano_ideb = ideb.get("fonte", {}).get("ano_ideb")
    ano_rendimento = rendimento.get("ano_rendimento")

    if "erro" in escolas:
        rede_escolar: dict[str, Any] = {"erro": escolas["erro"]}
    else:
        resumo = escolas["resumo"]
        matriculas = resumo["matriculas_total"]
        turmas = resumo["turmas_total"]
        docentes = resumo["docentes_total"]

        def razao(numerador: int | None, denominador: int | None) -> float | None:
            if numerador is None or not denominador:
                return None
            return round(numerador / denominador, 2)

        rede_escolar = {
            "total_escolas_em_atividade": escolas["total_escolas"],
            "por_rede": resumo["por_rede"],
            "por_etapa": resumo["por_etapa"],
            "matriculas_total": matriculas,
            "docentes_total": docentes,
            "turmas_total": turmas,
            "escolas_sem_matriculas_declaradas": resumo[
                "escolas_sem_matriculas_declaradas"
            ],
            "escolas_sem_docentes_declarados": resumo[
                "escolas_sem_docentes_declarados"
            ],
            "escolas_sem_turmas_declaradas": resumo[
                "escolas_sem_turmas_declaradas"
            ],
            "alunos_por_turma": razao(matriculas, turmas),
            "alunos_por_docente": razao(matriculas, docentes),
            "razoes_metodo": (
                "matrículas declaradas divididas pelas turmas/docentes "
                "declarados das escolas em atividade; docente que trabalha "
                "em duas escolas conta nas duas, então alunos por docente "
                "é razão da rede declarada, não tamanho de sala"
            ),
        }

    if "erro" in ideb:
        secao_ideb: dict[str, Any] = {"erro": ideb["erro"]}
    else:
        secao_ideb = {
            "series": ideb["series"],
            "cobertura_escolas": ideb["cobertura_escolas"],
        }

    if "erro" in rendimento:
        secao_rendimento: dict[str, Any] = {"erro": rendimento["erro"]}
        if rendimento.get("instrucao"):
            secao_rendimento["instrucao"] = rendimento["instrucao"]
    else:
        secao_rendimento = {
            "ano_rendimento": rendimento["ano_rendimento"],
            "denominador": rendimento["denominador"],
            "taxas": rendimento["taxas"],
        }

    if "erro" in infraestrutura:
        secao_infra: dict[str, Any] = {"erro": infraestrutura["erro"]}
    else:
        secao_infra = {
            "total_escolas_em_atividade": infraestrutura[
                "total_escolas_em_atividade"
            ],
            "itens": infraestrutura["itens"],
        }

    alertas: list[str] = []
    for secao in secoes.values():
        for alerta in secao.get("alertas", []):
            # O truncamento da lista de escolas não é parcialidade do
            # raio-x: o resumo é calculado sobre todas as escolas e a
            # lista individual não entra nesta resposta.
            if "Lista truncada" in alerta:
                continue
            if alerta not in alertas:
                alertas.append(alerta)
    anos_lado_a_lado = [
        (rotulo, ano)
        for rotulo, ano in (
            ("Censo", ano_censo_ok),
            ("IDEB", ano_ideb),
            ("taxas de rendimento", ano_rendimento),
        )
        if ano
    ]
    if len({ano for _, ano in anos_lado_a_lado}) > 1:
        descricao = ", ".join(
            f"{rotulo} de {ano}" for rotulo, ano in anos_lado_a_lado
        )
        alertas.append(
            f"Anos diferentes lado a lado: {descricao}; não trate os "
            "anos como foto do mesmo ano."
        )

    resposta: dict[str, Any] = {
        "municipio": municipio,
        "ano_censo": ano_censo_ok,
        "ano_ideb": ano_ideb,
        "ano_rendimento": ano_rendimento,
        "rede_escolar": rede_escolar,
        "ideb": secao_ideb,
        "rendimento_escolar": secao_rendimento,
        "infraestrutura": secao_infra,
        "alertas": alertas,
        "fonte": montar_fonte(
            ano_censo=ano_censo_ok,
            ano_ideb=ano_ideb,
            ano_rendimento=ano_rendimento,
            amostra=escolas.get("total_escolas"),
            base=_base_da_fonte(escolas) or _base_da_fonte(ideb),
            metodo=(
                "Combinação das seções de escolas_da_cidade, ideb_da_cidade, "
                "rendimento_escolar_cidade e infraestrutura_escolar sobre a "
                "mesma base local: escolas em atividade por rede e etapa "
                "(etapa derivada de matrículas declaradas), IDEB por etapa "
                "e rede com cobertura de escolas com IDEB divulgado, taxas "
                "de aprovação, reprovação e abandono por etapa e rede com "
                "o denominador declarado e infraestrutura com denominador "
                "explícito. Sem ranking de qualidade; faltante é dito como "
                "faltante, nunca zero."
            ),
        ),
    }
    if falhas:
        resposta["parcial"] = True
        resposta["parcial_motivos"] = [
            f"seção {nome} indisponível: {erro}"
            for nome, erro in falhas.items()
        ]
    return resposta


# ---------------------------------------------------------------- comparar cidades


def _resolver_cidade_comparacao(entrada: str) -> Municipio:
    """Uma entrada da lista: código IBGE, "Nome/UF" ou só o nome."""
    texto = str(entrada or "").strip()
    if not texto:
        raise _ErroConsulta(
            "Cidade vazia na lista; informe código IBGE ou \"Nome/UF\"."
        )
    if re.fullmatch(r"\d{7}", re.sub(r"\D", "", texto)) and not re.search(
        r"[A-Za-zÀ-ÿ]", texto
    ):
        return _resolver_municipio("", "", texto)
    if "/" in texto:
        nome, _, uf = texto.rpartition("/")
        return _resolver_municipio(nome.strip(), uf.strip(), "")
    return _resolver_municipio(texto, "", "")


def comparar_educacao_cidades(
    cidades: list[str] | str,
    ano_censo: int = 0,
    ano_ideb: int = 0,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Compara a educação de duas ou mais cidades, sem ranking.

    Mesmo ano de Censo e mesmo ano de IDEB para todas, na ordem
    informada: escolas em atividade por rede e etapa, matrículas,
    docentes e turmas (com o porte declarado), IDEB por etapa e rede
    com cobertura de escolas e infraestrutura com denominador. A
    diferença contra a primeira cidade só sai quando o recorte é o
    mesmo e os dois lados têm o valor; faltante, denominador zero ou
    ano sem divulgação recusam a diferença, sem campo de diferença e
    com o motivo declarado — os valores absolutos de cada cidade
    continuam na resposta, com o ano declarado.
    """
    if isinstance(cidades, str):
        entradas = [parte.strip() for parte in cidades.split(",") if parte.strip()]
    else:
        entradas = [str(parte).strip() for parte in (cidades or [])]
    try:
        if not 2 <= len(entradas) <= 5:
            raise _ErroConsulta(
                "Informe de 2 a 5 cidades para comparar (código IBGE ou "
                "\"Nome/UF\"), na ordem em que devem aparecer."
            )
        municipios = [_resolver_cidade_comparacao(entrada) for entrada in entradas]
        codigos = [municipio.codigo_ibge for municipio in municipios]
        if len(set(codigos)) != len(codigos):
            raise _ErroConsulta(
                "Cidade repetida na lista; cada cidade entra uma vez só."
            )
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}

    caminho, erro_resolucao = _resolver_ou_erro(caminho_base)
    if erro_resolucao is not None:
        return erro_resolucao
    raios = [
        raio_x_educacao_cidade(
            codigo_ibge=municipio.codigo_ibge,
            ano_censo=ano_censo,
            caminho_base=caminho,
        )
        for municipio in municipios
    ]
    falhas = {
        municipios[indice].nome: raio["erro"]
        for indice, raio in enumerate(raios)
        if "erro" in raio
    }
    if len(falhas) == len(raios):
        # Sem base (ou ano fora da base), o erro é um só, com instrução.
        return raios[0]

    ano_censo_ok = next(
        (raio["ano_censo"] for raio in raios if raio.get("ano_censo")), None
    )
    ano_ideb_base = next(
        (raio["ano_ideb"] for raio in raios if raio.get("ano_ideb")), None
    )
    ano_ideb_ok = ano_ideb or ano_ideb_base

    resumo_por_cidade: list[dict[str, Any]] = []
    rede_por_cidade: list[dict[str, Any]] = []
    ideb_por_cidade: list[dict[str, Any]] = []
    infraestrutura_por_cidade: list[dict[str, Any]] = []
    alertas: list[str] = [
        "Comparação sem ranking: as cidades aparecem na ordem informada "
        "e nenhum indicador ordena cidade por qualidade. IDEB reflete "
        "contexto socioeconômico e participação, não só a rede."
    ]
    motivos_recusa: list[str] = []

    for municipio, raio in zip(municipios, raios):
        rotulo = f"{municipio.nome}/{municipio.uf}"
        base_linha = {
            "cidade": municipio.nome,
            "uf": municipio.uf,
            "codigo_ibge": municipio.codigo_ibge,
        }
        if "erro" in raio:
            resumo_por_cidade.append(
                {**base_linha, "ano_censo": ano_censo_ok, "erro": raio["erro"]}
            )
            motivos_recusa.append(
                f"{rotulo}: seção indisponível ({raio['erro']}); nenhuma "
                "diferença calculada para esta cidade"
            )
            continue
        rede = raio.get("rede_escolar") or {}
        resumo_por_cidade.append(
            {
                **base_linha,
                "ano_censo": raio.get("ano_censo"),
                "total_escolas_em_atividade": rede.get(
                    "total_escolas_em_atividade"
                ),
                "matriculas_total": rede.get("matriculas_total"),
                "docentes_total": rede.get("docentes_total"),
                "turmas_total": rede.get("turmas_total"),
                "alunos_por_turma": rede.get("alunos_por_turma"),
                "alunos_por_docente": rede.get("alunos_por_docente"),
                "escolas_sem_matriculas_declaradas": rede.get(
                    "escolas_sem_matriculas_declaradas"
                ),
                "escolas_sem_docentes_declarados": rede.get(
                    "escolas_sem_docentes_declarados"
                ),
                "escolas_sem_turmas_declaradas": rede.get(
                    "escolas_sem_turmas_declaradas"
                ),
            }
        )
        for chave_rede, escolas in (rede.get("por_rede") or {}).items():
            rede_por_cidade.append(
                {
                    **base_linha,
                    "dimensao": "rede",
                    "chave": chave_rede,
                    "rotulo": chave_rede,
                    "escolas": escolas,
                    "matriculas": None,
                }
            )
        for chave_etapa, dados in (rede.get("por_etapa") or {}).items():
            rede_por_cidade.append(
                {
                    **base_linha,
                    "dimensao": "etapa",
                    "chave": chave_etapa,
                    "rotulo": dados.get("rotulo"),
                    "escolas": dados.get("escolas"),
                    "matriculas": dados.get("matriculas"),
                }
            )
        cobertura = {
            item["etapa"]: item
            for item in (raio.get("ideb") or {}).get("cobertura_escolas") or []
        }
        for serie in (raio.get("ideb") or {}).get("series") or []:
            ponto = next(
                (p for p in serie["serie"] if p["ano"] == ano_ideb_ok), None
            )
            cob = cobertura.get(serie["etapa"]) if ano_ideb_ok == ano_ideb_base else None
            ideb_por_cidade.append(
                {
                    **base_linha,
                    "etapa": serie["etapa"],
                    "rotulo": serie["rotulo"],
                    "rede": serie["rede"],
                    "ano_ideb": ano_ideb_ok,
                    "ideb": ponto["ideb"] if ponto else None,
                    "variacao_ultimo_ciclo": (
                        serie["variacao_ultimo_ciclo"]
                        if ano_ideb_ok == ano_ideb_base
                        else None
                    ),
                    "escolas_no_arquivo": cob["escolas_no_arquivo"] if cob else None,
                    "escolas_com_ideb_divulgado": (
                        cob["escolas_com_ideb_divulgado"] if cob else None
                    ),
                    "escolas_sem_ideb_divulgado": (
                        cob["escolas_sem_ideb_divulgado"] if cob else None
                    ),
                }
            )
        for item in (raio.get("infraestrutura") or {}).get("itens") or []:
            infraestrutura_por_cidade.append(
                {
                    **base_linha,
                    "item": item["item"],
                    "rotulo": item["rotulo"],
                    "escolas_com": item["escolas_com"],
                    "escolas_sem": item["escolas_sem"],
                    "sem_informacao": item["sem_informacao"],
                    "denominador": item["denominador"],
                    "percentual": item["percentual"],
                }
            )
        for alerta in raio.get("alertas") or []:
            if alerta not in alertas and "não ordene" not in alerta:
                alertas.append(f"{rotulo}: {alerta}")

    # Porte declarado: cidade muito maior não é cidade melhor, e número
    # absoluto lado a lado sem porte engana.
    portes = [
        linha["matriculas_total"]
        for linha in resumo_por_cidade
        if linha.get("matriculas_total")
    ]
    if len(portes) >= 2 and max(portes) >= 10 * min(portes):
        alertas.append(
            "Porte muito diferente entre as cidades (matrículas declaradas "
            f"de {min(portes)} a {max(portes)}): leia razões e percentuais "
            "com o porte ao lado, não só os números absolutos."
        )
    if ano_censo_ok and ano_ideb_ok and ano_censo_ok != ano_ideb_ok:
        alertas.append(
            f"Anos diferentes lado a lado: Censo de {ano_censo_ok} e IDEB "
            f"de {ano_ideb_ok}, os mesmos para todas as cidades; não trate "
            "os dois como foto do mesmo ano."
        )

    # Diferenças contra a primeira cidade, só quando comparável.
    diferencas: list[dict[str, Any]] = []
    base_resumo = resumo_por_cidade[0]
    rotulo_base = f"{base_resumo['cidade']}/{base_resumo['uf']}"
    indicadores = (
        "total_escolas_em_atividade",
        "matriculas_total",
        "docentes_total",
        "turmas_total",
        "alunos_por_turma",
        "alunos_por_docente",
    )
    for linha in resumo_por_cidade[1:]:
        rotulo = f"{linha['cidade']}/{linha['uf']}"
        for indicador in indicadores:
            valor_base, valor = base_resumo.get(indicador), linha.get(indicador)
            registro: dict[str, Any] = {
                "cidade": linha["cidade"],
                "uf": linha["uf"],
                "codigo_ibge": linha["codigo_ibge"],
                "base": rotulo_base,
                "indicador": indicador,
                "valor_base": valor_base,
                "valor": valor,
            }
            if valor_base is None or valor is None:
                registro["comparavel"] = False
                registro["motivo_recusa"] = (
                    "valor faltante em pelo menos uma das cidades; faltante "
                    "nunca vira zero"
                )
                motivos_recusa.append(
                    f"{indicador} de {rotulo} contra {rotulo_base}: "
                    + registro["motivo_recusa"]
                )
            else:
                registro["comparavel"] = True
                registro["diferenca"] = round(valor - valor_base, 2)
                registro["diferenca_percentual"] = (
                    round(100 * (valor - valor_base) / valor_base, 1)
                    if valor_base
                    else None
                )
                if not valor_base:
                    registro["motivo_sem_percentual"] = (
                        "base zero: diferença absoluta sai, percentual não"
                    )
            diferencas.append(registro)

    def _chave_ideb(linha: dict[str, Any]) -> tuple[str, str]:
        return (linha["etapa"], linha["rede"])

    ideb_base = {
        _chave_ideb(linha): linha
        for linha in ideb_por_cidade
        if linha["codigo_ibge"] == base_resumo["codigo_ibge"]
    }
    for linha in ideb_por_cidade:
        if linha["codigo_ibge"] == base_resumo["codigo_ibge"]:
            continue
        rotulo = f"{linha['cidade']}/{linha['uf']}"
        correspondente = ideb_base.get(_chave_ideb(linha))
        registro = {
            "cidade": linha["cidade"],
            "uf": linha["uf"],
            "codigo_ibge": linha["codigo_ibge"],
            "base": rotulo_base,
            "indicador": f"ideb_{linha['etapa']}_{linha['rede']}",
            "ano_ideb": ano_ideb_ok,
            "valor_base": correspondente["ideb"] if correspondente else None,
            "valor": linha["ideb"],
        }
        if registro["valor_base"] is None or registro["valor"] is None:
            registro["comparavel"] = False
            registro["motivo_recusa"] = (
                f"IDEB de {ano_ideb_ok} não divulgado para esta etapa/rede "
                "em pelo menos uma das cidades; ausência não é zero"
            )
            motivos_recusa.append(
                f"{registro['indicador']} de {rotulo} contra {rotulo_base}: "
                + registro["motivo_recusa"]
            )
        else:
            registro["comparavel"] = True
            registro["diferenca_pontos"] = round(
                registro["valor"] - registro["valor_base"], 2
            )
        diferencas.append(registro)

    infra_base = {
        linha["item"]: linha
        for linha in infraestrutura_por_cidade
        if linha["codigo_ibge"] == base_resumo["codigo_ibge"]
    }
    for linha in infraestrutura_por_cidade:
        if linha["codigo_ibge"] == base_resumo["codigo_ibge"]:
            continue
        rotulo = f"{linha['cidade']}/{linha['uf']}"
        correspondente = infra_base.get(linha["item"])
        registro = {
            "cidade": linha["cidade"],
            "uf": linha["uf"],
            "codigo_ibge": linha["codigo_ibge"],
            "base": rotulo_base,
            "indicador": f"infraestrutura_{linha['item']}_percentual",
            "valor_base": correspondente["percentual"] if correspondente else None,
            "valor": linha["percentual"],
            "denominador_base": (
                correspondente["denominador"] if correspondente else None
            ),
            "denominador": linha["denominador"],
        }
        if registro["valor_base"] is None or registro["valor"] is None:
            registro["comparavel"] = False
            registro["motivo_recusa"] = (
                "percentual sem denominador em pelo menos uma das cidades "
                "(campo sem informação em todas as escolas do recorte)"
            )
            motivos_recusa.append(
                f"{registro['indicador']} de {rotulo} contra {rotulo_base}: "
                + registro["motivo_recusa"]
            )
        else:
            registro["comparavel"] = True
            registro["diferenca_pontos_percentuais"] = round(
                registro["valor"] - registro["valor_base"], 1
            )
        diferencas.append(registro)

    resposta: dict[str, Any] = {
        "municipios": [_bloco_municipio(municipio) for municipio in municipios],
        "ano_censo": ano_censo_ok,
        "ano_ideb": ano_ideb_ok,
        "resumo_por_cidade": resumo_por_cidade,
        "rede_por_cidade": rede_por_cidade,
        "ideb_por_cidade": ideb_por_cidade,
        "infraestrutura_por_cidade": infraestrutura_por_cidade,
        "diferencas_vs_base": diferencas,
        "comparabilidade": {
            "mesmo_ano_censo": True,
            "mesmo_ano_ideb": True,
            "ordem": "ordem informada, sem ranking",
            "motivos_recusa": motivos_recusa,
        },
        "alertas": alertas,
        "cruzamento_sugerido": cruzamento_sugerido(municipios[0].codigo_ibge),
        "cruzamentos_sugeridos": [
            cruzamento_sugerido(municipio.codigo_ibge) for municipio in municipios
        ],
        "fonte": montar_fonte(
            ano_censo=ano_censo_ok,
            ano_ideb=ano_ideb_ok,
            base=next(
                (
                    base
                    for raio in raios
                    if (base := _base_da_fonte(raio)) is not None
                ),
                None,
            ),
            amostra=sum(
                linha.get("total_escolas_em_atividade") or 0
                for linha in resumo_por_cidade
            ),
            metodo=(
                "Raio-x de cada cidade sobre a mesma base local, mesmo ano "
                "de Censo e mesmo ano de IDEB para todas, na ordem "
                "informada e sem ranking: escolas em atividade por rede e "
                "etapa, matrículas, docentes e turmas com o porte "
                "declarado, IDEB por etapa e rede com cobertura de escolas "
                "e infraestrutura com denominador explícito. Diferença "
                "contra a primeira cidade só quando os dois lados têm o "
                "valor no mesmo recorte; faltante recusa a diferença, sem "
                "campo de diferença, e nunca vira zero."
            ),
        ),
    }
    if falhas:
        resposta["parcial"] = True
        resposta["parcial_motivos"] = [
            f"cidade {nome} indisponível: {erro}" for nome, erro in falhas.items()
        ]
    return resposta


# ---------------------------------------------------------------- pressão por vagas e caminho do aluno

# Itens básicos mostrados para o grupo de escolas mais pressionadas.
_ITENS_INFRA_BASICA = (
    "biblioteca",
    "laboratorio_informatica",
    "laboratorio_ciencias",
    "quadra_esportes",
    "internet",
    "banda_larga",
    "agua_potavel",
    "banheiro_acessivel",
)

# Duração regular de cada etapa, em anos, para a razão ajustada do
# caminho do aluno. Creche fica fora: a duração varia conforme a idade
# de entrada, então nenhuma razão ajustada é calculada a partir dela.
_DURACAO_ETAPA_ANOS = {
    "pre_escola": 2,
    "anos_iniciais": 5,
    "anos_finais": 4,
    "ensino_medio": 3,
}
_ETAPAS_FUNIL = ("creche", "pre_escola", "anos_iniciais", "anos_finais", "ensino_medio")
_TRANSICOES = (
    ("pre_escola", "anos_iniciais"),
    ("anos_iniciais", "anos_finais"),
    ("anos_finais", "ensino_medio"),
)


def _mediana(valores: list[float]) -> float | None:
    if not valores:
        return None
    ordenados = sorted(valores)
    meio = len(ordenados) // 2
    if len(ordenados) % 2:
        return float(ordenados[meio])
    return (ordenados[meio - 1] + ordenados[meio]) / 2


def _percentual(numerador: int | float, denominador: int | float) -> float | None:
    if not denominador:
        return None
    return round(100 * numerador / denominador, 1)


def _escolas_ativas(
    base: _Base, ano: int, codigo_ibge: str
) -> list[dict[str, Any]]:
    return [
        dict(linha)
        for linha in base.conexao.execute(
            "SELECT * FROM escolas WHERE ano_censo = ? AND codigo_ibge = ? "
            "AND situacao = 'em_atividade' ORDER BY nome, codigo_inep",
            (ano, codigo_ibge),
        )
    ]


def _grupos_de_rede(
    escolas: list[dict[str, Any]], rede_ok: str | None, *, com_total: bool
) -> list[tuple[str, list[dict[str, Any]]]]:
    """Grupos (total e/ou redes) na ordem neutra declarada, sem ranking."""
    grupos: list[tuple[str, list[dict[str, Any]]]] = []
    if com_total:
        grupos.append(("total", escolas))
    if rede_ok == "publica":
        grupos.append(
            (
                "publica",
                [
                    escola
                    for escola in escolas
                    if escola.get("rede") in ("federal", "estadual", "municipal")
                ],
            )
        )
    elif rede_ok:
        grupos.append(
            (rede_ok, [e for e in escolas if e.get("rede") == rede_ok])
        )
    else:
        for rede in REDES:
            do_grupo = [e for e in escolas if e.get("rede") == rede]
            if do_grupo:
                grupos.append((rede, do_grupo))
    return grupos


def _razao_pareada(
    escolas: list[dict[str, Any]], campo_denominador: str
) -> dict[str, Any]:
    """Matrículas por turma/docente só com os dois lados declarados.

    Numerador e denominador somam as mesmas escolas (as que declararam
    matrículas totais e turmas/docentes maiores que zero); escola sem um
    dos lados fica fora do cálculo e é contada, nunca vira zero.
    """
    no_calculo = [
        escola
        for escola in escolas
        if escola.get("matriculas_total") is not None
        and (escola.get(campo_denominador) or 0) > 0
    ]
    matriculas = sum(e["matriculas_total"] for e in no_calculo)
    denominador = sum(e[campo_denominador] for e in no_calculo)
    return {
        "razao": round(matriculas / denominador, 2) if denominador else None,
        "matriculas_no_calculo": matriculas if no_calculo else None,
        "denominador": denominador if no_calculo else None,
        "escolas_no_calculo": len(no_calculo),
        "escolas_fora_do_calculo": len(escolas) - len(no_calculo),
    }


def _resumo_pressao(
    rede: str,
    escolas: list[dict[str, Any]],
    mediana_cidade: float | None,
) -> dict[str, Any]:
    """Pressão de um grupo de escolas: tamanho, razões e concentração."""
    tamanhos = [
        e["matriculas_total"] for e in escolas if e.get("matriculas_total") is not None
    ]
    matriculas_total = sum(tamanhos) if tamanhos else None
    mediana = _mediana([float(tamanho) for tamanho in tamanhos])
    acima = (
        sum(1 for tamanho in tamanhos if tamanho > mediana_cidade)
        if mediana_cidade is not None
        else 0
    )
    # Concentração: quanto das matrículas declaradas está no décimo de
    # escolas maiores do grupo (pelo menos uma escola).
    if tamanhos:
        maiores = sorted(tamanhos, reverse=True)
        quantidade_decil = max(1, -(-len(maiores) // 10))
        matriculas_decil = sum(maiores[:quantidade_decil])
    else:
        quantidade_decil = 0
        matriculas_decil = None
    resumo: dict[str, Any] = {
        "rede": rede,
        "escolas_em_atividade": len(escolas),
        "escolas_com_matriculas_declaradas": len(tamanhos),
        "escolas_sem_matriculas_declaradas": len(escolas) - len(tamanhos),
        "matriculas_total_declaradas": matriculas_total,
        "tamanho_medio_escola": (
            round(matriculas_total / len(tamanhos), 1)
            if matriculas_total is not None and tamanhos
            else None
        ),
        "tamanho_mediano_escola": (
            round(mediana, 1) if mediana is not None else None
        ),
        "escolas_acima_da_mediana_da_cidade": acima,
        "denominador_acima_da_mediana": len(tamanhos),
        "percentual_acima_da_mediana_da_cidade": _percentual(acima, len(tamanhos)),
        "sem_informacao_acima_da_mediana": len(escolas) - len(tamanhos),
        "concentracao_decil_superior": {
            "escolas_no_decil": quantidade_decil,
            "matriculas_nas_escolas_do_decil": matriculas_decil,
            "denominador_matriculas_declaradas": matriculas_total,
            "percentual_das_matriculas": (
                _percentual(matriculas_decil, matriculas_total)
                if matriculas_decil is not None and matriculas_total
                else None
            ),
            "metodo": (
                "décimo de escolas maiores do grupo (pelo menos uma), "
                "sobre as matrículas totais declaradas do grupo"
            ),
        },
    }
    for campo, rotulo in (("turmas", "turma"), ("docentes", "docente")):
        calculo = _razao_pareada(escolas, campo)
        if calculo["razao"] is None:
            resumo[f"motivo_sem_alunos_por_{rotulo}"] = (
                f"nenhuma escola do grupo declarou matrículas totais e "
                f"{campo} maiores que zero no Censo; razão não calculada "
                "e campo omitido, nunca zero"
            )
        else:
            resumo[f"alunos_por_{rotulo}"] = calculo["razao"]
        resumo[f"matriculas_no_calculo_{campo}"] = calculo["matriculas_no_calculo"]
        resumo[f"{campo}_no_calculo"] = calculo["denominador"]
        resumo[f"escolas_no_calculo_{campo}"] = calculo["escolas_no_calculo"]
        resumo[f"escolas_fora_do_calculo_{campo}"] = calculo[
            "escolas_fora_do_calculo"
        ]
    return resumo


def _itens_infraestrutura(escolas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Itens básicos com denominador explícito e sem-informação contada."""
    itens = []
    for item in _ITENS_INFRA_BASICA:
        coluna = f"infra_{item}"
        com = sum(1 for e in escolas if e.get(coluna) == 1)
        sem = sum(1 for e in escolas if e.get(coluna) == 0)
        sem_informacao = len(escolas) - com - sem
        denominador = com + sem
        itens.append(
            {
                "item": item,
                "rotulo": ROTULOS_INFRAESTRUTURA[item],
                "escolas_com": com,
                "escolas_sem": sem,
                "sem_informacao": sem_informacao,
                "denominador": denominador,
                "percentual": _percentual(com, denominador),
            }
        )
    return itens


def pressao_por_vagas_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    etapa: str = "",
    ano_censo: int = 0,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Onde a rede escolar da cidade está mais pressionada, sem prometer vaga.

    Por rede e etapa, no mesmo ano do Censo: alunos por turma e por
    docente (razão pareada, só escolas que declararam os dois lados),
    tamanho médio e mediano das escolas, percentual acima da mediana
    da cidade, concentração das matrículas no décimo de escolas
    maiores e infraestrutura básica do grupo de escolas acima da
    mediana de alunos por turma — todo percentual com denominador
    explícito e contagem de sem-informação. A fonte não traz turmas
    nem docentes por etapa, então a razão é da educação básica total
    da escola e a etapa aparece em matrículas e escolas que a
    oferecem; matrícula por turma não é vaga livre e não há fila de
    espera nem endereço/bairro na fonte. Ordem neutra por rede e
    etapa, nenhum ranking de qualidade e nenhuma escola nomeada.
    """
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
        etapa_ok = _resolver_etapa(etapa)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}

    def consultar(base: _Base) -> dict[str, Any]:
        base.exigir_completa(
            "A pressão por vagas",
            "mediana de tamanho, razão pareada alunos/turma e "
            "concentração das matrículas são distribuições entre "
            "escolas, que o agregado por município não guarda",
        )
        ano = base.ano_censo(ano_censo)
        anos = base.anos_censo()
        escolas = _escolas_ativas(base, ano, municipio.codigo_ibge)
        tamanhos_cidade = [
            float(e["matriculas_total"])
            for e in escolas
            if e.get("matriculas_total") is not None
        ]
        mediana_cidade = _mediana(tamanhos_cidade)
        resumo_cidade = _resumo_pressao("total", escolas, mediana_cidade)
        grupos = _grupos_de_rede(escolas, rede_ok, com_total=False)
        por_rede = [
            _resumo_pressao(chave, do_grupo, mediana_cidade)
            for chave, do_grupo in grupos
        ]

        # Etapa × rede: matrículas da etapa e escolas que a oferecem.
        # Turmas/docentes por etapa não existem na fonte; nenhuma razão
        # por turma é inventada para a etapa.
        etapas = [etapa_ok] if etapa_ok else list(ETAPAS)
        por_etapa_e_rede: list[dict[str, Any]] = []
        for chave_etapa in etapas:
            rotulo, campo = ETAPAS[chave_etapa]
            total_etapa = sum(
                e[campo] for e in escolas if e.get(campo) is not None
            )
            tem_total_etapa = any(e.get(campo) is not None for e in escolas)
            for chave_rede, do_grupo in [("total", escolas), *grupos]:
                oferecem = [e for e in do_grupo if (e.get(campo) or 0) > 0]
                sem_informacao = sum(
                    1 for e in do_grupo if e.get(campo) is None
                )
                matriculas_etapa = (
                    sum(e[campo] for e in oferecem) if oferecem else 0
                )
                por_etapa_e_rede.append(
                    {
                        "etapa": chave_etapa,
                        "rotulo": rotulo,
                        "rede": chave_rede,
                        "ano_censo": ano,
                        "escolas_que_oferecem": len(oferecem),
                        "escolas_em_atividade_na_rede": len(do_grupo),
                        "percentual_escolas_que_oferecem": _percentual(
                            len(oferecem), len(do_grupo)
                        ),
                        "denominador_escolas": len(do_grupo),
                        "sem_informacao_etapa": sem_informacao,
                        "matriculas_etapa": matriculas_etapa,
                        "matriculas_por_escola_que_oferece": (
                            round(matriculas_etapa / len(oferecem), 1)
                            if oferecem
                            else None
                        ),
                        "participacao_matriculas_etapa_cidade_percentual": (
                            _percentual(matriculas_etapa, total_etapa)
                            if tem_total_etapa
                            else None
                        ),
                        "denominador_matriculas_etapa_cidade": (
                            total_etapa if tem_total_etapa else None
                        ),
                    }
                )

        # Diferença de cada rede contra a cidade, só no mesmo ano e
        # recorte; sem razão de um dos lados, a diferença é recusada,
        # sem campo de diferença e com o motivo.
        diferencas: list[dict[str, Any]] = []
        for linha in por_rede:
            for indicador in ("alunos_por_turma", "alunos_por_docente"):
                registro: dict[str, Any] = {
                    "rede": linha["rede"],
                    "base": "cidade (todas as redes)",
                    "indicador": indicador,
                    "ano_censo": ano,
                    "recorte": "escolas em atividade, educação básica total",
                    "valor_rede": linha.get(indicador),
                    "valor_cidade": resumo_cidade.get(indicador),
                }
                if linha.get(indicador) is None or resumo_cidade.get(
                    indicador
                ) is None:
                    registro["comparavel"] = False
                    registro["motivo_recusa"] = (
                        "razão sem denominador declarado em pelo menos um "
                        "dos lados no mesmo ano e recorte; diferença não "
                        "calculada e campo de diferença omitido"
                    )
                else:
                    registro["comparavel"] = True
                    registro["diferenca"] = round(
                        linha[indicador] - resumo_cidade[indicador], 2
                    )
                diferencas.append(registro)

        # Grupo mais pressionado: quartil superior de alunos por
        # turma da cidade (acima do percentil 75). Grupo agregado,
        # sem nomear escola.
        razoes_escola = []
        for escola in escolas:
            if escola.get("matriculas_total") is not None and (
                escola.get("turmas") or 0
            ) > 0:
                razoes_escola.append(
                    (escola, escola["matriculas_total"] / escola["turmas"])
                )
        razoes_ordenadas = sorted(razao for _, razao in razoes_escola)
        mediana_razao = _mediana(razoes_ordenadas)
        percentil_75 = (
            razoes_ordenadas[max(0, -(-3 * len(razoes_ordenadas) // 4) - 1)]
            if razoes_ordenadas
            else None
        )
        grupo_pressionado = [
            escola
            for escola, razao in razoes_escola
            if percentil_75 is not None and razao > percentil_75
        ]
        infra_grupo: dict[str, Any] = {
            "definicao": (
                "escolas em atividade no quartil superior de alunos "
                "por turma da cidade (acima do percentil 75), no mesmo "
                "ano do Censo; grupo agregado, nenhuma escola nomeada "
                "nem ordenada"
            ),
            "mediana_alunos_por_turma_cidade": (
                round(mediana_razao, 2) if mediana_razao is not None else None
            ),
            "percentil_75_alunos_por_turma_cidade": (
                round(percentil_75, 2) if percentil_75 is not None else None
            ),
            "escolas_no_grupo": len(grupo_pressionado),
            "escolas_com_razao_calculavel": len(razoes_escola),
            "escolas_sem_razao_calculavel": len(escolas) - len(razoes_escola),
            "itens": _itens_infraestrutura(grupo_pressionado),
        }
        if not grupo_pressionado:
            infra_grupo["motivo_grupo_vazio"] = (
                "nenhuma escola acima do percentil 75 de alunos por turma "
                "(ou razão não calculável na cidade); itens com "
                "denominador zero, nunca percentual inventado"
            )

        # Evolução entre anos do Censo acumulados na base, mesmo
        # recorte de rede; com um ano só, a ausência é declarada.
        if len(anos) > 1:
            serie = []
            for ano_serie in anos:
                escolas_ano = _escolas_ativas(
                    base, ano_serie, municipio.codigo_ibge
                )
                grupos_ano = _grupos_de_rede(
                    escolas_ano, rede_ok, com_total=True
                )
                # Com filtro de rede, a série é da rede; sem filtro, da
                # cidade. O recorte vai declarado na resposta.
                chave_serie, escolas_serie = (
                    grupos_ano[-1] if rede_ok else grupos_ano[0]
                )
                tamanhos_ano = [
                    float(e["matriculas_total"])
                    for e in escolas_ano
                    if e.get("matriculas_total") is not None
                ]
                linha_serie = _resumo_pressao(
                    chave_serie, escolas_serie, _mediana(tamanhos_ano)
                )
                linha_serie["ano_censo"] = ano_serie
                serie.append(linha_serie)
            evolucao: dict[str, Any] = {
                "disponivel": True,
                "recorte": (
                    f"rede {rede_ok}" if rede_ok else "cidade (todas as redes)"
                ),
                "serie": serie,
            }
        else:
            evolucao = {
                "disponivel": False,
                "motivo": (
                    f"a base local só tem o Censo de {ano} acumulado; "
                    "evolução entre anos exige mais de um ano na base e "
                    "não é estimada a partir de um ano só"
                ),
                "serie": [],
            }

        alertas = [
            "Matrícula por turma não equivale a vaga livre: a fonte não "
            "informa fila de espera, vaga aberta nem endereço/bairro "
            "das escolas, e dado anual não descreve o ano corrente.",
            "Turmas e docentes na fonte são totais da educação básica "
            "da escola, não por etapa: alunos por turma/docente é razão "
            "da escola inteira, e a etapa aparece em matrículas e "
            "escolas que a oferecem, sem razão por etapa inventada.",
            "Docente que trabalha em duas escolas conta nas duas; "
            "alunos por docente é razão da rede declarada, não tamanho "
            "de sala. Pressão não é qualidade: nenhum ranking de "
            "escolas, redes ou cidades sai desta consulta.",
        ]
        if etapa_ok:
            alertas.append(
                f"Filtro de etapa ({etapa_ok}) estreita só a tabela por "
                "etapa e rede; resumo da cidade e por rede seguem na "
                "educação básica total, porque turmas/docentes não são "
                "por etapa na fonte."
            )
        if not escolas:
            alertas.append(
                "Nenhuma escola em atividade neste município no Censo "
                f"de {ano} da base local; ausência não é zero."
            )
        return {
            "municipio": _bloco_municipio(municipio),
            "ano_censo": ano,
            "anos_disponiveis": anos,
            "filtro": {
                "situacao": "em_atividade",
                "rede": rede_ok,
                "etapa": etapa_ok,
            },
            "total_escolas_em_atividade": len(escolas),
            "mediana_tamanho_escola_cidade": (
                round(mediana_cidade, 1) if mediana_cidade is not None else None
            ),
            "resumo_cidade": resumo_cidade,
            "por_rede": por_rede,
            "por_etapa_e_rede": por_etapa_e_rede,
            "diferencas_entre_redes": diferencas,
            "infraestrutura_grupo_mais_pressionado": infra_grupo,
            "evolucao_entre_anos": evolucao,
            "alertas": alertas,
            "cruzamento_sugerido": cruzamento_sugerido(municipio.codigo_ibge),
            "fonte": montar_fonte(
                ano_censo=ano,
                amostra=len(escolas),
                metodo=(
                    "Escolas em atividade do Censo Escolar, mesmo ano e "
                    "recorte em toda a resposta. Alunos por turma/docente "
                    "é razão pareada: matrículas totais divididas por "
                    "turmas/docentes somando só as escolas que declararam "
                    "os dois lados maiores que zero, com escolas fora do "
                    "cálculo contadas. Percentual acima da mediana usa "
                    "a mediana de tamanho das escolas da cidade e "
                    "denominador de escolas com matrículas declaradas; "
                    "concentração é o décimo de escolas maiores sobre "
                    "as matrículas declaradas. Campo vazio é sem "
                    "informação, fora do denominador e contado, nunca "
                    "zero. Ordem neutra por rede e etapa, sem ranking "
                    "de qualidade e sem promessa de vaga."
                ),
            ),
        }

    return _com_base(
        caminho_base if caminho_base is not None else _caminho_da_config(),
        consultar,
    )


def _funil_caminho(
    municipio: Municipio,
    rede_ok: str | None,
    ano_censo: int,
    caminho_base: Path | None,
) -> dict[str, Any]:
    """Funil de matrículas por etapa e rede, transições e mesmo porte."""

    def consultar(base: _Base) -> dict[str, Any]:
        base.exigir_completa(
            "O caminho do aluno",
            "continuidade na mesma escola/rede e a comparação com "
            "cidades do mesmo porte exigem a distribuição entre "
            "escolas, que o agregado por município não guarda",
        )
        ano = base.ano_censo(ano_censo)
        anos = base.anos_censo()
        escolas = _escolas_ativas(base, ano, municipio.codigo_ibge)
        grupos = _grupos_de_rede(escolas, rede_ok, com_total=True)

        def matriculas_etapa(
            do_grupo: list[dict[str, Any]], etapa: str
        ) -> tuple[int, list[dict[str, Any]], int]:
            campo = ETAPAS[etapa][1]
            oferecem = [e for e in do_grupo if (e.get(campo) or 0) > 0]
            sem_informacao = sum(1 for e in do_grupo if e.get(campo) is None)
            return sum(e[campo] for e in oferecem), oferecem, sem_informacao

        funil: list[dict[str, Any]] = []
        for etapa in _ETAPAS_FUNIL:
            rotulo, _campo = ETAPAS[etapa]
            total_etapa, _, _ = matriculas_etapa(escolas, etapa)
            for chave_rede, do_grupo in grupos:
                matriculas, oferecem, sem_informacao = matriculas_etapa(
                    do_grupo, etapa
                )
                funil.append(
                    {
                        "etapa": etapa,
                        "rotulo": rotulo,
                        "rede": chave_rede,
                        "ano_censo": ano,
                        "matriculas": matriculas,
                        "escolas_que_oferecem": len(oferecem),
                        "escolas_em_atividade_na_rede": len(do_grupo),
                        "percentual_escolas_que_oferecem": _percentual(
                            len(oferecem), len(do_grupo)
                        ),
                        "denominador_escolas": len(do_grupo),
                        "sem_informacao_etapa": sem_informacao,
                        "participacao_matriculas_etapa_cidade_percentual": (
                            _percentual(matriculas, total_etapa)
                        ),
                        "denominador_matriculas_etapa_cidade": total_etapa,
                        "duracao_regular_anos": _DURACAO_ETAPA_ANOS.get(etapa),
                    }
                )

        # Transições entre etapas consecutivas, por rede e no total:
        # razão bruta, razão ajustada pela duração regular e
        # continuidade na mesma escola e na mesma rede.
        transicoes: list[dict[str, Any]] = []
        for origem, destino in _TRANSICOES:
            total_destino, _, _ = matriculas_etapa(escolas, destino)
            for chave_rede, do_grupo in grupos:
                matriculas_origem, oferecem_origem, sem_origem = (
                    matriculas_etapa(do_grupo, origem)
                )
                matriculas_destino, oferecem_destino, sem_destino = (
                    matriculas_etapa(do_grupo, destino)
                )
                codigos_origem = {e["codigo_inep"] for e in oferecem_origem}
                codigos_destino = {e["codigo_inep"] for e in oferecem_destino}
                ambas = codigos_origem & codigos_destino
                registro: dict[str, Any] = {
                    "de_etapa": origem,
                    "para_etapa": destino,
                    "rede": chave_rede,
                    "ano_censo": ano,
                    "matriculas_origem": matriculas_origem,
                    "matriculas_destino": matriculas_destino,
                    "diferenca_matriculas": matriculas_destino
                    - matriculas_origem,
                    "duracao_origem_anos": _DURACAO_ETAPA_ANOS[origem],
                    "duracao_destino_anos": _DURACAO_ETAPA_ANOS[destino],
                    "escolas_oferecem_origem": len(oferecem_origem),
                    "escolas_oferecem_destino": len(oferecem_destino),
                    "escolas_oferecem_ambas": len(ambas),
                    "escolas_so_origem": len(codigos_origem - codigos_destino),
                    "escolas_so_destino": len(codigos_destino - codigos_origem),
                    "percentual_escolas_origem_com_destino": _percentual(
                        len(ambas), len(oferecem_origem)
                    ),
                    "denominador_escolas_origem": len(oferecem_origem),
                    "sem_informacao_origem": sem_origem,
                    "sem_informacao_destino": sem_destino,
                }
                if matriculas_origem > 0:
                    registro["razao_bruta_destino_origem"] = round(
                        matriculas_destino / matriculas_origem, 3
                    )
                    registro["razao_ajustada_duracao"] = round(
                        (matriculas_destino / _DURACAO_ETAPA_ANOS[destino])
                        / (matriculas_origem / _DURACAO_ETAPA_ANOS[origem]),
                        3,
                    )
                else:
                    registro["motivo_sem_razao"] = (
                        "matrículas de origem zero ou sem declaração "
                        "nesta rede e ano; razão não calculada e campos "
                        "de razão omitidos, nunca zero"
                    )
                if chave_rede != "total":
                    registro[
                        "participacao_rede_matriculas_destino_cidade_percentual"
                    ] = _percentual(matriculas_destino, total_destino)
                    registro["denominador_matriculas_destino_cidade"] = (
                        total_destino
                    )
                transicoes.append(registro)

        transicoes_total = [
            linha
            for linha in transicoes
            if linha["rede"] == "total" and "razao_ajustada_duracao" in linha
        ]
        if transicoes_total:
            menor = min(
                transicoes_total, key=lambda linha: linha["razao_ajustada_duracao"]
            )
            ponto_aperto: dict[str, Any] = {
                "de_etapa": menor["de_etapa"],
                "para_etapa": menor["para_etapa"],
                "razao_ajustada_duracao": menor["razao_ajustada_duracao"],
                "leitura": (
                    "transição de menor razão ajustada no total da "
                    "cidade neste ano; é onde a oferta mais encolhe em "
                    "termos de matrículas por ano de duração, não uma "
                    "coorte acompanhada nem promessa de vaga"
                ),
            }
        else:
            ponto_aperto = {
                "motivo": (
                    "nenhuma transição com razão calculável no total da "
                    "cidade neste ano; ponto de aperto não apontado"
                )
            }

        # Cidades do mesmo porte na base local: matrículas totais
        # declaradas entre metade e o dobro das da cidade, mesmo ano.
        # Seleção declarada, apresentação em ordem neutra por nome e
        # mediana das razões da faixa, sem ranking de qualidade.
        total_cidade = sum(
            e["matriculas_total"]
            for e in escolas
            if e.get("matriculas_total") is not None
        )
        tem_total_cidade = any(
            e.get("matriculas_total") is not None for e in escolas
        )
        mesmo_porte: dict[str, Any] = {
            "criterio": (
                "municípios da base local, no mesmo ano do Censo, com "
                "matrículas totais declaradas entre 0,5 e 2,0 vez as "
                "desta cidade; até 10 mais próximos em porte, "
                "apresentados em ordem neutra por nome/UF"
            ),
            "matriculas_total_cidade": total_cidade if tem_total_cidade else None,
            "ano_censo": ano,
        }
        if not tem_total_cidade or not total_cidade:
            mesmo_porte.update(
                {
                    "disponivel": False,
                    "motivo": (
                        "matrículas totais da cidade sem declaração "
                        "neste ano; faixa de porte não definida e "
                        "comparação não calculada"
                    ),
                    "total_cidades_na_faixa_na_base": 0,
                    "cidades": [],
                    "medianas_transicoes": [],
                }
            )
        else:
            linhas_municipios = base.conexao.execute(
                "SELECT codigo_ibge, municipio, uf, COUNT(*) AS escolas, "
                "SUM(matriculas_total) AS matriculas_total, "
                "SUM(matriculas_anos_iniciais) AS anos_iniciais, "
                "SUM(matriculas_anos_finais) AS anos_finais, "
                "SUM(matriculas_ensino_medio) AS ensino_medio "
                "FROM escolas WHERE ano_censo = ? "
                "AND situacao = 'em_atividade' "
                "GROUP BY codigo_ibge, municipio, uf",
                (ano,),
            ).fetchall()
            pares = []
            for linha in linhas_municipios:
                dados = dict(linha)
                if dados["codigo_ibge"] == municipio.codigo_ibge:
                    continue
                porte = dados["matriculas_total"]
                if not porte or not (0.5 * total_cidade <= porte <= 2.0 * total_cidade):
                    continue
                razoes: dict[str, float | None] = {}
                for origem, destino in (
                    ("anos_iniciais", "anos_finais"),
                    ("anos_finais", "ensino_medio"),
                ):
                    if dados[origem]:
                        razoes[f"{origem}_para_{destino}"] = round(
                            ((dados[destino] or 0) / _DURACAO_ETAPA_ANOS[destino])
                            / (dados[origem] / _DURACAO_ETAPA_ANOS[origem]),
                            3,
                        )
                    else:
                        razoes[f"{origem}_para_{destino}"] = None
                pares.append(
                    {
                        "nome": dados["municipio"],
                        "uf": dados["uf"],
                        "codigo_ibge": dados["codigo_ibge"],
                        "escolas_em_atividade": dados["escolas"],
                        "matriculas_total_declaradas": porte,
                        "razao_porte_vs_cidade": round(porte / total_cidade, 2),
                        "razoes_ajustadas": razoes,
                    }
                )
            medianas = []
            for origem, destino in (
                ("anos_iniciais", "anos_finais"),
                ("anos_finais", "ensino_medio"),
            ):
                chave = f"{origem}_para_{destino}"
                valores = [
                    par["razoes_ajustadas"][chave]
                    for par in pares
                    if par["razoes_ajustadas"][chave] is not None
                ]
                mediana = _mediana([float(valor) for valor in valores])
                cidade_transicao = next(
                    (
                        linha
                        for linha in transicoes
                        if linha["rede"] == "total"
                        and linha["de_etapa"] == origem
                        and linha["para_etapa"] == destino
                    ),
                    None,
                )
                razao_cidade = (
                    cidade_transicao.get("razao_ajustada_duracao")
                    if cidade_transicao
                    else None
                )
                registro_mediana: dict[str, Any] = {
                    "de_etapa": origem,
                    "para_etapa": destino,
                    "mediana_razao_ajustada_faixa": (
                        round(mediana, 3) if mediana is not None else None
                    ),
                    "cidades_no_calculo": len(valores),
                    "razao_ajustada_cidade": razao_cidade,
                }
                if mediana is None or razao_cidade is None:
                    registro_mediana["motivo_sem_diferenca"] = (
                        "mediana da faixa ou razão da cidade sem "
                        "denominador calculável; diferença não "
                        "calculada e campo omitido"
                    )
                else:
                    registro_mediana["diferenca_cidade_vs_mediana"] = round(
                        razao_cidade - mediana, 3
                    )
                medianas.append(registro_mediana)
            mostradas = sorted(
                pares,
                key=lambda par: abs(par["razao_porte_vs_cidade"] - 1),
            )[:10]
            mostradas.sort(key=lambda par: (par["nome"] or "", par["uf"] or ""))
            mesmo_porte.update(
                {
                    "disponivel": bool(pares),
                    "total_cidades_na_faixa_na_base": len(pares),
                    "cidades_mostradas": len(mostradas),
                    "cidades": mostradas,
                    "medianas_transicoes": medianas,
                }
            )
            if not pares:
                mesmo_porte["motivo"] = (
                    "nenhuma outra cidade na faixa de porte na base "
                    "local neste ano; base parcial pode não conter "
                    "pares, e nenhuma comparação é inventada"
                )

        return {
            "municipio": _bloco_municipio(municipio),
            "ano_censo": ano,
            "anos_disponiveis": anos,
            "filtro": {"situacao": "em_atividade", "rede": rede_ok},
            "total_escolas_em_atividade": len(escolas),
            "funil_por_etapa_e_rede": funil,
            "transicoes": transicoes,
            "ponto_de_maior_aperto": ponto_aperto,
            "comparacao_mesmo_porte": mesmo_porte,
        }

    return _com_base(caminho_base, consultar)


def caminho_do_aluno_cidade(
    cidade: str = "",
    uf: str = "",
    codigo_ibge: str = "",
    rede: str = "",
    ano_censo: int = 0,
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Onde a trajetória escolar aperta na cidade, sem prometer vaga.

    Funil de matrículas por etapa (creche, pré-escola, anos iniciais,
    anos finais e ensino médio) e rede, escolas que oferecem cada
    etapa, razão entre etapas consecutivas bruta e ajustada pela
    duração regular, continuidade na mesma escola e na mesma rede,
    IDEB e rendimento no ponto do aperto e comparação com cidades do
    mesmo porte na base local, sem ranking. Matrícula por etapa não é
    coorte acompanhada nem vaga livre: migração entre cidades e
    redes, repetência e distorção idade-série distorcem a razão, e
    isso vai declarado. Faltante nunca vira zero.
    """
    try:
        municipio = _resolver_municipio(cidade, uf, codigo_ibge)
        rede_ok = _resolver_rede(rede)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}
    caminho, erro_resolucao = _resolver_ou_erro(caminho_base)
    if erro_resolucao is not None:
        return erro_resolucao
    funil = _funil_caminho(municipio, rede_ok, ano_censo, caminho)
    if "erro" in funil:
        return funil

    ideb = ideb_da_cidade(
        codigo_ibge=municipio.codigo_ibge, caminho_base=caminho
    )
    rendimento = rendimento_escolar_cidade(
        codigo_ibge=municipio.codigo_ibge,
        rede=rede_ok or "",
        caminho_base=caminho,
    )

    falhas: dict[str, str] = {}
    if "erro" in ideb:
        falhas["ideb"] = ideb["erro"]
        secao_ideb: dict[str, Any] = {"erro": ideb["erro"]}
        ano_ideb = None
    else:
        ano_ideb = ideb.get("fonte", {}).get("ano_ideb")
        cobertura = {
            item["etapa"]: item for item in ideb.get("cobertura_escolas") or []
        }
        por_etapa_e_rede = []
        for serie in ideb.get("series") or []:
            if rede_ok and serie["rede"] not in (rede_ok, "publica"):
                continue
            registro: dict[str, Any] = {
                "etapa": serie["etapa"],
                "rotulo": serie["rotulo"],
                "rede": serie["rede"],
                "ano_ideb": serie["ultimo_ano_com_ideb"],
            }
            if serie["ultimo_ideb"] is None:
                registro["motivo_sem_ideb"] = (
                    "IDEB não divulgado para esta etapa e rede na "
                    "base; campo do IDEB omitido, nunca zero"
                )
            else:
                registro["ideb"] = serie["ultimo_ideb"]
            cob = cobertura.get(serie["etapa"])
            if cob:
                registro["escolas_no_arquivo_ideb"] = cob["escolas_no_arquivo"]
                registro["escolas_com_ideb_divulgado"] = cob[
                    "escolas_com_ideb_divulgado"
                ]
                registro["escolas_sem_ideb_divulgado"] = cob[
                    "escolas_sem_ideb_divulgado"
                ]
                registro["ano_cobertura_ideb"] = cob["ano"]
            por_etapa_e_rede.append(registro)
        secao_ideb = {
            "ano_ideb": ano_ideb,
            "por_etapa_e_rede": por_etapa_e_rede,
            "cobertura_escolas": ideb.get("cobertura_escolas") or [],
        }

    if "erro" in rendimento:
        falhas["rendimento_escolar"] = rendimento["erro"]
        secao_rendimento: dict[str, Any] = {"erro": rendimento["erro"]}
        if rendimento.get("instrucao"):
            secao_rendimento["instrucao"] = rendimento["instrucao"]
        ano_rendimento = None
    else:
        ano_rendimento = rendimento["ano_rendimento"]
        secao_rendimento = {
            "ano_rendimento": ano_rendimento,
            "denominador": rendimento["denominador"],
            "taxas": rendimento["taxas"],
        }

    alertas = [
        "Matrícula por etapa não é coorte acompanhada nem vaga livre: "
        "a razão entre etapas mistura turmas de anos diferentes e é "
        "distorcida por migração entre cidades e redes, repetência e "
        "distorção idade-série. A fonte não informa fila de espera nem "
        "endereço/bairro das escolas.",
        "Razão ajustada divide as matrículas pela duração regular da "
        "etapa (pré-escola 2 anos, anos iniciais 5, anos finais 4, "
        "ensino médio 3) para comparar oferta por ano de percurso; "
        "creche fica fora das transições porque a duração varia com a "
        "idade de entrada. EJA fica fora do funil regular.",
        "Continuidade na mesma escola conta escolas que declararam "
        "matrículas nas duas etapas; trocar de escola ou de rede pode "
        "ser o desenho normal da rede, não defeito. Nenhum ranking de "
        "qualidade de escolas, redes ou cidades sai desta consulta.",
    ]
    anos_lado_a_lado = [
        (rotulo, ano)
        for rotulo, ano in (
            ("Censo", funil["ano_censo"]),
            ("IDEB", ano_ideb),
            ("taxas de rendimento", ano_rendimento),
        )
        if ano
    ]
    if len({ano for _, ano in anos_lado_a_lado}) > 1:
        descricao = ", ".join(
            f"{rotulo} de {ano}" for rotulo, ano in anos_lado_a_lado
        )
        alertas.append(
            f"Anos diferentes lado a lado: {descricao}; não trate os "
            "anos como foto do mesmo ano."
        )
    if not funil["total_escolas_em_atividade"]:
        alertas.append(
            "Nenhuma escola em atividade neste município no Censo de "
            f"{funil['ano_censo']} da base local; ausência não é zero."
        )

    resposta: dict[str, Any] = {
        **funil,
        "ano_ideb": ano_ideb,
        "ano_rendimento": ano_rendimento,
        "ideb_no_caminho": secao_ideb,
        "rendimento_no_caminho": secao_rendimento,
        "alertas": alertas,
        "cruzamento_sugerido": cruzamento_sugerido(municipio.codigo_ibge),
        "fonte": montar_fonte(
            ano_censo=funil["ano_censo"],
            ano_ideb=ano_ideb,
            ano_rendimento=ano_rendimento,
            base=_base_da_fonte(funil),
            amostra=funil["total_escolas_em_atividade"],
            metodo=(
                "Escolas em atividade do Censo Escolar: matrículas por "
                "etapa e rede (etapa derivada de matrículas declaradas "
                "maiores que zero), escolas que oferecem cada etapa "
                "com denominador e sem-informação contados, razão "
                "entre etapas consecutivas bruta e ajustada pela "
                "duração regular, continuidade na mesma escola e "
                "participação da rede nas matrículas de destino. "
                "IDEB oficial por etapa e rede com cobertura de "
                "escolas com IDEB divulgado e taxas de rendimento com "
                "o denominador declarado, nos anos declarados. "
                "Cidades do mesmo porte são as da base local com "
                "matrículas totais declaradas entre metade e o dobro "
                "das da cidade, mesmo ano, com mediana das razões da "
                "faixa e apresentação em ordem neutra, sem ranking. "
                "Faltante é dito como faltante, nunca zero."
            ),
        ),
    }
    if falhas:
        resposta["parcial"] = True
        resposta["parcial_motivos"] = [
            f"seção {nome} indisponível: {erro}"
            for nome, erro in falhas.items()
        ]
    return resposta


# ---------------------------------------------------------------- cobertura


def cobertura_e_metodologia(
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Estado do projeto, cobertura da base local e limitações declaradas.

    Não baixa nada: sem base, só declara que a primeira consulta de
    cidade baixa a base leve uma única vez (ou o caminho manual).
    """
    caminho = caminho_base if caminho_base is not None else _caminho_da_config()
    base_local: dict[str, Any] = {
        "gerada": False,
        "instrucao": _instrucao_atualizar(),
        "base_leve": {
            "download_automatico_na_primeira_consulta": (
                base_leve.base_leve_ativada()
            ),
            "url_manifesto": base_leve.url_manifesto(),
            "url_asset": base_leve.url_asset(),
            "cache": str(base_leve.caminho_cache()),
            "conteudo": (
                "agregados por município/rede/etapa e diretório leve "
                "de busca por nome (com docentes, turmas, "
                "infraestrutura e IDEB dos dois ciclos mais "
                "recentes divulgados por escola, para a comparação "
                "da família, as escolas que avançaram, as escolas "
                "sem itens essenciais e o tamanho das turmas, e "
                "com os agregados de inclusão e educação especial "
                "por município); lista "
                "nominal da cidade, ficha completa, pressão por "
                "vagas e caminho do aluno exigem a base completa"
            ),
        },
    }
    ano_censo = ano_ideb = ano_rendimento = None
    descricao_base = None
    try:
        base = _Base(caminho)
    except _ErroConsulta:
        base = None
    if base is not None:
        try:
            anos = base.anos_censo()
            ano_censo = anos[-1] if anos else None
            ano_ideb = base.ano_ideb()
            anos_rendimento = base.anos_rendimento()
            ano_rendimento = anos_rendimento[-1] if anos_rendimento else None
            tabelas_contagem = (
                (*base_leve.TABELAS_LEVE, base_leve.TABELA_BUSCA)
                if base.leve
                else ("escolas", "ideb_municipio", "ideb_escola")
            )
            contagens = {
                tabela: base.conexao.execute(
                    f"SELECT COUNT(*) FROM {tabela}"
                ).fetchone()[0]
                for tabela in tabelas_contagem
                if tabela in base.tabelas
            }
            if anos_rendimento and "rendimento_municipio" not in contagens:
                contagens["rendimento_municipio"] = base.conexao.execute(
                    "SELECT COUNT(*) FROM rendimento_municipio"
                ).fetchone()[0]
            municipios = base.conexao.execute(
                "SELECT COUNT(DISTINCT codigo_ibge) FROM escolas_municipio "
                "WHERE etapa_recorte = 'todas' AND escolas > 0"
                if base.leve
                else "SELECT COUNT(DISTINCT codigo_ibge) FROM escolas "
                "WHERE situacao = 'em_atividade'"
            ).fetchone()[0]
            descricao_base = base.descricao()
            base_local = {
                "gerada": True,
                "tipo": base.tipo,
                "caminho": str(base.caminho),
                "gerada_em": base.metadados.get("gerada_em"),
                "anos_censo": anos,
                "anos_ideb": base.metadados.get("anos_ideb"),
                "anos_rendimento": anos_rendimento,
                "registros": contagens,
                "municipios_com_escola_em_atividade": municipios,
            }
            if base.leve:
                base_local["ferramentas_que_exigem_base_completa"] = [
                    "ficha_da_escola (e a lista nominal de escolas_da_cidade)",
                    "pressao_por_vagas_cidade",
                    "caminho_do_aluno_cidade",
                ]
                base_local["busca_por_nome_na_base_leve"] = (
                    base_leve.TABELA_BUSCA in base.tabelas
                )
                # Asset anterior à comparação: o diretório existe,
                # mas sem docentes/turmas/infraestrutura por escola.
                base_local["comparacao_escolas_completa_na_base_leve"] = (
                    base_leve.TABELA_BUSCA in base.tabelas
                    and set(base_leve.COLUNAS_BUSCA_COMPARACAO)
                    <= base.colunas(base_leve.TABELA_BUSCA)
                )
                # Asset anterior às escolas que avançaram: o
                # diretório existe, mas sem o IDEB do ciclo
                # anterior por escola.
                base_local["avanco_ideb_completo_na_base_leve"] = (
                    base_leve.TABELA_BUSCA in base.tabelas
                    and set(base_leve.COLUNAS_BUSCA_AVANCO)
                    <= base.colunas(base_leve.TABELA_BUSCA)
                )
                # Asset anterior à comparação também não nomeia
                # escola sem item essencial: sem infraestrutura por
                # escola no diretório, só o denominador do agregado.
                base_local["itens_essenciais_completo_na_base_leve"] = (
                    base_leve.TABELA_BUSCA in base.tabelas
                    and {
                        definicao["coluna"]
                        for definicao in _ITENS_ESSENCIAIS
                    }
                    <= base.colunas(base_leve.TABELA_BUSCA)
                )
                # Asset anterior à comparação também não distribui
                # o tamanho das turmas: sem turmas por escola no
                # diretório, só o denominador do agregado.
                base_local["tamanho_turmas_completo_na_base_leve"] = (
                    base_leve.TABELA_BUSCA in base.tabelas
                    and {"matriculas_total", "turmas"}
                    <= base.colunas(base_leve.TABELA_BUSCA)
                )
                # Asset anterior à inclusão: o agregado ainda não
                # traz as matrículas de educação especial; a
                # ferramenta declara a parcialidade nessa base.
                base_local["inclusao_completa_na_base_leve"] = (
                    "incl_esp_escolas_sem"
                    in base.colunas("escolas_municipio")
                )
        finally:
            base.fechar()
    return {
        "estado": "mvp_disponivel" if base_local["gerada"] else "mvp_sem_base_local",
        "versao": __version__,
        "ferramentas_disponiveis": [
            "escolas_da_cidade",
            "ficha_da_escola",
            "buscar_escola_por_nome",
            "comparar_escolas_da_familia",
            "escolas_que_avancaram_cidade",
            "escolas_sem_itens_essenciais_cidade",
            "tamanho_das_turmas_cidade",
            "inclusao_educacao_especial_cidade",
            "ideb_da_cidade",
            "infraestrutura_escolar",
            "raio_x_educacao_cidade",
            "comparar_educacao_cidades",
            "evolucao_ideb_cidade",
            "rendimento_escolar_cidade",
            "pressao_por_vagas_cidade",
            "caminho_do_aluno_cidade",
            "cobertura_e_metodologia",
        ],
        "base_local": base_local,
        "cobertura_medida_no_spike": {
            "censo_escolar_2025": {
                "escolas": 214192,
                "escolas_em_atividade": 180540,
                "municipios": 5571,
                "matriculas_educacao_basica": 46018380,
            },
            "ideb_2025": {
                "serie_historica": (
                    "anos iniciais e finais desde 2005; ensino médio desde 2017, "
                    "no mesmo arquivo"
                ),
                "ideb_preenchido_escolas": "64% a 79% conforme a etapa",
                "ideb_preenchido_municipios": "82% a 95% conforme a etapa",
            },
        },
        "metodologia": [
            "Pipeline baixa os arquivos oficiais com retomada, valida o "
            "schema de cada arquivo (divergência aborta a carga) e publica "
            "a base SQLite de forma atômica, preservando anos acumulados.",
            "Só agregados por escola/município; microdados de aluno nunca "
            "são baixados nem lidos.",
            "Consultas filtram escolas em atividade e declaram o filtro; "
            "a ficha mostra a situação quando a escola não está aberta.",
            "Etapa derivada de matrículas declaradas maiores que zero; "
            "faltante é dito como faltante, nunca zero.",
            "Taxas de rendimento (aprovação, reprovação e abandono) por "
            "município, localização total e dependência administrativa: "
            "denominador de matrículas com situação informada (aprovado + "
            "reprovado + abandono = 100%), EJA e classe especial fora do "
            "cálculo da fonte, taxa de não resposta como limite de "
            "leitura quando a planilha a traz — o arquivo oficial por "
            "município não a traz. As taxas são baixadas pelo comando "
            "de atualização no mesmo padrão do Censo/IDEB, conferidas "
            "contra o arquivo real da edição de 2025 "
            "(docs/validacao-taxas-rendimento.md).",
            "Pressão por vagas e caminho do aluno agregam o Censo por "
            "rede e etapa com denominadores explícitos: razão pareada "
            "de alunos por turma/docente (turmas e docentes são totais "
            "da escola, não por etapa), mediana e concentração de "
            "tamanho, funil de matrículas com razão ajustada pela "
            "duração regular e continuidade na mesma escola/rede. "
            "Matrícula não é vaga livre nem coorte acompanhada.",
            "Ordenação neutra por nome; nenhum ranking de qualidade.",
            "Base leve (primeira consulta sem baixar o INEP): asset "
            "da release com agregados por município/rede/etapa e o "
            "diretório leve de busca por nome das escolas em "
            "atividade do Censo mais recente, baixado uma única vez "
            "com SHA-256 conferido contra o manifesto e guardado em "
            "cache; a base completa do pipeline, quando presente, tem "
            "precedência. Toda resposta declara em fonte.base qual "
            "base respondeu e a edição dos dados (docs/base-leve.md).",
            "Busca nacional por nome da escola: todos os termos do "
            "nome presentes sem acento nem caixa, só escolas em "
            "atividade no Censo mais recente, desambiguação por "
            "cidade/UF/rede e ficha simples (rede, etapas, IDEB mais "
            "recente divulgado por etapa e rendimento do "
            "município/rede, rotulado como agregado); faltante nunca "
            "vira zero e a ordem é por semelhança do nome, nunca por "
            "qualidade.",
            "Escolas que avançaram na cidade: avanço e queda de "
            "IDEB entre os dois ciclos mais recentes com "
            "divulgação na cidade, por etapa e rede, ordenados só "
            "pela variação e sem ranking de qualidade nem "
            "recomendação de matrícula, sempre com denominador "
            "explícito (universo, comparáveis, excluídas e "
            "motivo), cobertura com limiar declarado e alerta "
            "abaixo dele, rendimento do município/rede rotulado "
            "como agregado, infraestrutura declarada e movimento "
            "da rede no mesmo período ao lado de cada escola. "
            "Escola sem IDEB num dos ciclos fica fora e é "
            "contada; ausência nunca vira zero nem queda. Cartão "
            "compartilhável e roteiro de perguntas para o "
            "conselho escolar acompanham. Asset leve anterior, "
            "sem o IDEB do ciclo anterior por escola, declara a "
            "parcialidade e não calcula avanço do agregado.",
            "Escolas sem itens essenciais na cidade: lista "
            "citável, por item da lista declarada (biblioteca, "
            "laboratórios, quadra, internet, banda larga, água "
            "potável, banheiro acessível e acessibilidade — algum "
            "recurso listado), das escolas em atividade que "
            "declararam não ter o item, separadas das sem "
            "declaração — ausência de declaração nunca vira 'não "
            "tem'. Denominador explícito em cada item (universo, "
            "declararam, com/sem o item e sem declaração), "
            "cobertura de declaração com limiar declarado, por "
            "rede e etapa, ordem alfabética neutra, sem ranking "
            "nem recomendação de matrícula, cartão "
            "compartilhável e roteiro de cobrança para "
            "secretaria/conselho (fato da fonte, lacuna da fonte "
            "e documento a pedir). Asset leve anterior, sem "
            "infraestrutura por escola, declara a parcialidade, "
            "mantém o denominador do agregado e não nomeia "
            "escola nenhuma a partir dele.",
            "Tamanho das turmas na cidade: distribuição entre "
            "escolas em atividade da média de alunos por turma de "
            "cada escola (matrículas totais / turmas declaradas da "
            "educação básica inteira), com mediana, percentis "
            "25/75, razão pareada e faixas declaradas (até 15, "
            "mais de 15 a 20, 20 a 25, 25 a 30, 30 a 35 e acima "
            "de 35), por rede e por etapa, sempre com denominador "
            "(universo, escolas no cálculo, fora do cálculo por "
            "motivo e cobertura com limiar declarado). Turmas não "
            "são por etapa nem por turno: por etapa vai a média "
            "total das escolas que a oferecem, rotulada como tal, "
            "sem tamanho de turma da etapa inventado; ausência "
            "nunca vira zero, sem ranking nem recomendação de "
            "matrícula, cartão compartilhável de até 700 "
            "caracteres e roteiro de perguntas para famílias e "
            "conselho. Evolução entre anos só na base completa "
            "com mais de um ano acumulado, no mesmo recorte. "
            "Asset leve anterior, sem turmas por escola, declara "
            "a parcialidade, mantém o denominador do agregado e "
            "não estima distribuição nenhuma a partir dele.",
            "Inclusão e educação especial na cidade: matrículas "
            "de educação especial declaradas no Censo (alunos com "
            "alguma deficiência, transtorno do espectro autista ou "
            "altas habilidades/superdotação), no total, em classes "
            "comuns e em classes exclusivas, por rede e por etapa, "
            "sempre com denominador — universo, escolas que "
            "declararam, cobertura de declaração com limiar "
            "declarado e percentual sobre as matrículas totais "
            "pareadas. Oferta de AEE declarada, inclusive entre as "
            "escolas com alguma matrícula de educação especial, "
            "docentes da educação especial e contexto de "
            "acessibilidade com denominador, só agregados: nenhum "
            "aluno identificado, nenhuma escola nomeada ou "
            "classificada como 'inclusiva', sem diagnóstico, "
            "ranking nem recomendação de matrícula, cartão "
            "compartilhável de até 700 caracteres e roteiro de "
            "perguntas para famílias e conselho. Evolução entre "
            "anos só na base completa com mais de um ano "
            "acumulado, no mesmo recorte. Asset leve anterior, "
            "sem os agregados de educação especial, declara a "
            "parcialidade, mantém denominador e contexto de "
            "acessibilidade do agregado e não estima matrícula "
            "nenhuma a partir dele; na base leve as matrículas de "
            "educação especial vivem só nos agregados por "
            "município, nunca por escola no diretório.",
            "Comparação de escolas para a família: 2 a 5 escolas "
            "pelo nome (cidade/UF na entrada ou código INEP para "
            "desambiguar; nome ambíguo devolve candidatas e nenhuma "
            "escola é escolhida sozinha), quadro lado a lado na "
            "ordem informada e sem ranking — IDEB por etapa com ano "
            "e cobertura do município, rendimento do município/rede "
            "rotulado como agregado, infraestrutura declarada, "
            "pressão por totais da escola e contexto da rede, cada "
            "indicador com ano, cobertura e faltantes. Diferença só "
            "quando comparável; perguntas de visita separam fato da "
            "fonte, lacuna da fonte e pergunta sugerida, e o cartão "
            "textual mantém anos, limites e links. Asset leve "
            "anterior à comparação declara infraestrutura e pressão "
            "indisponíveis nessa base, sem estimar nada.",
        ],
        "limitacoes": list(LIMITACOES),
        "proximo_passo": (
            "Recursos gratuitos e pagos com OAuth, com o modo local "
            "gratuito e completo (ROADMAP)."
        ),
        "fonte": montar_fonte(
            ano_censo=ano_censo if ano_censo is not None else 2025,
            ano_ideb=ano_ideb if ano_ideb is not None else 2025,
            ano_rendimento=ano_rendimento,
            base=descricao_base,
            metodo=(
                "Anos da base local quando gerada; sem base, os anos medidos "
                "no spike de validação (docs/validacao-fonte-inep.md)."
            ),
        ),
    }
