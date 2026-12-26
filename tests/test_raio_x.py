"""Testes offline do raio-x da educação da cidade sobre a base-fixture."""

from __future__ import annotations

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import consultas, server


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    return gerar_base(tmp_path_factory.mktemp("base-raio-x"))


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    server._respostas_por_sessao.clear()
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_BASE", raising=False)
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA", raising=False)
    yield
    server._respostas_por_sessao.clear()


def test_raio_x_junta_as_secoes_com_anos_declarados(base):
    resposta = consultas.raio_x_educacao_cidade("Vitória", "ES", caminho_base=base)
    assert resposta["municipio"]["codigo_ibge"] == "3205309"
    assert resposta["ano_censo"] == 2025
    assert resposta["ano_ideb"] == 2025
    assert "parcial" not in resposta

    rede = resposta["rede_escolar"]
    assert rede["total_escolas_em_atividade"] == 2  # a paralisada fica fora
    assert rede["por_rede"] == {"estadual": 1, "municipal": 1}
    assert rede["por_etapa"]["anos_iniciais"]["escolas"] == 1
    assert rede["por_etapa"]["ensino_medio"]["matriculas"] == 300
    assert rede["matriculas_total"] == 1300
    assert rede["docentes_total"] == 65
    assert rede["turmas_total"] == 45
    assert rede["alunos_por_turma"] == round(1300 / 45, 2)
    assert rede["alunos_por_docente"] == 20.0
    assert "conta nas duas" in rede["razoes_metodo"]

    series = {(s["etapa"], s["rede"]): s for s in resposta["ideb"]["series"]}
    municipal = series[("anos_iniciais", "municipal")]
    assert municipal["ultimo_ideb"] == 6.5
    # Ano sem IDEB divulgado continua faltante, nunca zero.
    assert {p["ano"]: p["ideb"] for p in municipal["serie"]}[2021] is None
    cobertura = {
        item["etapa"]: item for item in resposta["ideb"]["cobertura_escolas"]
    }
    assert cobertura["anos_finais"]["escolas_sem_ideb_divulgado"] == 1

    itens = {item["item"]: item for item in resposta["infraestrutura"]["itens"]}
    assert itens["biblioteca"]["percentual"] == 50.0
    assert itens["biblioteca"]["denominador"] == 2
    assert itens["internet"]["sem_informacao"] == 1
    assert itens["internet"]["denominador"] == 1

    assert any("não ordene" in alerta for alerta in resposta["alertas"])
    assert resposta["fonte"]["ano_censo"] == 2025
    assert resposta["fonte"]["ano_ideb"] == 2025
    assert resposta["fonte"]["amostra"] == 2


def test_raio_x_sem_base_e_erro_unico_com_instrucao(tmp_path):
    resposta = consultas.raio_x_educacao_cidade(
        "Vitória", "ES", caminho_base=tmp_path / "nao-existe.db"
    )
    assert "não existe" in resposta["erro"]
    assert "escola-da-minha-cidade-atualizar" in resposta["instrucao"]
    assert resposta["fonte"]["limitacoes"]


def test_raio_x_municipio_ambiguo_devolve_candidatos(base):
    resposta = consultas.raio_x_educacao_cidade("Bom Jesus", caminho_base=base)
    assert "candidatos" in resposta
    assert len(resposta["candidatos"]) > 1


def test_raio_x_falha_numa_secao_sai_parcial(base, monkeypatch):
    original = consultas.ideb_da_cidade

    def ideb_quebrado(*args, **kwargs):
        return {"erro": "arquivo do IDEB indisponível", "fonte": {}}

    monkeypatch.setattr(consultas, "ideb_da_cidade", ideb_quebrado)
    try:
        resposta = consultas.raio_x_educacao_cidade(
            "Vitória", "ES", caminho_base=base
        )
    finally:
        monkeypatch.setattr(consultas, "ideb_da_cidade", original)
    assert resposta["parcial"] is True
    assert any("ideb" in motivo for motivo in resposta["parcial_motivos"])
    assert resposta["ideb"] == {"erro": "arquivo do IDEB indisponível"}
    # As outras seções sobrevivem inteiras.
    assert resposta["rede_escolar"]["matriculas_total"] == 1300
    assert resposta["infraestrutura"]["itens"]


def test_raio_x_servidor_cruzamento_e_exportacao(base, monkeypatch):
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", str(base))
    resposta = server.raio_x_educacao_cidade("Vitória", "ES")
    assert resposta["cruzamento_sugerido"]["identificador"]["valor"] == "3205309"

    markdown = server.raio_x_educacao_cidade("Vitória", "ES", formato="markdown")
    assert markdown["formato"] == "markdown"
    assert "raio-x da educação da cidade" in markdown["conteudo"]
    assert "Ano do Censo Escolar: 2025" in markdown["conteudo"]
    assert "apoio_ao_projeto" not in markdown["conteudo"]

    csv = server.raio_x_educacao_cidade("Vitória", "ES", formato="csv")
    assert csv["formato"] == "csv"
    assert "secao" in csv["conteudo"]
