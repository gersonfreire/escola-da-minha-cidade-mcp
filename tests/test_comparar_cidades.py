"""Testes offline de comparar_educacao_cidades sobre a base-fixture."""

from __future__ import annotations

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import consultas, server


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    return gerar_base(tmp_path_factory.mktemp("base-comparar"))


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    server._respostas_por_sessao.clear()
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_BASE", raising=False)
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA", raising=False)
    yield
    server._respostas_por_sessao.clear()


def test_compara_vitoria_e_serra_mesmo_ano_sem_ranking(base):
    resposta = consultas.comparar_educacao_cidades(
        ["Vitória/ES", "3205002"], caminho_base=base
    )
    assert [m["nome"] for m in resposta["municipios"]] == ["Vitória", "Serra"]
    assert resposta["ano_censo"] == 2025
    assert resposta["ano_ideb"] == 2025
    assert "parcial" not in resposta

    resumo = {linha["cidade"]: linha for linha in resposta["resumo_por_cidade"]}
    assert resumo["Vitória"]["total_escolas_em_atividade"] == 2
    assert resumo["Vitória"]["matriculas_total"] == 1300
    assert resumo["Vitória"]["docentes_total"] == 65
    assert resumo["Serra"]["total_escolas_em_atividade"] == 1
    assert resumo["Serra"]["matriculas_total"] == 120
    assert resumo["Serra"]["alunos_por_turma"] == 20.0
    # Porte muito diferente é declarado (1300 contra 120 matrículas).
    assert any("Porte muito diferente" in a for a in resposta["alertas"])
    assert any("sem ranking" in a for a in resposta["alertas"])

    rede = {
        (linha["cidade"], linha["dimensao"], linha["chave"]): linha
        for linha in resposta["rede_por_cidade"]
    }
    assert rede[("Vitória", "rede", "municipal")]["escolas"] == 1
    assert rede[("Serra", "etapa", "creche")]["matriculas"] == 120

    ideb = {
        (linha["cidade"], linha["etapa"], linha["rede"]): linha
        for linha in resposta["ideb_por_cidade"]
    }
    assert ideb[("Vitória", "anos_iniciais", "municipal")]["ideb"] == 6.5
    assert ideb[("Serra", "anos_iniciais", "municipal")]["ideb"] == 6.1
    assert ideb[("Vitória", "anos_iniciais", "municipal")][
        "escolas_com_ideb_divulgado"
    ] == 1

    infra = {
        (linha["cidade"], linha["item"]): linha
        for linha in resposta["infraestrutura_por_cidade"]
    }
    assert infra[("Vitória", "biblioteca")]["percentual"] == 50.0
    assert infra[("Vitória", "biblioteca")]["denominador"] == 2
    assert infra[("Serra", "biblioteca")]["percentual"] == 100.0
    assert infra[("Vitória", "internet")]["sem_informacao"] == 1

    diferencas = {d["indicador"]: d for d in resposta["diferencas_vs_base"]}
    assert diferencas["matriculas_total"]["comparavel"] is True
    assert diferencas["matriculas_total"]["diferenca"] == -1180
    assert diferencas["ideb_anos_iniciais_municipal"]["diferenca_pontos"] == -0.4
    biblioteca = diferencas["infraestrutura_biblioteca_percentual"]
    assert biblioteca["diferenca_pontos_percentuais"] == 50.0
    assert biblioteca["denominador_base"] == 2
    assert resposta["comparabilidade"]["mesmo_ano_censo"] is True
    assert resposta["fonte"]["ano_censo"] == 2025
    assert resposta["fonte"]["amostra"] == 3


def test_ideb_sem_divulgacao_no_ano_recusa_diferenca(base):
    # Em 2021 a rede municipal de Vitória não tem IDEB divulgado na fixture.
    resposta = consultas.comparar_educacao_cidades(
        ["Vitória/ES", "Serra/ES"], ano_ideb=2021, caminho_base=base
    )
    assert resposta["ano_ideb"] == 2021
    diferencas = {d["indicador"]: d for d in resposta["diferencas_vs_base"]}
    registro = diferencas["ideb_anos_iniciais_municipal"]
    assert registro["comparavel"] is False
    assert registro["valor_base"] is None
    assert "diferenca_pontos" not in registro
    assert "não é zero" in registro["motivo_recusa"]
    assert any(
        "ideb_anos_iniciais_municipal" in motivo
        for motivo in resposta["comparabilidade"]["motivos_recusa"]
    )
    # Os absolutos continuam: Serra tem o valor de 2021.
    ideb = {
        (linha["cidade"], linha["etapa"], linha["rede"]): linha
        for linha in resposta["ideb_por_cidade"]
    }
    assert ideb[("Serra", "anos_iniciais", "municipal")]["ideb"] == 5.9


def test_validacao_de_entrada(base):
    uma = consultas.comparar_educacao_cidades(["Vitória/ES"], caminho_base=base)
    assert "2 a 5 cidades" in uma["erro"]
    repetida = consultas.comparar_educacao_cidades(
        ["Vitória/ES", "3205309"], caminho_base=base
    )
    assert "repetida" in repetida["erro"]
    ambigua = consultas.comparar_educacao_cidades(
        ["Bom Jesus", "Vitória/ES"], caminho_base=base
    )
    assert "candidatos" in ambigua
    assert len(ambigua["candidatos"]) > 1


def test_sem_base_e_erro_unico_com_instrucao(tmp_path):
    resposta = consultas.comparar_educacao_cidades(
        ["Vitória/ES", "Serra/ES"], caminho_base=tmp_path / "nao-existe.db"
    )
    assert "não existe" in resposta["erro"]
    assert "escola-da-minha-cidade-atualizar" in resposta["instrucao"]


def test_servidor_cruzamentos_e_exportacao(base, monkeypatch):
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", str(base))
    resposta = server.comparar_educacao_cidades(["Vitória/ES", "Serra/ES"])
    assert resposta["cruzamento_sugerido"]["identificador"]["valor"] == "3205309"
    assert [
        c["identificador"]["valor"] for c in resposta["cruzamentos_sugeridos"]
    ] == ["3205309", "3205002"]

    markdown = server.comparar_educacao_cidades(
        ["Vitória/ES", "Serra/ES"], formato="markdown"
    )
    assert markdown["formato"] == "markdown"
    assert "comparar a educação entre cidades" in markdown["conteudo"]
    assert "Ano do Censo Escolar: 2025" in markdown["conteudo"]
    assert "apoio_ao_projeto" not in markdown["conteudo"]

    csv = server.comparar_educacao_cidades(
        ["Vitória/ES", "Serra/ES"], formato="csv"
    )
    assert csv["formato"] == "csv"
    assert "secao" in csv["conteudo"]
    assert "Resumo por cidade" in csv["conteudo"]
