"""Consultas sobre a base local gerada pelo pipeline.

Oito ferramentas: escolas da cidade, ficha da escola, IDEB da cidade,
evolução do IDEB entre ciclos, infraestrutura escolar, raio-x da
educação da cidade (combinada), comparar a educação entre cidades e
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

from . import __version__
from .config import Config
from .fonte import LIMITACOES, cruzamento_sugerido, montar_fonte
from .ingestao import COLUNAS_INFRAESTRUTURA, DESTINO_PADRAO
from .municipios import Municipio, candidatos_por_nome, municipio_por_codigo, normalizar_nome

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
        f"oficiais do INEP e gerar a base em {DESTINO_PADRAO}, ou aponte a "
        "variável de ambiente ESCOLA_DA_MINHA_CIDADE_BASE para uma base já "
        "gerada. O download é grande (Censo e IDEB somam cerca de 800 MB "
        "na edição de 2025) e retomável."
    )


class _Base:
    """Conexão somente leitura com a base tratada e seus metadados."""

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
            total = self.conexao.execute("SELECT COUNT(*) FROM escolas").fetchone()[0]
            total_ideb = self.conexao.execute(
                "SELECT COUNT(*) FROM ideb_municipio"
            ).fetchone()[0]
        except sqlite3.Error as erro:
            raise _ErroConsulta(
                f"A base de escolas em {caminho} não pôde ser lida ({erro}).",
                instrucao=_instrucao_atualizar(),
            ) from erro
        if not total and not total_ideb:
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

    def fechar(self) -> None:
        self.conexao.close()

    def anos_censo(self) -> list[int]:
        return [
            linha[0]
            for linha in self.conexao.execute(
                "SELECT DISTINCT ano_censo FROM escolas ORDER BY ano_censo"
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
        linha = self.conexao.execute("SELECT MAX(ano) FROM ideb_municipio").fetchone()
        return linha[0] if linha else None


def _com_base(
    caminho_base: Path | None, funcao: Callable[[_Base], dict[str, Any]]
) -> dict[str, Any]:
    try:
        base = _Base(caminho_base)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}
    try:
        return funcao(base)
    except _ErroConsulta as erro:
        return {"erro": erro.mensagem, **erro.extras, "fonte": montar_fonte()}
    finally:
        base.fechar()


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
        for linha in base.conexao.execute(
            "SELECT etapa, ano, COUNT(DISTINCT codigo_inep), "
            "COUNT(DISTINCT CASE WHEN ideb IS NOT NULL THEN codigo_inep END) "
            "FROM ideb_escola WHERE codigo_ibge = ? GROUP BY etapa, ano",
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
        itens = []
        for item in COLUNAS_INFRAESTRUTURA:
            coluna = f"infra_{item}"
            com, sem, sem_informacao = base.conexao.execute(
                f"SELECT SUM(CASE WHEN {coluna} = 1 THEN 1 ELSE 0 END), "
                f"SUM(CASE WHEN {coluna} = 0 THEN 1 ELSE 0 END), "
                f"SUM(CASE WHEN {coluna} IS NULL THEN 1 ELSE 0 END) "
                f"FROM escolas WHERE {onde}",
                parametros,
            ).fetchone()
            com, sem, sem_informacao = com or 0, sem or 0, sem_informacao or 0
            denominador = com + sem
            itens.append(
                {
                    "item": item,
                    "rotulo": ROTULOS_INFRAESTRUTURA[item],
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
    e infraestrutura com denominador explícito. Falha numa seção não
    derruba as outras: a seção vem com o erro declarado e a resposta
    sai parcial, com o motivo. Sem ranking, faltante nunca vira zero e
    os anos do Censo e do IDEB vão declarados lado a lado, porque nem
    sempre coincidem.
    """
    caminho = caminho_base if caminho_base is not None else _caminho_da_config()
    escolas = escolas_da_cidade(
        cidade, uf, codigo_ibge, limite=LIMITE_MAXIMO,
        ano_censo=ano_censo, caminho_base=caminho,
    )
    ideb = ideb_da_cidade(cidade, uf, codigo_ibge, caminho_base=caminho)
    infraestrutura = infraestrutura_escolar(
        cidade, uf, codigo_ibge, ano_censo=ano_censo, caminho_base=caminho
    )
    secoes = {
        "rede_escolar": escolas,
        "ideb": ideb,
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
    if ano_censo_ok and ano_ideb and ano_censo_ok != ano_ideb:
        alertas.append(
            f"Anos diferentes lado a lado: Censo de {ano_censo_ok} e IDEB "
            f"de {ano_ideb}; não trate os dois como foto do mesmo ano."
        )

    resposta: dict[str, Any] = {
        "municipio": municipio,
        "ano_censo": ano_censo_ok,
        "ano_ideb": ano_ideb,
        "rede_escolar": rede_escolar,
        "ideb": secao_ideb,
        "infraestrutura": secao_infra,
        "alertas": alertas,
        "fonte": montar_fonte(
            ano_censo=ano_censo_ok,
            ano_ideb=ano_ideb,
            amostra=escolas.get("total_escolas"),
            metodo=(
                "Combinação das seções de escolas_da_cidade, ideb_da_cidade "
                "e infraestrutura_escolar sobre a mesma base local: escolas "
                "em atividade por rede e etapa (etapa derivada de matrículas "
                "declaradas), IDEB por etapa e rede com cobertura de escolas "
                "com IDEB divulgado e infraestrutura com denominador "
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

    caminho = caminho_base if caminho_base is not None else _caminho_da_config()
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


# ---------------------------------------------------------------- cobertura


def cobertura_e_metodologia(
    caminho_base: Path | None = None,
) -> dict[str, Any]:
    """Estado do projeto, cobertura da base local e limitações declaradas."""
    caminho = caminho_base if caminho_base is not None else _caminho_da_config()
    base_local: dict[str, Any] = {"gerada": False, "instrucao": _instrucao_atualizar()}
    ano_censo = ano_ideb = None
    try:
        base = _Base(caminho)
    except _ErroConsulta:
        base = None
    if base is not None:
        try:
            anos = base.anos_censo()
            ano_censo = anos[-1] if anos else None
            ano_ideb = base.ano_ideb()
            contagens = {
                tabela: base.conexao.execute(
                    f"SELECT COUNT(*) FROM {tabela}"
                ).fetchone()[0]
                for tabela in ("escolas", "ideb_municipio", "ideb_escola")
            }
            municipios = base.conexao.execute(
                "SELECT COUNT(DISTINCT codigo_ibge) FROM escolas "
                "WHERE situacao = 'em_atividade'"
            ).fetchone()[0]
            base_local = {
                "gerada": True,
                "caminho": str(base.caminho),
                "gerada_em": base.metadados.get("gerada_em"),
                "anos_censo": anos,
                "anos_ideb": base.metadados.get("anos_ideb"),
                "registros": contagens,
                "municipios_com_escola_em_atividade": municipios,
            }
        finally:
            base.fechar()
    return {
        "estado": "mvp_disponivel" if base_local["gerada"] else "mvp_sem_base_local",
        "versao": __version__,
        "ferramentas_disponiveis": [
            "escolas_da_cidade",
            "ficha_da_escola",
            "ideb_da_cidade",
            "infraestrutura_escolar",
            "raio_x_educacao_cidade",
            "comparar_educacao_cidades",
            "evolucao_ideb_cidade",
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
            "Ordenação neutra por nome; nenhum ranking de qualidade.",
        ],
        "limitacoes": list(LIMITACOES),
        "proximo_passo": (
            "Recursos gratuitos e pagos com OAuth, com o modo local "
            "gratuito e completo (ROADMAP)."
        ),
        "fonte": montar_fonte(
            ano_censo=ano_censo if ano_censo is not None else 2025,
            ano_ideb=ano_ideb if ano_ideb is not None else 2025,
            metodo=(
                "Anos da base local quando gerada; sem base, os anos medidos "
                "no spike de validação (docs/validacao-fonte-inep.md)."
            ),
        ),
    }
