"""Testes offline do pacote genérico: exportação, estrela, cruzamento, roteiros."""

from __future__ import annotations

import asyncio

import pytest

from escola_da_minha_cidade_mcp import exportacao, roteiros, server
from escola_da_minha_cidade_mcp.fonte import montar_fonte
from escola_da_minha_cidade_mcp.server import cobertura_e_metodologia, mcp


@pytest.fixture(autouse=True)
def _sessao_limpa(monkeypatch):
    server._respostas_por_sessao.clear()
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA", raising=False)
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", "/tmp/nao-existe-escolas.db")
    yield
    server._respostas_por_sessao.clear()


# ---------------------------------------------------------------- exportação


def test_exportacao_markdown_com_fonte_dentro_do_conteudo():
    saida = cobertura_e_metodologia(formato="markdown")
    assert saida["formato"] == "markdown"
    assert saida["parcial"] is False
    assert saida["registros"] > 0
    conteudo = saida["conteudo"]
    assert conteudo.startswith("# Escola da Minha Cidade — cobertura")
    assert "Fonte oficial: INEP" in conteudo
    assert "Ano do Censo Escolar: 2025" in conteudo
    assert "Limitação:" in conteudo and "ENEM" in conteudo
    assert "apoio_ao_projeto" not in conteudo
    assert saida["fonte"]["ano_ideb"] == 2025


def test_exportacao_csv_com_secao_e_fonte_nas_linhas_comentario():
    saida = cobertura_e_metodologia(formato="csv")
    assert saida["formato"] == "csv"
    linhas = saida["conteudo"].splitlines()
    assert linhas[0].startswith("# Fonte oficial: INEP")
    cabecalho = next(linha for linha in linhas if not linha.startswith("#"))
    assert cabecalho.startswith("secao,")
    assert any(linha.startswith("Resumo,") for linha in linhas)


def test_exportacao_parcial_sinalizada_no_envelope_e_no_conteudo():
    resposta = {
        "municipio": {"nome": "Vitória", "codigo_ibge": "3205309"},
        "escolas": [{"nome": "Escola A", "ideb": None}],
        "falhas_parciais": ["IDEB do ensino médio não retornou"],
        "alertas": ["amostra pequena na etapa"],
        "fonte": montar_fonte(ano_censo=2025, ano_ideb=2025, amostra=1),
    }
    server._talvez_cruzamento(resposta)
    saida = exportacao.exportar("escolas_da_cidade", {"cidade": "Vitória"}, resposta, "markdown")
    assert saida["parcial"] is True
    assert "Falha parcial" in saida["aviso"]
    assert "> **Aviso:**" in saida["conteudo"]
    assert "## Cruzamento sugerido (1)" in saida["conteudo"]
    assert "3205309" in saida["conteudo"]
    csv_saida = exportacao.exportar("escolas_da_cidade", None, resposta, "csv")
    assert csv_saida["parcial"] is True
    assert "# Aviso:" in csv_saida["conteudo"]


def test_exportacao_de_erro_e_parcial_com_motivo():
    resposta = {"erro": "cidade não encontrada", "fonte": montar_fonte()}
    saida = exportacao.exportar("escolas_da_cidade", None, resposta, "csv")
    assert saida["parcial"] is True
    assert "não retornou o resultado pedido" in saida["aviso"]
    assert "cidade não encontrada" in saida["conteudo"]


def test_formato_desconhecido_e_erro_claro_com_fonte():
    saida = cobertura_e_metodologia(formato="pdf")
    assert "Formato desconhecido" in saida["erro"]
    assert saida["fonte"]["fonte_oficial"].startswith("INEP")


# ---------------------------------------------------------------- estrela


def test_pedido_estrela_na_quinta_resposta_uma_vez_por_sessao():
    respostas = [cobertura_e_metodologia() for _ in range(6)]
    com_pedido = [r for r in respostas if "apoio_ao_projeto" in r]
    assert len(com_pedido) == 1
    assert "apoio_ao_projeto" in respostas[4]
    assert "escola-da-minha-cidade-mcp" in respostas[4]["apoio_ao_projeto"]
    assert "ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA=0" in respostas[4]["apoio_ao_projeto"]


def test_exportacao_e_erro_nao_contam_para_o_pedido_estrela():
    for _ in range(4):
        cobertura_e_metodologia(formato="markdown")
        cobertura_e_metodologia(formato="pdf")
    assert server._respostas_por_sessao == {}
    respostas = [cobertura_e_metodologia() for _ in range(5)]
    assert "apoio_ao_projeto" in respostas[4]


def test_pedido_estrela_desligado_por_variavel(monkeypatch):
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA", "0")
    respostas = [cobertura_e_metodologia() for _ in range(6)]
    assert all("apoio_ao_projeto" not in r for r in respostas)


# ---------------------------------------------------------------- cruzamento


def test_cruzamento_ligado_em_resposta_com_municipio():
    for resposta in (
        {"codigo_ibge": "3205309"},
        {"municipio_codigo_ibge": 3205309},
        {"municipio": {"nome": "Vitória", "codigo_ibge": "3205309"}},
    ):
        server._talvez_cruzamento(resposta)
        cruzamento = resposta["cruzamento_sugerido"]
        assert cruzamento["identificador"]["valor"] == "3205309"
        assert cruzamento["projetos_irmaos"] == [
            "mcp-portal-transparencia",
            "preco-na-bomba-mcp",
            "siconfi-mcp",
        ]


def test_cruzamento_nao_inventa_sem_codigo_valido_nem_em_erro():
    for resposta in (
        {"municipio": {"nome": "Vitória"}},
        {"codigo_ibge": "123"},
        {"erro": "falhou", "codigo_ibge": "3205309"},
        {"cruzamento_sugerido": {"manual": True}, "codigo_ibge": "3205309"},
    ):
        antes = dict(resposta)
        server._talvez_cruzamento(resposta)
        assert resposta == antes


# ---------------------------------------------------------------- roteiros


def test_oito_roteiros_registrados():
    prompts = asyncio.run(mcp.list_prompts())
    assert [p.name for p in prompts] == [
        "escolas_da_minha_cidade",
        "como_esta_a_educacao_da_minha_cidade",
        "comparar_escolas_para_a_familia",
        "escolas_que_avancaram_na_cidade",
        "escolas_sem_itens_essenciais_na_cidade",
        "tamanho_das_turmas_na_cidade",
        "inclusao_educacao_especial_na_cidade",
        "comparar_educacao_entre_cidades",
    ]


def test_roteiros_com_ressalvas_e_guarda_contra_invencao():
    textos = [
        roteiros.escolas_da_minha_cidade("Vitória", "ES"),
        roteiros.como_esta_a_educacao_da_minha_cidade("Vitória", "ES"),
        roteiros.comparar_escolas_da_familia(
            "Escola Municipal Alfa", "Escola Estadual Beta", "Vitória", "ES"
        ),
        roteiros.escolas_que_avancaram_na_cidade("Vitória", "ES"),
        roteiros.escolas_sem_itens_essenciais_na_cidade("Vitória", "ES"),
        roteiros.tamanho_das_turmas_na_cidade("Vitória", "ES"),
        roteiros.inclusao_educacao_especial_na_cidade("Vitória", "ES"),
        roteiros.comparar_educacao_entre_cidades("Vitória", "Serra", "ES"),
    ]
    for texto in textos:
        assert "cobertura_e_metodologia" in texto
        assert "não invente" in texto
        assert "nunca ordene escolas" in texto
        assert "nunca como zero" in texto
    assert "evolucao_ideb_cidade" in textos[1]
    assert "formato='markdown'" in textos[1]
    assert "cruzamento_sugerido" in textos[1]
    assert "comparar_escolas_da_familia" in textos[2]
    assert "sem ranking" in textos[2]
    assert "perguntas para a visita" in textos[2]
    assert "escolas_que_avancaram_cidade" in textos[3]
    assert "denominador" in textos[3]
    assert "conselho" in textos[3]
    assert "cartão compartilhável" in textos[3]
    assert "escolas_sem_itens_essenciais_cidade" in textos[4]
    assert "denominador" in textos[4]
    assert "documento a pedir" in textos[4]
    assert "cartão compartilhável" in textos[4]
    assert "tamanho_das_turmas_cidade" in textos[5]
    assert "denominador" in textos[5]
    assert "não é vaga livre" in textos[5]
    assert "cartão compartilhável" in textos[5]
    assert "inclusao_educacao_especial_cidade" in textos[6]
    assert "denominador" in textos[6]
    assert "inclusivas" in textos[6]
    assert "cartão compartilhável" in textos[6]
    assert "comparar_educacao_cidades" in textos[7]
    assert "mesmo ano de Censo e de IDEB" in textos[7]
    assert "sem ranking" in textos[7]


def test_ferramenta_expoe_parametro_formato():
    ferramentas = asyncio.run(mcp.list_tools())
    propriedades = ferramentas[0].input_schema["properties"]
    assert "formato" in propriedades
