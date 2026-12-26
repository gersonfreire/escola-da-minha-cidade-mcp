"""Testes offline de evolucao_ideb_cidade sobre a base-fixture."""

from __future__ import annotations

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import consultas, server


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    return gerar_base(tmp_path_factory.mktemp("base-evolucao"))


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    server._respostas_por_sessao.clear()
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_BASE", raising=False)
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA", raising=False)
    yield
    server._respostas_por_sessao.clear()


def _serie(resposta, etapa, rede):
    return next(
        s for s in resposta["series"] if s["etapa"] == etapa and s["rede"] == rede
    )


def test_evolucao_vitoria_serie_variacoes_e_cobertura(base):
    resposta = consultas.evolucao_ideb_cidade(
        "Vitória", "ES", caminho_base=base
    )
    assert resposta["municipio"]["codigo_ibge"] == "3205309"
    assert resposta["periodo_coberto"]["ciclos"] == [2019, 2021, 2023, 2025]
    assert any("sem ranking" in a for a in resposta["alertas"])
    assert resposta["cruzamento_sugerido"]["identificador"]["valor"] == "3205309"

    municipal = _serie(resposta, "anos_iniciais", "municipal")
    assert [p["ano"] for p in municipal["serie"]] == [2019, 2021, 2023, 2025]
    assert [p["ideb"] for p in municipal["serie"]] == [6.0, None, 6.2, 6.5]
    # Cobertura por ciclo: 2025 tem a escola Alfa com IDEB; 2019 não tem
    # linhas de escola na base-fixture, então sai indisponível, não zero.
    cobertura_2025 = municipal["serie"][-1]["cobertura_escolas"]
    assert cobertura_2025["escolas_no_arquivo"] == 1
    assert cobertura_2025["escolas_com_ideb_divulgado"] == 1
    assert cobertura_2025["percentual_com_ideb_divulgado"] == 100.0
    cobertura_2019 = municipal["serie"][0]["cobertura_escolas"]
    assert cobertura_2019["escolas_no_arquivo"] is None
    assert "não é zero" in cobertura_2019["motivo"]

    variacoes = {
        (v["ano_anterior"], v["ano"]): v
        for v in municipal["variacoes_entre_ciclos"]
    }
    # 2021 sem divulgação recusa os dois passos que o envolvem, sem
    # campo de variação; o passo 2023→2025 calcula normalmente.
    assert variacoes[(2019, 2021)]["comparavel"] is False
    assert "variacao_pontos" not in variacoes[(2019, 2021)]
    assert "não é zero" in variacoes[(2019, 2021)]["motivo_recusa"]
    assert variacoes[(2021, 2023)]["comparavel"] is False
    assert variacoes[(2023, 2025)]["comparavel"] is True
    assert variacoes[(2023, 2025)]["variacao_pontos"] == 0.3
    assert variacoes[(2023, 2025)]["cobertura_percentual"] == 100.0

    periodo = municipal["variacao_periodo"]
    assert periodo["comparavel"] is True
    assert periodo["ano_inicial_com_ideb"] == 2019
    assert periodo["ano_final_com_ideb"] == 2025
    assert periodo["variacao_pontos"] == 0.5
    assert periodo["direcao"] == "alta"
    assert periodo["ciclos_com_ideb"] == 3
    assert periodo["ciclos_sem_ideb_divulgado"] == 1
    assert any(
        "anos_iniciais/municipal 2019→2021" in motivo
        for motivo in resposta["comparabilidade"]["motivos_recusa"]
    )

    # Seção plana exportável, um registro por ciclo de cada série.
    ciclos = {
        (c["etapa"], c["rede"], c["ano"]): c for c in resposta["ciclos"]
    }
    assert ciclos[("anos_iniciais", "municipal", 2025)]["variacao_pontos"] == 0.3
    recusado = ciclos[("anos_iniciais", "municipal", 2021)]
    assert recusado["comparavel_com_ciclo_anterior"] is False
    assert "variacao_pontos" not in recusado
    assert ciclos[("anos_iniciais", "municipal", 2019)][
        "comparavel_com_ciclo_anterior"
    ] is None


def test_filtro_de_etapa_rede_e_periodo(base):
    resposta = consultas.evolucao_ideb_cidade(
        codigo_ibge="3205309",
        etapa="anos_finais",
        rede="estadual",
        ano_inicial=2021,
        ano_final=2025,
        caminho_base=base,
    )
    assert len(resposta["series"]) == 1
    serie = resposta["series"][0]
    assert [p["ideb"] for p in serie["serie"]] == [5.1, 5.2, 5.4]
    assert serie["variacao_periodo"]["variacao_pontos"] == 0.3
    # Cobertura de anos_finais em 2025: a escola Beta está no arquivo
    # sem IDEB divulgado naquele ciclo.
    cobertura = serie["serie"][-1]["cobertura_escolas"]
    assert cobertura["escolas_no_arquivo"] == 1
    assert cobertura["escolas_com_ideb_divulgado"] == 0
    assert cobertura["percentual_com_ideb_divulgado"] == 0.0


def test_periodo_sem_dois_ciclos_recusa_variacao(base):
    resposta = consultas.evolucao_ideb_cidade(
        "Vitória", "ES", etapa="ensino_medio",
        ano_inicial=2019, ano_final=2021, caminho_base=base,
    )
    serie = _serie(resposta, "ensino_medio", "estadual")
    assert [p["ideb"] for p in serie["serie"]] == [None, 4.2]
    assert serie["variacao_periodo"]["comparavel"] is False
    assert "variacao_pontos" not in serie["variacao_periodo"]


def test_validacao_de_entrada(base):
    creche = consultas.evolucao_ideb_cidade(
        "Vitória", "ES", etapa="creche", caminho_base=base
    )
    assert "só existe para" in creche["erro"]
    invertido = consultas.evolucao_ideb_cidade(
        "Vitória", "ES", ano_inicial=2025, ano_final=2019, caminho_base=base
    )
    assert "invertido" in invertido["erro"]
    ambigua = consultas.evolucao_ideb_cidade("Bom Jesus", caminho_base=base)
    assert "candidatos" in ambigua


def test_sem_base_e_erro_unico_com_instrucao(tmp_path):
    resposta = consultas.evolucao_ideb_cidade(
        "Vitória", "ES", caminho_base=tmp_path / "nao-existe.db"
    )
    assert "não existe" in resposta["erro"]
    assert "escola-da-minha-cidade-atualizar" in resposta["instrucao"]


def test_servidor_cruzamento_e_exportacao(base, monkeypatch):
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", str(base))
    resposta = server.evolucao_ideb_cidade("Vitória", "ES")
    assert resposta["cruzamento_sugerido"]["identificador"]["valor"] == "3205309"

    markdown = server.evolucao_ideb_cidade(
        "Vitória", "ES", formato="markdown"
    )
    assert markdown["formato"] == "markdown"
    assert "evolução do IDEB entre ciclos" in markdown["conteudo"]
    assert "apoio_ao_projeto" not in markdown["conteudo"]

    csv = server.evolucao_ideb_cidade("Vitória", "ES", formato="csv")
    assert csv["formato"] == "csv"
    assert "secao" in csv["conteudo"]
    assert "Ciclos" in csv["conteudo"]
