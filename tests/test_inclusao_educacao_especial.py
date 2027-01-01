"""Testes offline da inclusão e educação especial na cidade (issue #12).

Fixture: Vitória/ES com Alfa (municipal, 500 matrículas, 20 de
educação especial — 18 em classe comum e 2 em classe exclusiva, AEE
oferecido não exclusivamente, sala de recursos) e Beta (estadual,
800 matrículas, 30 de educação especial — 20/10, AEE não oferecido,
classe especial exclusiva), mais a filial paralisada fora do
universo; Serra/ES com a creche Gama (120 matrículas, 6 de educação
especial em classe comum, AEE exclusivamente). Só agregados: nenhuma
escola nomeada, denominador pareado, ausência nunca vira zero,
paridade entre base completa e leve e parcialidade declarada no
asset leve anterior aos agregados de educação especial.
"""

from __future__ import annotations

import gzip
import shutil
import sqlite3
from pathlib import Path

import pytest
from fixtures_base import gerar_base, gerar_censo_zip

from escola_da_minha_cidade_mcp import base_leve, consultas, server
from escola_da_minha_cidade_mcp.ingestao import ler_censo


@pytest.fixture(scope="module")
def base_completa(tmp_path_factory) -> Path:
    return gerar_base(tmp_path_factory.mktemp("inclusao-completa"))


@pytest.fixture(scope="module")
def base_leve_db(tmp_path_factory, base_completa) -> Path:
    diretorio = tmp_path_factory.mktemp("inclusao-leve")
    caminho_asset = diretorio / base_leve.NOME_ASSET
    base_leve.gerar_base_leve(base_completa, caminho_asset)
    cache = diretorio / "escolas-leve.db"
    with gzip.open(caminho_asset, "rb") as entrada, cache.open(
        "wb"
    ) as saida:
        shutil.copyfileobj(entrada, saida)
    return cache


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    server._respostas_por_sessao.clear()
    for nome in (
        "ESCOLA_DA_MINHA_CIDADE_BASE",
        "ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA",
        base_leve.ENV_ATIVADA,
        base_leve.ENV_CACHE,
    ):
        monkeypatch.delenv(nome, raising=False)
    yield
    server._respostas_por_sessao.clear()


def test_ingestao_colunas_educacao_especial_e_aee(tmp_path):
    escolas, relatorio = ler_censo(gerar_censo_zip(tmp_path / "censo.zip"))
    por_codigo = {e["codigo_inep"]: e for e in escolas}
    alfa = por_codigo["32000001"]
    assert alfa["matriculas_educacao_especial"] == 20
    assert alfa["matriculas_educacao_especial_classe_comum"] == 18
    assert alfa["matriculas_educacao_especial_classe_exclusiva"] == 2
    assert alfa["matriculas_educacao_especial_anos_iniciais"] == 15
    assert alfa["docentes_educacao_especial"] == 3
    assert alfa["aee_oferta_codigo"] == 1
    assert alfa["infra_sala_recursos_aee"] == 1
    assert alfa["infra_classe_especial_exclusiva"] == 0
    assert alfa["infra_material_pedagogico_educacao_especial"] == 1
    beta = por_codigo["32000002"]
    assert beta["aee_oferta_codigo"] == 0
    assert beta["infra_classe_especial_exclusiva"] == 1
    # Origem de cada coluna nova registrada nos metadados da carga.
    origem = relatorio["origem_das_colunas"]
    assert origem["QT_MAT_ESP"].endswith("Tabela_Matricula_2025_V2.csv")
    assert origem["TP_AEE"].endswith("Tabela_Escola_2025_V2.csv")
    assert origem["QT_DOC_ESP"].endswith("Tabela_Docente_2025_V2.csv")


def test_resumo_pareado_classe_comum_aee_e_contexto(base_completa):
    resposta = consultas.inclusao_educacao_especial_cidade(
        "Vitória", "ES", caminho_base=base_completa
    )
    assert "erro" not in resposta, resposta
    assert resposta["ano_censo"] == 2025
    assert resposta["inclusao_disponivel"] is True
    # A filial paralisada não entra no universo.
    assert resposta["universo_escolas"] == 2
    resumo = resposta["resumo"]
    assert resumo["matriculas_educacao_especial"] == 50
    assert resumo["matriculas_total_pareado"] == 1300
    assert resumo["percentual_educacao_especial_sobre_total_pareado"] == 3.8
    assert resumo["cobertura_declaracao_percentual"] == 100.0
    assert resumo["escolas_com_alguma_matricula_educacao_especial"] == 2
    assert resumo["classe_comum"]["matriculas"] == 38
    assert (
        resumo["classe_comum"][
            "percentual_sobre_classe_comum_mais_exclusiva_pareado"
        ]
        == 76.0
    )
    assert resumo["classe_exclusiva"]["matriculas"] == 12
    assert (
        resumo["diferenca_classe_comum_mais_exclusiva_menos_total_pareado"]
        == 0
    )
    aee = resumo["atendimento_educacional_especializado"]
    assert aee["escolas_oferecem"] == 1
    assert aee["escolas_nao_oferecem_declarado"] == 1
    assert aee["denominador_escolas_que_declararam"] == 2
    entre = aee["entre_escolas_com_matricula_educacao_especial"]
    assert entre["escolas"] == 2
    assert entre["oferecem"] == 1
    assert entre["nao_oferecem_declarado"] == 1
    assert entre["percentual_oferecem_sobre_declararam"] == 50.0
    docentes = resumo["docentes_educacao_especial"]
    assert docentes["docentes"] == 7
    assert docentes["docentes_classe_comum"] == 5
    assert docentes["alunos_educacao_especial_por_docente_pareado"] == 7.14
    contexto = {
        item["item"]: item
        for item in resumo[
            "contexto_entre_escolas_com_matricula_educacao_especial"
        ]
    }
    assert contexto["sala_recursos_aee"]["escolas_com"] == 1
    assert contexto["sala_recursos_aee"]["denominador"] == 2
    assert contexto["acessibilidade_inexistente"]["escolas_com"] == 1
    # Por rede, na ordem neutra declarada, sem ranking.
    assert [linha["rede"] for linha in resposta["por_rede"]] == [
        "estadual",
        "municipal",
    ]
    municipal = resposta["por_rede"][1]
    assert municipal["matriculas_educacao_especial"] == 20
    # Por etapa com denominador pareado da etapa.
    etapas = {linha["etapa"]: linha for linha in resposta["por_etapa"]}
    assert etapas["anos_iniciais"]["matriculas_educacao_especial_etapa"] == 15
    assert (
        etapas["anos_iniciais"][
            "percentual_educacao_especial_etapa_sobre_matriculas_etapa_pareado"
        ]
        == 3.8
    )
    assert etapas["ensino_medio"]["matriculas_educacao_especial_etapa"] == 12
    # Etapa sem escola oferecendo: zero declarado de matrículas da
    # etapa, percentual indisponível — nunca zero inventado.
    assert etapas["creche"]["escolas_que_oferecem"] == 0
    assert (
        etapas["creche"][
            "percentual_educacao_especial_etapa_sobre_matriculas_etapa_pareado"
        ]
        is None
    )
    # Cartão, roteiro, cruzamento e limites.
    cartao = resposta["cartao_compartilhavel"]
    assert len(cartao) <= 700
    assert "50 matrículas de educação especial" in cartao
    assert "classe comum 76,0%" in cartao
    assert "Fonte: INEP" in cartao
    assert "ENEM por escola não divulgado desde 2015" in cartao
    roteiro = resposta["roteiro_perguntas_familias_conselho"]
    assert len(roteiro) == 5
    for pergunta in roteiro:
        assert pergunta["fato_da_fonte"]
        assert pergunta["lacuna_da_fonte"]
        assert pergunta["documento_a_pedir"]
        assert pergunta["pergunta_sugerida"]
    assert (
        resposta["cruzamento_sugerido"]["identificador"]["valor"]
        == "3205309"
    )
    texto = str(resposta)
    assert "ESCOLA MUNICIPAL ALFA" not in texto
    assert "ESCOLA ESTADUAL BETA" not in texto
    # Um ano só na base: evolução ausente declarada.
    assert resposta["evolucao_entre_anos"]["disponivel"] is False


def test_paridade_base_leve_e_completa(base_completa, base_leve_db):
    for argumentos in (
        {},
        {"rede": "municipal"},
        {"rede": "publica"},
        {"etapa": "anos_iniciais"},
    ):
        completa = consultas.inclusao_educacao_especial_cidade(
            "Vitória", "ES", caminho_base=base_completa, **argumentos
        )
        leve = consultas.inclusao_educacao_especial_cidade(
            "Vitória", "ES", caminho_base=base_leve_db, **argumentos
        )
        assert leve["fonte"]["base"]["tipo"] == "leve"
        for campo in (
            "resumo",
            "por_rede",
            "por_etapa",
            "universo_escolas",
            "cartao_compartilhavel",
        ):
            assert completa[campo] == leve[campo], (argumentos, campo)
    # Serra: AEE exclusivamente e classe comum 100% do pareado.
    serra = consultas.inclusao_educacao_especial_cidade(
        "Serra", "ES", caminho_base=base_leve_db
    )
    assert serra["resumo"]["matriculas_educacao_especial"] == 6
    aee = serra["resumo"]["atendimento_educacional_especializado"]
    assert aee["escolas_oferecem_exclusivamente"] == 1
    assert (
        serra["resumo"]["classe_comum"][
            "percentual_sobre_classe_comum_mais_exclusiva_pareado"
        ]
        == 100.0
    )


def test_asset_leve_anterior_parcialidade_declarada(
    tmp_path, base_leve_db
):
    # Asset anterior à inclusão: sem as colunas agregadas novas.
    cache = tmp_path / "escolas-leve-antiga.db"
    shutil.copy(base_leve_db, cache)
    conexao = sqlite3.connect(cache)
    for coluna in base_leve.COLUNAS_AGREGADO_INCLUSAO:
        conexao.execute(
            f"ALTER TABLE escolas_municipio DROP COLUMN {coluna}"
        )
    for item in base_leve.ITENS_INFRA_INCLUSAO:
        for sufixo in ("com", "sem", "sem_informacao"):
            conexao.execute(
                f"ALTER TABLE escolas_municipio DROP COLUMN "
                f"infra_{item}_{sufixo}"
            )
        conexao.execute(
            f"ALTER TABLE escolas_busca DROP COLUMN infra_{item}"
        )
    conexao.commit()
    conexao.close()

    resposta = consultas.inclusao_educacao_especial_cidade(
        "Vitória", "ES", caminho_base=cache
    )
    assert "erro" not in resposta, resposta
    assert resposta["inclusao_disponivel"] is False
    assert resposta["parcial"] is True
    assert resposta["universo_escolas"] == 2
    resumo = resposta["resumo"]
    assert resumo["matriculas_educacao_especial"] is None
    assert resumo["percentual_educacao_especial_sobre_total_pareado"] is None
    assert "motivo_indisponivel" in resumo
    # O contexto de acessibilidade que o agregado antigo já traz
    # continua respondendo, com denominador.
    contexto = {i["item"]: i for i in resumo["contexto_acessibilidade"]}
    assert contexto["banheiro_acessivel"]["disponivel_na_base"] is True
    assert contexto["sala_recursos_aee"]["disponivel_na_base"] is False
    assert contexto["sala_recursos_aee"]["percentual"] is None
    assert "indisponíveis" in resposta["cartao_compartilhavel"]
    cobertura = consultas.cobertura_e_metodologia(caminho_base=cache)
    assert cobertura["base_local"]["inclusao_completa_na_base_leve"] is False
    # Infraestrutura também declara o item novo indisponível, sem quebrar.
    infra = consultas.infraestrutura_escolar(
        "Vitória", "ES", caminho_base=cache
    )
    itens = {i["item"]: i for i in infra["itens"]}
    assert itens["sala_recursos_aee"]["disponivel_na_base"] is False
    assert itens["sala_recursos_aee"]["percentual"] is None
    assert itens["biblioteca"]["disponivel_na_base"] is True


def test_base_completa_antiga_erro_claro(tmp_path, base_completa):
    antiga = tmp_path / "escolas-antiga.db"
    shutil.copy(base_completa, antiga)
    conexao = sqlite3.connect(antiga)
    for coluna in (
        "matriculas_educacao_especial",
        "matriculas_educacao_especial_classe_comum",
        "matriculas_educacao_especial_classe_exclusiva",
        "aee_oferta_codigo",
    ):
        conexao.execute(f"ALTER TABLE escolas DROP COLUMN {coluna}")
    conexao.commit()
    conexao.close()
    resposta = consultas.inclusao_educacao_especial_cidade(
        "Vitória", "ES", caminho_base=antiga
    )
    assert "erro" in resposta
    assert "educação especial" in resposta["erro"]
    assert "escola-da-minha-cidade-atualizar" in resposta["instrucao"]
    assert "fonte" in resposta


def test_faltante_nunca_vira_zero_e_cobertura_baixa(tmp_path, base_completa):
    base = tmp_path / "escolas-faltante.db"
    shutil.copy(base_completa, base)
    conexao = sqlite3.connect(base)
    # Beta sem declaração de educação especial nem de AEE.
    conexao.execute(
        "UPDATE escolas SET matriculas_educacao_especial = NULL, "
        "matriculas_educacao_especial_classe_comum = NULL, "
        "matriculas_educacao_especial_classe_exclusiva = NULL, "
        "aee_oferta_codigo = NULL WHERE codigo_inep = '32000002'"
    )
    conexao.commit()
    conexao.close()
    resposta = consultas.inclusao_educacao_especial_cidade(
        "Vitória", "ES", caminho_base=base
    )
    resumo = resposta["resumo"]
    # Soma só a declarada; a sem declaração é contada, não vira zero.
    assert resumo["matriculas_educacao_especial"] == 20
    assert (
        resumo["escolas_sem_declaracao_matriculas_educacao_especial"] == 1
    )
    assert resumo["cobertura_declaracao_percentual"] == 50.0
    assert resumo["matriculas_total_pareado"] == 500
    assert resumo["percentual_educacao_especial_sobre_total_pareado"] == 4.0
    aee = resumo["atendimento_educacional_especializado"]
    assert aee["escolas_sem_informacao"] == 1
    assert aee["denominador_escolas_que_declararam"] == 1


def test_exportacao_e_servidor(base_completa, monkeypatch):
    monkeypatch.setenv(
        "ESCOLA_DA_MINHA_CIDADE_BASE", str(base_completa)
    )
    resposta = server.inclusao_educacao_especial_cidade("Vitória", "ES")
    assert resposta["resumo"]["matriculas_educacao_especial"] == 50
    assert "cruzamento_sugerido" in resposta
    markdown = server.inclusao_educacao_especial_cidade(
        "Vitória", "ES", formato="markdown"
    )
    assert "inclusão e educação especial" in markdown["conteudo"]
    assert "Fonte oficial: INEP" in markdown["conteudo"]
    csv = server.inclusao_educacao_especial_cidade(
        "Vitória", "ES", formato="csv"
    )
    assert "matriculas_educacao_especial" in csv["conteudo"]
    # Cidade desconhecida: erro claro com fonte, sem número inventado.
    erro = consultas.inclusao_educacao_especial_cidade(
        "Cidade Que Não Existe", "ES", caminho_base=base_completa
    )
    assert "erro" in erro and "fonte" in erro
    assert "resumo" not in erro
