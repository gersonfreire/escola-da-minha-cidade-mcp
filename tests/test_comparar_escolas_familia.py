"""Testes offline da comparação de escolas para a família (issue #9).

Comparar 2 a 5 escolas pelo nome, com cidade/UF para desambiguar,
quadro lado a lado na ordem informada e sem ranking, perguntas para a
visita separando fato da fonte, lacuna da fonte e pergunta sugerida,
e cartão textual com anos, limites e links. Nome ambíguo devolve
candidatas e não escolhe escola sozinho; faltante nunca vira zero;
diferença só quando comparável. Responde igual sobre a base leve com
o diretório ampliado e sobre a completa; asset leve anterior à
comparação declara infraestrutura e pressão indisponíveis nessa base.
"""

from __future__ import annotations

import gzip
import shutil
import sqlite3

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import base_leve, consultas, server

ALFA = "Escola Municipal Alfa, Vitória/ES"
BETA = "Escola Estadual Beta, Vitória/ES"


@pytest.fixture(scope="module")
def base_completa(tmp_path_factory):
    return gerar_base(tmp_path_factory.mktemp("familia-completa"))


@pytest.fixture(scope="module")
def base_leve_db(tmp_path_factory, base_completa):
    diretorio = tmp_path_factory.mktemp("familia-leve")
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


def test_comparacao_lado_a_lado_nas_duas_bases(base_completa, base_leve_db):
    respostas = {}
    for caminho, tipo in ((base_completa, "completa"), (base_leve_db, "leve")):
        resposta = consultas.comparar_escolas_da_familia(
            [ALFA, BETA], caminho_base=caminho
        )
        respostas[tipo] = resposta
        assert "erro" not in resposta, resposta
        assert resposta["comparacao_disponivel"] is True
        assert resposta["fonte"]["base"]["tipo"] == tipo
        assert resposta["ano_censo"] == 2025
        assert resposta["ano_rendimento"] == 2024
        assert resposta["ordem"] == "ordem informada, sem ranking"
        # Ordem informada, nunca ordenada por qualidade.
        assert [q["codigo_inep"] for q in resposta["quadro_escolas"]] == [
            "32000001",
            "32000002",
        ]
        alfa, beta = resposta["quadro_escolas"]
        assert alfa["rede"] == "municipal"
        assert alfa["etapas"] == ["pre_escola", "anos_iniciais"]
        assert alfa["matriculas"]["total"] == 500
        assert alfa["ideb"]["anos_iniciais"]["ano"] == 2025
        assert alfa["ideb"]["anos_iniciais"]["ideb"] == 6.8
        cobertura = alfa["ideb"]["anos_iniciais"]["cobertura_municipio"]
        assert cobertura["ano"] == 2025
        assert cobertura["escolas_com_ideb_divulgado"] == 1
        rendimento = alfa["rendimento_municipio_rede"]
        assert "não é a taxa desta escola" in rendimento["escopo"]
        assert rendimento["ano"] == 2024
        assert (
            rendimento["etapas"]["anos_iniciais"]["taxa_aprovacao"] == 98.0
        )
        assert (
            alfa["infraestrutura"]["itens"]["biblioteca"]["situacao"]
            == "tem"
        )
        assert (
            alfa["infraestrutura"]["itens"]["quadra_esportes"]["situacao"]
            == "nao_tem_declarado"
        )
        assert alfa["pressao"]["alunos_por_turma"] == 25.0
        assert alfa["pressao"]["alunos_por_docente"] == 20.0
        assert "não é vaga livre" in alfa["pressao"]["metodo"]
        assert "socioeconômico" in alfa["contexto_rede"]["nota_contexto"]
        assert (
            alfa["contexto_rede"]["ideb_rede_municipio"]["anos_iniciais"][
                "ideb"
            ]
            == 6.5
        )
        # Beta: IDEB de anos finais só até 2023, dito com o ano.
        assert beta["ideb"]["anos_finais"]["ano"] == 2023
        assert beta["ideb"]["anos_finais"]["ideb"] == 5.3
        assert beta["pressao"]["alunos_por_turma"] == 32.0
        # Cruzamento sugerido pelo código IBGE, sem chamar o irmão.
        assert (
            resposta["cruzamento_sugerido"]["identificador"]["valor"]
            == "3205309"
        )
        assert "siconfi-mcp" in (
            resposta["cruzamento_sugerido"]["projetos_irmaos"]
        )

    # O quadro é o mesmo nas duas bases.
    assert (
        respostas["completa"]["quadro_escolas"]
        == respostas["leve"]["quadro_escolas"]
    )
    assert (
        respostas["completa"]["perguntas_para_visita"]
        == respostas["leve"]["perguntas_para_visita"]
    )


def test_perguntas_de_visita_e_cartao(base_leve_db):
    resposta = consultas.comparar_escolas_da_familia(
        [BETA, ALFA], caminho_base=base_leve_db
    )
    # Ordem invertida na entrada, ordem invertida no quadro.
    assert [q["nome"] for q in resposta["quadro_escolas"]] == [
        "ESCOLA ESTADUAL BETA",
        "ESCOLA MUNICIPAL ALFA",
    ]
    for da_escola in resposta["perguntas_para_visita"]:
        temas = [p["tema"] for p in da_escola["perguntas"]]
        for esperado in (
            "biblioteca",
            "laboratorios",
            "quadra_e_esporte",
            "internet",
            "acessibilidade",
            "turmas_e_vagas",
            "ideb_e_aprendizagem",
            "rendimento",
            "transporte",
            "merenda_e_rotina",
        ):
            assert esperado in temas
        for pergunta in da_escola["perguntas"]:
            assert pergunta["fato_da_fonte"]
            assert pergunta["lacuna_da_fonte"]
            assert pergunta["pergunta_sugerida"].endswith("?")
    beta_perguntas = {
        p["tema"]: p
        for p in resposta["perguntas_para_visita"][0]["perguntas"]
    }
    # Fato da fonte separado da lacuna e da pergunta.
    assert "não tem" in beta_perguntas["biblioteca"]["fato_da_fonte"]
    assert "2025" in beta_perguntas["biblioteca"]["fato_da_fonte"]
    assert "acervo" in beta_perguntas["biblioteca"]["lacuna_da_fonte"]
    assert "vaga" in beta_perguntas["turmas_e_vagas"]["lacuna_da_fonte"]
    assert "endereço" in beta_perguntas["transporte"]["fato_da_fonte"]

    cartao = resposta["cartao_textual"]
    assert "sem ranking" in cartao
    assert "Censo Escolar de 2025" in cartao
    assert "ESCOLA ESTADUAL BETA" in cartao
    assert "IDEB" in cartao and "2023" in cartao
    assert "Pergunta para a visita" in cartao
    assert "ENEM por escola" in cartao and "2015" in cartao
    assert "https://github.com/gersonfreire/escola-da-minha-cidade-mcp" in cartao
    assert "https://gersonfreire.github.io/" in cartao


def test_nome_ambiguo_devolve_candidatas(base_leve_db):
    resposta = consultas.comparar_escolas_da_familia(
        ["municipal", BETA], caminho_base=base_leve_db
    )
    assert resposta["comparacao_disponivel"] is False
    assert "quadro_escolas" not in resposta
    ambigua = resposta["resolucoes"][0]
    assert ambigua["situacao"] == "ambigua"
    assert ambigua["total_candidatas"] == 2
    assert {
        candidata["municipio"]["nome"]
        for candidata in ambigua["candidatas"]
    } == {"Vitória", "Serra"}
    assert "nenhuma foi escolhida" in ambigua["motivo"]
    assert resposta["parcial"] is True

    # Desambiguação pela cidade/UF na entrada e pelo código INEP.
    por_cidade = consultas.comparar_escolas_da_familia(
        ["Creche Municipal Gama, Serra/ES", ALFA],
        caminho_base=base_leve_db,
    )
    assert por_cidade["comparacao_disponivel"] is True
    assert por_cidade["municipios"] == [
        {"nome": "Serra", "uf": "ES", "codigo_ibge": "3205002"},
        {"nome": "Vitória", "uf": "ES", "codigo_ibge": "3205309"},
    ]
    assert len(por_cidade["cruzamentos_sugeridos"]) == 2
    # Creche não tem IDEB nem rendimento da etapa: dito com motivo.
    gama = por_cidade["quadro_escolas"][0]
    assert gama["ideb"] == {}
    assert "não têm IDEB" in gama["ideb_motivo"]

    por_codigo = consultas.comparar_escolas_da_familia(
        ["32000004", "32000001"], caminho_base=base_leve_db
    )
    assert por_codigo["comparacao_disponivel"] is True
    assert por_codigo["resolucoes"][0]["resolucao"] == "codigo_inep"

    # Cidade/UF padrão da chamada vale para as entradas sem cidade.
    padrao = consultas.comparar_escolas_da_familia(
        ["Escola Municipal Alfa", "Escola Estadual Beta"],
        cidade="Vitória",
        uf="ES",
        caminho_base=base_leve_db,
    )
    assert padrao["comparacao_disponivel"] is True


def test_nao_encontrada_repetida_e_erros(base_completa, base_leve_db):
    nao_encontrada = consultas.comparar_escolas_da_familia(
        ["Escola Inexistente Xyz", BETA], caminho_base=base_leve_db
    )
    assert nao_encontrada["comparacao_disponivel"] is False
    assert nao_encontrada["resolucoes"][0]["situacao"] == "nao_encontrada"

    # Escola paralisada não entra: pelo código, o motivo é dito.
    paralisada = consultas.comparar_escolas_da_familia(
        ["32000003", ALFA], caminho_base=base_completa
    )
    assert paralisada["comparacao_disponivel"] is False
    assert "paralisada" in paralisada["resolucoes"][0]["motivo"]

    repetida = consultas.comparar_escolas_da_familia(
        [ALFA, "32000001"], caminho_base=base_leve_db
    )
    assert repetida["comparacao_disponivel"] is False
    assert any(
        "mesma escola" in motivo
        for motivo in repetida["parcial_motivos"]
    )

    poucas = consultas.comparar_escolas_da_familia(
        [ALFA], caminho_base=base_leve_db
    )
    assert "2 a 5 escolas" in poucas["erro"]
    muitas = consultas.comparar_escolas_da_familia(
        [ALFA] * 6, caminho_base=base_leve_db
    )
    assert "2 a 5 escolas" in muitas["erro"]
    uf_ruim = consultas.comparar_escolas_da_familia(
        ["Escola Alfa, Vitória/XX", BETA], caminho_base=base_leve_db
    )
    assert "UF desconhecida" in uf_ruim["erro"]


def test_faltante_nunca_vira_zero_e_diferenca_recusada(
    base_completa, tmp_path
):
    copia = tmp_path / "completa-faltantes.db"
    shutil.copy(base_completa, copia)
    conexao = sqlite3.connect(copia)
    # Alfa sem matrículas/turmas declaradas; Beta com IDEB de anos
    # iniciais só em 2023 (Alfa tem 2025): anos diferentes recusam.
    conexao.execute(
        "UPDATE escolas SET matriculas_total = NULL, turmas = NULL "
        "WHERE codigo_inep = '32000001'"
    )
    conexao.execute(
        "INSERT INTO ideb_escola (etapa, codigo_inep, codigo_ibge, "
        "municipio, uf, nome_escola, ano, ideb) VALUES "
        "('anos_iniciais', '32000002', '3205309', 'Vitória', 'ES', "
        "'ESCOLA ESTADUAL BETA', 2023, 5.0)"
    )
    conexao.commit()
    conexao.close()

    resposta = consultas.comparar_escolas_da_familia(
        [ALFA, BETA], caminho_base=copia
    )
    alfa = resposta["quadro_escolas"][0]
    assert alfa["matriculas"]["total"] is None
    assert alfa["pressao"]["alunos_por_turma"] is None
    assert "matriculas_total" in alfa["faltantes"]
    # Infraestrutura sem informação continua sem informação.
    assert (
        alfa["infraestrutura"]["itens"]["laboratorio_informatica"][
            "situacao"
        ]
        == "sem_informacao"
    )
    assert (
        alfa["infraestrutura"]["itens"]["laboratorio_informatica"]["valor"]
        is None
    )

    diferencas = {
        d["indicador"]: d for d in resposta["diferencas_vs_primeira"]
    }
    assert diferencas["matriculas_total"]["comparavel"] is False
    assert "diferenca" not in diferencas["matriculas_total"]
    assert "nunca vira zero" in (
        diferencas["matriculas_total"]["motivo_recusa"]
    )
    ideb = diferencas["ideb_anos_iniciais"]
    assert ideb["comparavel"] is False
    assert ideb["ano_base"] == 2025
    assert ideb["ano"] == 2023
    assert "anos diferentes" in ideb["motivo_recusa"]
    assert "diferenca" not in ideb
    assert resposta["comparabilidade"]["motivos_recusa"]


def test_base_leve_antiga_declara_lacuna(base_leve_db, tmp_path):
    # Asset com diretório, mas anterior à comparação: sem as colunas
    # de docentes/turmas/infraestrutura por escola.
    antiga = tmp_path / "escolas-leve-antiga.db"
    shutil.copy(base_leve_db, antiga)
    conexao = sqlite3.connect(antiga)
    for coluna in base_leve.COLUNAS_BUSCA_COMPARACAO:
        conexao.execute(
            f"ALTER TABLE escolas_busca DROP COLUMN {coluna}"
        )
    conexao.commit()
    conexao.close()
    assert base_leve.validar_base_leve(antiga)["tipo_base"] == "leve"

    resposta = consultas.comparar_escolas_da_familia(
        [ALFA, BETA], caminho_base=antiga
    )
    assert resposta["comparacao_disponivel"] is True
    assert resposta["parcial"] is True
    alfa = resposta["quadro_escolas"][0]
    assert alfa["infraestrutura"]["disponivel"] is False
    assert "base completa" in alfa["infraestrutura"]["motivo"]
    assert alfa["pressao"]["disponivel"] is False
    assert alfa["pressao"]["alunos_por_turma"] is None
    # O resto do quadro responde: IDEB, rendimento e matrículas.
    assert alfa["ideb"]["anos_iniciais"]["ideb"] == 6.8
    assert alfa["matriculas"]["total"] == 500
    perguntas = {
        p["tema"]: p
        for p in resposta["perguntas_para_visita"][0]["perguntas"]
    }
    assert "lacuna da base" in perguntas["biblioteca"]["fato_da_fonte"]
    assert "indisponível" in resposta["cartao_textual"]

    cobertura = consultas.cobertura_e_metodologia(caminho_base=antiga)
    assert (
        cobertura["base_local"]["comparacao_escolas_completa_na_base_leve"]
        is False
    )
    assert cobertura["base_local"]["busca_por_nome_na_base_leve"] is True

    # Asset ainda mais antigo, sem o diretório: recusa com instrução,
    # como a busca por nome, sem estimar dos agregados.
    sem_diretorio = tmp_path / "escolas-leve-sem-diretorio.db"
    shutil.copy(base_leve_db, sem_diretorio)
    conexao = sqlite3.connect(sem_diretorio)
    conexao.execute("DROP TABLE escolas_busca")
    conexao.commit()
    conexao.close()
    recusa = consultas.comparar_escolas_da_familia(
        [ALFA, BETA], caminho_base=sem_diretorio
    )
    assert "diretório de busca" in recusa["erro"]
    assert recusa["fonte"]["base"]["tipo"] == "leve"


def test_exportacao_markdown_csv_com_fonte_e_limites(
    base_leve_db, monkeypatch
):
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", str(base_leve_db))
    relatorio = server.comparar_escolas_da_familia(
        [ALFA, BETA], formato="markdown"
    )
    assert "comparar escolas para a família" in relatorio["conteudo"]
    assert "ESCOLA MUNICIPAL ALFA" in relatorio["conteudo"]
    assert "Fonte oficial: INEP" in relatorio["conteudo"]
    assert "Ano do Censo Escolar: 2025" in relatorio["conteudo"]
    assert "pergunta_sugerida" in relatorio["conteudo"]
    assert "cartao_textual" in relatorio["conteudo"]
    assert "ENEM" in relatorio["conteudo"]

    planilha = server.comparar_escolas_da_familia(
        [ALFA, BETA], formato="csv"
    )
    assert planilha["conteudo"].startswith("# Fonte oficial: INEP")
    assert "secao" in planilha["conteudo"].splitlines()[10] or any(
        linha.startswith("secao,") for linha in planilha["conteudo"].splitlines()
    )
    assert "32000001" in planilha["conteudo"]

    # Nome ambíguo exportado mantém a parcialidade e as candidatas.
    ambigua = server.comparar_escolas_da_familia(
        ["municipal", BETA], formato="markdown"
    )
    assert ambigua["parcial"] is True
    assert "CRECHE MUNICIPAL GAMA" in ambigua["conteudo"]
    assert "Fonte oficial: INEP" in ambigua["conteudo"]
