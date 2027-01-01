"""Testes offline das consultas do MVP sobre a base-fixture."""

from __future__ import annotations

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import consultas, server


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    return gerar_base(tmp_path_factory.mktemp("base"))


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    server._respostas_por_sessao.clear()
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_BASE", raising=False)
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA", raising=False)
    yield
    server._respostas_por_sessao.clear()


# ---------------------------------------------------------------- escolas


def test_escolas_da_cidade_so_em_atividade(base):
    resposta = consultas.escolas_da_cidade(
        "Vitória", "ES", caminho_base=base
    )
    assert resposta["municipio"] == {
        "nome": "Vitória", "uf": "ES", "codigo_ibge": "3205309",
    }
    assert resposta["ano_censo"] == 2025
    assert resposta["total_escolas"] == 2  # a paralisada fica fora
    assert [e["nome"] for e in resposta["escolas"]] == [
        "ESCOLA ESTADUAL BETA",
        "ESCOLA MUNICIPAL ALFA",
    ]
    assert resposta["resumo"]["por_rede"] == {"estadual": 1, "municipal": 1}
    assert resposta["resumo"]["por_etapa"]["anos_iniciais"]["escolas"] == 1
    assert resposta["resumo"]["matriculas_total"] == 1300
    assert resposta["filtro"]["situacao"] == "em_atividade"
    assert resposta["fonte"]["ano_censo"] == 2025


def test_escolas_da_cidade_filtros_e_truncamento(base):
    resposta = consultas.escolas_da_cidade(
        codigo_ibge="3205309", etapa="anos_iniciais", caminho_base=base
    )
    assert resposta["total_escolas"] == 1
    assert resposta["escolas"][0]["etapas"] == ["pre_escola", "anos_iniciais"]
    truncada = consultas.escolas_da_cidade(
        "Vitória", "ES", limite=1, caminho_base=base
    )
    assert truncada["pode_haver_mais"] is True
    assert truncada["parcial"] is True
    assert "truncada" in truncada["parcial_motivos"][0]


def test_municipio_ambiguo_e_inexistente(base):
    ambiguo = consultas.escolas_da_cidade("Bom Jesus", caminho_base=base)
    assert "candidatos" in ambiguo
    assert len(ambiguo["candidatos"]) > 1
    assert ambiguo["fonte"]["fonte_oficial"].startswith("INEP")
    inexistente = consultas.escolas_da_cidade(
        "Cidade Que Não Existe", "ES", caminho_base=base
    )
    assert "não encontrado" in inexistente["erro"]


def test_sem_base_erro_claro_com_instrucao(tmp_path):
    resposta = consultas.escolas_da_cidade(
        "Vitória", "ES", caminho_base=tmp_path / "nao-existe.db"
    )
    assert "não existe" in resposta["erro"]
    assert "escola-da-minha-cidade-atualizar" in resposta["instrucao"]
    assert resposta["fonte"]["limitacoes"]


# ---------------------------------------------------------------- ficha


def test_ficha_por_codigo_com_ideb(base):
    resposta = consultas.ficha_da_escola(
        codigo_inep="32000001", caminho_base=base
    )
    escola = resposta["escola"]
    assert escola["nome"] == "ESCOLA MUNICIPAL ALFA"
    assert escola["alunos_por_turma"] == 25.0
    assert escola["infraestrutura"]["biblioteca"] is True
    assert escola["infraestrutura"]["laboratorio_ciencias"] is None
    serie = resposta["ideb"]["anos_iniciais"]["serie"]
    assert {ponto["ano"]: ponto["ideb"] for ponto in serie} == {
        2023: 6.4, 2025: 6.8,
    }
    assert resposta["municipio"]["codigo_ibge"] == "3205309"


def test_ficha_nome_ambiguo_devolve_candidatos(base):
    resposta = consultas.ficha_da_escola(
        nome="Escola Municipal Alfa", cidade="Vitória", uf="ES",
        caminho_base=base,
    )
    assert resposta["ambiguo"] is True
    assert resposta["total_candidatos"] == 2
    assert "nenhuma escola foi escolhida" in resposta["instrucao"]


def test_ficha_paralisada_e_sem_ideb_declarados(base):
    resposta = consultas.ficha_da_escola(
        codigo_inep="32000003", caminho_base=base
    )
    assert resposta["escola"]["situacao"] == "paralisada"
    textos = " ".join(resposta["alertas"])
    assert "não é uma escola aberta" in textos
    assert "ausência de IDEB não é zero" in textos
    assert resposta["escola"]["alunos_por_turma"] is None


# ---------------------------------------------------------------- IDEB


def test_ideb_da_cidade_serie_e_contexto(base):
    resposta = consultas.ideb_da_cidade("Vitória", "ES", caminho_base=base)
    series = {(s["etapa"], s["rede"]): s for s in resposta["series"]}
    municipal = series[("anos_iniciais", "municipal")]
    assert municipal["ultimo_ano_com_ideb"] == 2025
    assert municipal["ultimo_ideb"] == 6.5
    assert municipal["variacao_ultimo_ciclo"] == 0.3
    assert {p["ano"]: p["ideb"] for p in municipal["serie"]}[2021] is None
    cobertura = {
        item["etapa"]: item for item in resposta["cobertura_escolas"]
    }
    assert cobertura["anos_finais"]["escolas_sem_ideb_divulgado"] == 1
    assert any("não ordene" in alerta for alerta in resposta["alertas"])
    assert resposta["fonte"]["ano_ideb"] == 2025


def test_ideb_etapa_sem_ideb_e_erro_claro(base):
    resposta = consultas.ideb_da_cidade(
        "Vitória", "ES", etapa="creche", caminho_base=base
    )
    assert "não têm IDEB" in resposta["erro"]


# ---------------------------------------------------------------- infraestrutura


def test_infraestrutura_denominador_explicito(base):
    resposta = consultas.infraestrutura_escolar(
        "Vitória", "ES", caminho_base=base
    )
    assert resposta["total_escolas_em_atividade"] == 2
    itens = {item["item"]: item for item in resposta["itens"]}
    biblioteca = itens["biblioteca"]
    assert biblioteca["escolas_com"] == 1
    assert biblioteca["denominador"] == 2
    assert biblioteca["percentual"] == 50.0
    internet = itens["internet"]
    assert internet["sem_informacao"] == 1
    assert internet["denominador"] == 1  # vazio não entra no denominador
    assert internet["percentual"] == 100.0
    assert itens["acessibilidade_inexistente"]["escolas_com"] == 1


# ---------------------------------------------------------------- cobertura e servidor


def test_cobertura_com_e_sem_base(base, tmp_path):
    com_base = consultas.cobertura_e_metodologia(caminho_base=base)
    assert com_base["estado"] == "mvp_disponivel"
    assert com_base["base_local"]["anos_censo"] == [2025]
    assert com_base["ferramentas_disponiveis"] == [
        "escolas_da_cidade", "ficha_da_escola",
        "buscar_escola_por_nome", "comparar_escolas_da_familia",
        "escolas_que_avancaram_cidade",
        "escolas_sem_itens_essenciais_cidade",
        "tamanho_das_turmas_cidade",
        "inclusao_educacao_especial_cidade", "ideb_da_cidade",
        "infraestrutura_escolar", "raio_x_educacao_cidade",
        "comparar_educacao_cidades", "evolucao_ideb_cidade",
        "rendimento_escolar_cidade",
        "pressao_por_vagas_cidade", "caminho_do_aluno_cidade",
        "cobertura_e_metodologia",
    ]
    sem_base = consultas.cobertura_e_metodologia(
        caminho_base=tmp_path / "nao-existe.db"
    )
    assert sem_base["estado"] == "mvp_sem_base_local"
    assert "escola-da-minha-cidade-atualizar" in sem_base["base_local"]["instrucao"]
    assert sem_base["fonte"]["ano_censo"] == 2025


def test_servidor_cruzamento_e_exportacao(base, monkeypatch):
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", str(base))
    resposta = server.escolas_da_cidade("Vitória", "ES")
    cruzamento = resposta["cruzamento_sugerido"]
    assert cruzamento["identificador"]["valor"] == "3205309"
    assert cruzamento["projetos_irmaos"] == [
        "mcp-portal-transparencia", "preco-na-bomba-mcp", "siconfi-mcp",
    ]
    exportada = server.ideb_da_cidade("Vitória", "ES", formato="markdown")
    assert exportada["formato"] == "markdown"
    assert "Ano do IDEB: 2025" in exportada["conteudo"]
    assert "apoio_ao_projeto" not in exportada["conteudo"]
