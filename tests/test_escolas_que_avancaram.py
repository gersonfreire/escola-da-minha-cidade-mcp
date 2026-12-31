"""Testes offline das escolas que avançaram na cidade (issue #10).

Avanço e queda de IDEB entre os dois ciclos mais recentes com
divulgação, por etapa e rede, sempre com cobertura e denominador
explícitos (comparáveis, excluídas e motivo), rendimento do
município/rede e infraestrutura ao lado, contexto da rede no mesmo
período, cartão compartilhável e roteiro para o conselho escolar —
sem ranking de qualidade nem recomendação de matrícula. Ausência
de IDEB nunca vira zero nem queda; cobertura abaixo do limiar
declarado gera alerta. Responde igual sobre a base leve com o
diretório ampliado (IDEB dos dois ciclos por escola) e sobre a
completa; asset leve anterior declara a parcialidade e não calcula
avanço nenhum a partir do agregado.
"""

from __future__ import annotations

import gzip
import shutil
import sqlite3

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import base_leve, consultas, server

# Escolas acrescentadas à fixture de Vitória/ES, além da Alfa
# (municipal, anos iniciais, IDEB 6,4 em 2023 -> 6,8 em 2025) e da
# Beta (estadual, anos finais só até 2023 e médio 4,5 -> 4,7):
# (código, nome, rede, matrículas por etapa, IDEB por etapa/ano)
_ESCOLAS_EXTRA = [
    ("32000011", "ESCOLA MUNICIPAL DELTA", "municipal",
     {"matriculas_anos_iniciais": 300},
     {("anos_iniciais", 2023): 5.0, ("anos_iniciais", 2025): 5.9}),
    ("32000012", "ESCOLA MUNICIPAL EPSILON", "municipal",
     {"matriculas_anos_iniciais": 200},
     {("anos_iniciais", 2023): 6.0, ("anos_iniciais", 2025): 5.5}),
    ("32000013", "ESCOLA MUNICIPAL ZETA", "municipal",
     {"matriculas_anos_iniciais": 150},
     {("anos_iniciais", 2025): 6.1}),
    ("32000014", "ESCOLA MUNICIPAL ETA", "municipal",
     {"matriculas_anos_iniciais": 100},
     {("anos_iniciais", 2023): 5.8}),
    ("32000015", "ESCOLA MUNICIPAL THETA", "municipal",
     {"matriculas_anos_iniciais": 100}, {}),
    ("32000016", "ESCOLA ESTADUAL IOTA", "estadual",
     {"matriculas_anos_iniciais": 250},
     {("anos_iniciais", 2023): 5.2, ("anos_iniciais", 2025): 5.2}),
    ("32000017", "ESCOLA ESTADUAL KAPPA", "estadual",
     {"matriculas_anos_finais": 300},
     {("anos_finais", 2023): 4.8, ("anos_finais", 2025): 5.1}),
    ("32000018", "ESCOLA MUNICIPAL LAMBDA", "municipal",
     {"matriculas_anos_finais": 200}, {}),
    ("32000019", "ESCOLA MUNICIPAL MU", "municipal",
     {"matriculas_anos_finais": 200}, {}),
]


def _enriquecer_base(caminho) -> None:
    """Acrescenta avanço, queda, ausência e cobertura baixa à fixture."""
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row
    modelo = dict(
        conexao.execute(
            "SELECT * FROM escolas WHERE codigo_inep = '32000001'"
        ).fetchone()
    )
    colunas = list(modelo)
    for codigo, nome, rede, matriculas, ideb in _ESCOLAS_EXTRA:
        escola = dict(modelo)
        escola.update(
            codigo_inep=codigo,
            nome=nome,
            rede=rede,
            matriculas_total=sum(matriculas.values()),
            matriculas_creche=None,
            matriculas_pre_escola=None,
            matriculas_anos_iniciais=None,
            matriculas_anos_finais=None,
            matriculas_ensino_medio=None,
            matriculas_eja=None,
        )
        escola.update(matriculas)
        conexao.execute(
            f"INSERT INTO escolas ({', '.join(colunas)}) "
            f"VALUES ({', '.join('?' for _coluna in colunas)})",
            [escola[coluna] for coluna in colunas],
        )
        for (etapa, ano), valor in ideb.items():
            conexao.execute(
                "INSERT INTO ideb_escola (etapa, codigo_inep, "
                "nome_escola, codigo_ibge, municipio, uf, rede, ano, "
                "ideb, indicador_rendimento, nota_saeb_media) "
                "VALUES (?, ?, ?, '3205309', 'Vitória', 'ES', ?, ?, ?, "
                "NULL, NULL)",
                (etapa, codigo, nome, rede, ano, valor),
            )
    # Linhas sem IDEB divulgado também existem no arquivo oficial:
    # a ausência é registrada, nunca zero.
    conexao.execute(
        "INSERT INTO ideb_escola (etapa, codigo_inep, nome_escola, "
        "codigo_ibge, municipio, uf, rede, ano, ideb, "
        "indicador_rendimento, nota_saeb_media) VALUES "
        "('anos_iniciais', '32000015', 'ESCOLA MUNICIPAL THETA', "
        "'3205309', 'Vitória', 'ES', 'municipal', 2025, NULL, NULL, NULL)"
    )
    conexao.commit()
    conexao.close()


@pytest.fixture(scope="module")
def base_completa(tmp_path_factory):
    caminho = gerar_base(tmp_path_factory.mktemp("avanco-completa"))
    _enriquecer_base(caminho)
    return caminho


@pytest.fixture(scope="module")
def base_leve_db(tmp_path_factory, base_completa):
    diretorio = tmp_path_factory.mktemp("avanco-leve")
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


def _secao(resposta, etapa):
    return next(s for s in resposta["etapas"] if s["etapa"] == etapa)


def test_avanco_queda_e_denominador_nas_duas_bases(
    base_completa, base_leve_db
):
    respostas = {}
    for caminho, tipo in ((base_completa, "completa"), (base_leve_db, "leve")):
        resposta = consultas.escolas_que_avancaram_cidade(
            "Vitória", "ES", etapa="anos_iniciais", caminho_base=caminho
        )
        respostas[tipo] = resposta
        assert "erro" not in resposta, resposta
        assert resposta["comparacao_disponivel"] is True
        assert resposta["fonte"]["base"]["tipo"] == tipo
        assert resposta["municipio"]["codigo_ibge"] == "3205309"
        assert (
            resposta["cruzamento_sugerido"]["identificador"]["valor"]
            == "3205309"
        )
        secao = _secao(resposta, "anos_iniciais")
        assert secao["ciclos_comparados"]["ano_anterior"] == 2023
        assert secao["ciclos_comparados"]["ano_atual"] == 2025
        # Denominador explícito: 7 no universo, 4 comparáveis e
        # 3 excluídas, uma por motivo de ausência.
        denominador = secao["denominador"]
        assert denominador["escolas_no_universo"] == 7
        assert denominador["escolas_comparaveis"] == 4
        assert denominador["escolas_excluidas"] == 3
        motivos = {
            item["motivo"]: item["escolas"]
            for item in denominador["excluidas_por_motivo"]
        }
        assert motivos == {
            "sem_ideb_ciclo_anterior": 1,
            "sem_ideb_ciclo_atual": 1,
            "sem_ideb_nos_dois_ciclos": 1,
        }
        for item in denominador["excluidas_por_motivo"]:
            assert "nunca" in item["explicacao"]
        cobertura = secao["cobertura"]
        assert cobertura["percentual_comparaveis"] == 57.1
        assert cobertura["limiar_percentual_declarado"] == 50.0
        assert cobertura["abaixo_do_limiar"] is False
        # Maior avanço primeiro, só pela variação — sem ranking.
        avancaram = secao["escolas_que_avancaram"]
        assert [e["codigo_inep"] for e in avancaram] == [
            "32000011",  # Delta +0,9
            "32000001",  # Alfa +0,4
        ]
        assert avancaram[0]["variacao_pontos"] == 0.9
        assert avancaram[0]["ideb_anterior"] == {"ano": 2023, "ideb": 5.0}
        assert avancaram[0]["ideb_atual"] == {"ano": 2025, "ideb": 5.9}
        assert "não é ranking de qualidade" in secao["ordem"]
        # Queda listada com o mesmo cuidado; estável contada.
        queda = secao["escolas_com_queda"]
        assert [e["codigo_inep"] for e in queda] == ["32000012"]
        assert queda[0]["variacao_pontos"] == -0.5
        assert secao["contagens"]["avancaram"] == 2
        assert secao["contagens"]["cairam"] == 1
        assert secao["contagens"]["estaveis"] == 1
        assert (
            secao["contagens"]["percentual_que_avancou_entre_comparaveis"]
            == 50.0
        )
        # Rendimento e infraestrutura ao lado do avanço.
        delta = avancaram[0]
        rendimento = delta["rendimento_municipio_rede"]
        assert "não é a taxa desta escola" in rendimento["escopo"]
        assert rendimento["ano"] == 2024
        assert rendimento["taxa_aprovacao"] == 98.0
        infra = delta["infraestrutura_resumida"]
        assert infra["disponivel"] is True
        assert infra["itens"]["biblioteca"] == "tem"
        # Contexto da rede no mesmo período: municipal 6,2 -> 6,5.
        contexto = delta["contexto_rede"]
        assert contexto["rede"] == "municipal"
        assert contexto["comparavel"] is True
        assert contexto["variacao_pontos"] == 0.3
        # Rede estadual sem IDEB municipal em 2023: variação da
        # rede recusada com motivo, nunca calculada por fora.
        contextos = {c["rede"]: c for c in secao["contexto_redes"]}
        assert contextos["estadual"]["comparavel"] is False
        assert "motivo_recusa" in contextos["estadual"]
        assert "variacao_pontos" not in contextos["estadual"]

    # As seções são as mesmas nas duas bases.
    assert respostas["completa"]["etapas"] == respostas["leve"]["etapas"]
    assert (
        respostas["completa"]["escolas_listadas"]
        == respostas["leve"]["escolas_listadas"]
    )


def test_cobertura_baixa_gera_alerta(base_leve_db):
    resposta = consultas.escolas_que_avancaram_cidade(
        "Vitória", "ES", etapa="anos_finais", caminho_base=base_leve_db
    )
    secao = _secao(resposta, "anos_finais")
    # Beta sem 2025, Lambda e Mu sem nenhum ciclo: 1 de 4.
    assert secao["denominador"]["escolas_no_universo"] == 4
    assert secao["denominador"]["escolas_comparaveis"] == 1
    assert secao["cobertura"]["percentual_comparaveis"] == 25.0
    assert secao["cobertura"]["abaixo_do_limiar"] is True
    assert any(
        "Cobertura baixa" in alerta for alerta in resposta["alertas"]
    )
    assert any(
        "Poucas escolas comparáveis" in alerta
        for alerta in resposta["alertas"]
    )
    assert [e["codigo_inep"] for e in secao["escolas_que_avancaram"]] == [
        "32000017"
    ]


def test_todas_as_etapas_cartao_e_roteiro_conselho(base_leve_db):
    resposta = consultas.escolas_que_avancaram_cidade(
        "Vitória", "ES", caminho_base=base_leve_db
    )
    assert [s["etapa"] for s in resposta["etapas"]] == [
        "anos_iniciais",
        "anos_finais",
        "ensino_medio",
    ]
    # Ensino médio: Beta 4,5 -> 4,7, universo de uma escola só.
    medio = _secao(resposta, "ensino_medio")
    assert medio["denominador"]["escolas_no_universo"] == 1
    assert medio["escolas_que_avancaram"][0]["variacao_pontos"] == 0.2

    cartao = resposta["cartao_compartilhavel"]
    assert "Vitória/ES" in cartao
    assert "sem ranking" in cartao
    assert "2023" in cartao and "2025" in cartao
    assert "Cobertura:" in cartao and "4 de 7" in cartao
    assert "ENEM por escola" in cartao and "2015" in cartao
    assert "endereço" in cartao
    assert "Fonte: INEP" in cartao
    assert "https://github.com/gersonfreire/escola-da-minha-cidade-mcp" in cartao
    assert "https://gersonfreire.github.io/" in cartao

    roteiro = resposta["roteiro_conselho_escolar"]
    temas = [pergunta["tema"] for pergunta in roteiro]
    for esperado in (
        "cobertura_e_denominador",
        "participacao_e_contexto",
        "rendimento_e_fluxo",
        "infraestrutura_e_condicoes",
        "queda_sem_culpa",
        "sustentabilidade_e_transparencia",
    ):
        assert esperado in temas
    for pergunta in roteiro:
        assert pergunta["fato_da_fonte"]
        assert pergunta["lacuna_da_fonte"]
        assert pergunta["pergunta_sugerida"].endswith("?")
    # Nenhuma recomendação de matrícula em lugar nenhum.
    texto = str(resposta)
    assert "recomenda matrícula" in texto  # só na negação declarada
    assert "melhor escola" not in texto


def test_filtro_de_rede_e_limite(base_completa):
    resposta = consultas.escolas_que_avancaram_cidade(
        codigo_ibge="3205309",
        etapa="anos_iniciais",
        rede="municipal",
        limite=1,
        caminho_base=base_completa,
    )
    secao = _secao(resposta, "anos_iniciais")
    assert secao["denominador"]["escolas_no_universo"] == 6
    assert secao["denominador"]["escolas_comparaveis"] == 3
    assert len(secao["escolas_que_avancaram"]) == 1
    assert secao["retornadas"]["pode_haver_mais_avancaram"] is True
    assert secao["contagens"]["avancaram"] == 2


def test_etapa_sem_ideb_e_erro_claro(base_leve_db):
    resposta = consultas.escolas_que_avancaram_cidade(
        "Vitória", "ES", etapa="creche", caminho_base=base_leve_db
    )
    assert "IDEB só existe" in resposta["erro"]
    assert resposta["fonte"]["fonte_oficial"].startswith("INEP")


def test_asset_leve_anterior_declara_parcialidade(
    tmp_path, base_leve_db
):
    # Asset publicado antes desta ferramenta: diretório sem o IDEB
    # do ciclo anterior por escola.
    antiga = tmp_path / "escolas-leve-antiga.db"
    shutil.copy(base_leve_db, antiga)
    conexao = sqlite3.connect(antiga)
    for coluna in base_leve.COLUNAS_BUSCA_AVANCO:
        conexao.execute(
            f"ALTER TABLE escolas_busca DROP COLUMN {coluna}"
        )
    conexao.commit()
    conexao.close()

    resposta = consultas.escolas_que_avancaram_cidade(
        "Vitória", "ES", etapa="anos_iniciais", caminho_base=antiga
    )
    assert "erro" not in resposta, resposta
    assert resposta["comparacao_disponivel"] is False
    assert resposta["parcial"] is True
    assert resposta["escolas_listadas"] == []
    secao = _secao(resposta, "anos_iniciais")
    # Denominador conhecido responde; comparáveis indisponíveis,
    # nunca zero, e avanço nenhum calculado do agregado.
    assert secao["denominador"]["escolas_no_universo"] == 7
    assert secao["denominador"]["escolas_comparaveis"] is None
    assert secao["cobertura"]["percentual_comparaveis"] is None
    assert secao["escolas_que_avancaram"] == []
    assert any(
        "anterior a esta ferramenta" in alerta
        for alerta in resposta["alertas"]
    )
    assert "parcialidade declarada" in resposta["cartao_compartilhavel"]


def test_exportacao_markdown_e_csv_com_fonte_e_parcialidade(
    monkeypatch, base_leve_db
):
    monkeypatch.setenv(
        "ESCOLA_DA_MINHA_CIDADE_BASE", str(base_leve_db)
    )
    markdown = server.escolas_que_avancaram_cidade(
        "Vitória", "ES", etapa="anos_finais", formato="markdown"
    )
    assert markdown["formato"] == "markdown"
    assert markdown["parcial"] is True  # cobertura baixa declarada
    conteudo = markdown["conteudo"]
    assert conteudo.startswith(
        "# Escola da Minha Cidade — escolas que avançaram"
    )
    assert "Fonte oficial: INEP" in conteudo
    assert "Base utilizada: leve" in conteudo
    assert "Cobertura baixa" in conteudo
    assert "apoio_ao_projeto" not in conteudo

    csv_saida = server.escolas_que_avancaram_cidade(
        "Vitória", "ES", etapa="anos_iniciais", formato="csv"
    )
    assert csv_saida["formato"] == "csv"
    linhas = csv_saida["conteudo"].splitlines()
    assert linhas[0].startswith("# Fonte oficial: INEP")
    cabecalho = next(
        linha for linha in linhas if not linha.startswith("#")
    )
    assert cabecalho.startswith("secao,")
    assert any(
        linha.startswith("Escolas listadas,") for linha in linhas
    )
    assert any("32000011" in linha for linha in linhas)
