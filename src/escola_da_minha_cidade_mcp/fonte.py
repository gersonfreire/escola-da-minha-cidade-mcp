"""Proveniência: bloco `fonte` e `cruzamento_sugerido` de toda resposta.

Mesmas convenções dos projetos irmãos: dá para citar e repetir a consulta
fora do servidor, e o código IBGE do município aponta para o cruzamento
com os outros três conectores. Nenhum servidor chama o outro.
"""

from __future__ import annotations

import re
from typing import Any

from .config import URL_FONTE_OFICIAL

FONTE_OFICIAL = "INEP — Censo Escolar, IDEB e Taxas de Rendimento Escolar (dados abertos)"

LIMITACOES = [
    "Dado anual (Censo Escolar e Taxas de Rendimento) e bienal (IDEB); "
    "toda resposta declara o ano.",
    "Taxas de rendimento (aprovação, reprovação e abandono) têm como "
    "denominador as matrículas com situação informada (aprovado + "
    "reprovado + abandono); matrícula sem situação informada fica fora "
    "do denominador e aparece, quando a fonte a traz, na taxa de não "
    "resposta. EJA e classe especial ficam fora do cálculo da fonte.",
    "IDEB reflete contexto socioeconômico e participação, não só a escola; "
    "este servidor não ordena escolas por qualidade.",
    "Sem ENEM por escola/cidade: o INEP não divulga esse agregado desde 2015.",
    "Sem endereço, bairro ou CEP na tabela de escola do Censo 2025.",
    "Matrícula por turma não é vaga livre e matrícula por etapa não é "
    "coorte acompanhada: a fonte não informa fila de espera nem vaga "
    "aberta, e turmas/docentes são totais da escola, não por etapa.",
    "Só agregados por escola/município; nenhum dado de aluno é usado.",
    "A base leve (primeira consulta, sem baixar o INEP) tem "
    "agregados por município/rede/etapa e o diretório leve de busca "
    "por nome das escolas em atividade do Censo mais recente: a busca "
    "por nome, a ficha simples, a comparação de escolas da família, "
    "as escolas que avançaram entre os dois ciclos do IDEB, as "
    "escolas sem itens essenciais declarados, o tamanho das "
    "turmas e a inclusão e educação especial (agregados por "
    "município, nunca por escola no diretório) respondem "
    "sobre ela (asset anterior à comparação declara infraestrutura "
    "e pressão por escola indisponíveis nessa base e, nos itens "
    "essenciais, no tamanho das turmas e na inclusão, mantém o "
    "denominador do agregado sem nomear escola nem estimar "
    "distribuição nem matrícula; asset "
    "anterior ao avanço declara o avanço "
    "indisponível, sem estimar nada), mas a lista nominal da "
    "cidade, a ficha "
    "completa, pressão por vagas e caminho do aluno exigem a base "
    "completa do pipeline. Toda resposta declara qual base respondeu "
    "e a edição dos dados.",
    "Inclusão e educação especial só com agregados declarados no "
    "Censo (matrículas de educação especial em classe comum e "
    "exclusiva, oferta de AEE e acessibilidade, com denominador): "
    "nenhum aluno identificado, nenhuma escola nomeada ou "
    "classificada como 'inclusiva', sem diagnóstico nem "
    "recomendação de matrícula, e AEE declarado não garante vaga "
    "nem atendimento. O painel visual opcional (MCP Apps) do "
    "raio-x, dos itens essenciais e da inclusão lê os mesmos "
    "campos da resposta textual, sem número novo; sem suporte ao "
    "painel, a resposta textual continua completa.",
]

PROJETOS_IRMAOS = [
    "mcp-portal-transparencia",
    "preco-na-bomba-mcp",
    "siconfi-mcp",
]


def montar_fonte(
    *,
    ano_censo: int | None = None,
    ano_ideb: int | None = None,
    ano_rendimento: int | None = None,
    amostra: int | None = None,
    metodo: str | None = None,
    base: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Bloco de proveniência que acompanha toda resposta de consulta.

    `base` declara qual base respondeu (completa do pipeline ou leve)
    e as edições nela — ver `consultas._Base.descricao`.
    """
    fonte: dict[str, Any] = {
        "fonte_oficial": FONTE_OFICIAL,
        "url_fonte": URL_FONTE_OFICIAL,
        "limitacoes": list(LIMITACOES),
    }
    if base is not None:
        fonte["base"] = base
    if ano_censo is not None:
        fonte["ano_censo"] = ano_censo
    if ano_ideb is not None:
        fonte["ano_ideb"] = ano_ideb
    if ano_rendimento is not None:
        fonte["ano_rendimento"] = ano_rendimento
    if amostra is not None:
        fonte["amostra"] = amostra
    if metodo:
        fonte["metodo"] = metodo
    return fonte


def cruzamento_sugerido(codigo_ibge: str) -> dict[str, Any]:
    """Handoff estruturado para os projetos irmãos, pelo código IBGE.

    Nenhum servidor chama o outro: quem cruza é o assistente, com os
    conectores instalados lado a lado.
    """
    digitos = re.sub(r"\D", "", codigo_ibge or "")
    return {
        "identificador": {"tipo": "codigo_ibge_municipio", "valor": digitos},
        "projetos_irmaos": list(PROJETOS_IRMAOS),
        "pergunta": (
            "Consultar este município nos conectores irmãos: dinheiro federal "
            "que chegou à cidade (Portal da Transparência), custo de "
            "abastecer e cozinhar (Preço na Bomba) e finanças da prefeitura "
            "(SICONFI)."
        ),
    }
