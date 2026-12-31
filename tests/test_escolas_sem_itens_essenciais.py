"""Testes offline das escolas sem itens essenciais na cidade (issue #11).

Lista citável por item da lista declarada, sempre com denominador
(universo, declararam, sem o item e cobertura de declaração), escola
que declarou não ter separada da sem declaração — ausência de
declaração nunca vira "não tem" —, filtro por rede/etapa/item, por
rede e por etapa, cartão compartilhável e roteiro de cobrança para
secretaria/conselho (fato da fonte, lacuna da fonte e documento a
pedir), sem ranking de qualidade nem recomendação de matrícula.
Responde igual sobre a base leve com infraestrutura por escola e
sobre a completa; asset leve anterior declara a parcialidade, mantém
o denominador do agregado e não nomeia escola nenhuma a partir dele.
"""

from __future__ import annotations

import gzip
import shutil
import sqlite3

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import base_leve, consultas, server
from escola_da_minha_cidade_mcp.ingestao import COLUNAS_INFRAESTRUTURA

# Escolas acrescentadas à fixture de Vitória/ES, além da Alfa
# (municipal, anos iniciais: biblioteca e internet declaradas, sem
# quadra, acessibilidade com recurso) e da Beta (estadual, anos
# finais e médio: sem biblioteca declarada, internet sem declaração,
# nenhum recurso de acessibilidade). A Alfa Filial está paralisada e
# nunca entra. (código, nome, rede, matrículas por etapa, infra)
_ESCOLAS_EXTRA = [
    ("32000021", "ESCOLA MUNICIPAL DELTA", "municipal",
     {"matriculas_anos_iniciais": 300},
     {"infra_biblioteca": 0, "infra_internet": 0,
      "infra_quadra_esportes": 0, "infra_laboratorio_informatica": 0,
      "infra_laboratorio_ciencias": 0, "infra_banda_larga": 0,
      "infra_agua_potavel": 1, "infra_banheiro_acessivel": 0,
      "infra_acessibilidade_inexistente": 1}),
    ("32000022", "ESCOLA MUNICIPAL EPSILON", "municipal",
     {"matriculas_anos_iniciais": 200},
     {"infra_quadra_esportes": 1}),
    ("32000023", "ESCOLA ESTADUAL ZETA", "estadual",
     {"matriculas_ensino_medio": 250},
     {"infra_biblioteca": 0, "infra_internet": 1,
      "infra_quadra_esportes": 0, "infra_agua_potavel": 0,
      "infra_banheiro_acessivel": 1,
      "infra_acessibilidade_inexistente": 0}),
]


def _enriquecer_base(caminho) -> None:
    """Acrescenta 'não tem declarado' e 'sem declaração' à fixture."""
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row
    modelo = dict(
        conexao.execute(
            "SELECT * FROM escolas WHERE codigo_inep = '32000001'"
        ).fetchone()
    )
    colunas = list(modelo)
    for codigo, nome, rede, matriculas, infra in _ESCOLAS_EXTRA:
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
        for item in COLUNAS_INFRAESTRUTURA:
            escola[f"infra_{item}"] = None
        escola.update(infra)
        conexao.execute(
            f"INSERT INTO escolas ({', '.join(colunas)}) "
            f"VALUES ({', '.join('?' for _coluna in colunas)})",
            [escola[coluna] for coluna in colunas],
        )
    conexao.commit()
    conexao.close()


@pytest.fixture(scope="module")
def base_completa(tmp_path_factory):
    caminho = gerar_base(tmp_path_factory.mktemp("essenciais-completa"))
    _enriquecer_base(caminho)
    return caminho


@pytest.fixture(scope="module")
def base_leve_db(tmp_path_factory, base_completa):
    diretorio = tmp_path_factory.mktemp("essenciais-leve")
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


def _item(resposta, item):
    return next(s for s in resposta["itens"] if s["item"] == item)


def test_denominador_e_ausencia_nas_duas_bases(
    base_completa, base_leve_db
):
    respostas = {}
    for caminho, tipo in ((base_completa, "completa"), (base_leve_db, "leve")):
        resposta = consultas.escolas_sem_itens_essenciais_cidade(
            "Vitória", "ES", caminho_base=caminho
        )
        respostas[tipo] = resposta
        assert "erro" not in resposta, resposta
        assert resposta["fonte"]["base"]["tipo"] == tipo
        assert resposta["ano_censo"] == 2025
        assert resposta["lista_nominal_disponivel"] is True
        assert resposta["universo_escolas"] == 5  # paralisada fora
        assert (
            resposta["cruzamento_sugerido"]["identificador"]["valor"]
            == "3205309"
        )
        # Lista declarada de itens essenciais, com definição.
        declarados = [
            item["item"]
            for item in resposta["itens_essenciais_declarados"]
        ]
        assert declarados == [
            "biblioteca",
            "laboratorio_informatica",
            "laboratorio_ciencias",
            "quadra_esportes",
            "internet",
            "banda_larga",
            "agua_potavel",
            "banheiro_acessivel",
            "acessibilidade_algum_recurso",
        ]
        # Biblioteca: 1 com, 3 sem declarado, 1 sem declaração.
        biblioteca = _item(resposta, "biblioteca")
        assert biblioteca["universo_escolas"] == 5
        assert biblioteca["escolas_que_declararam"] == 4
        assert biblioteca["escolas_com_o_item"] == 1
        assert biblioteca["escolas_sem_o_item_declarado"] == 3
        assert biblioteca["escolas_sem_declaracao"] == 1
        assert biblioteca["cobertura_declaracao_percentual"] == 80.0
        assert (
            biblioteca["percentual_sem_o_item_entre_as_que_declararam"]
            == 75.0
        )
        assert biblioteca["abaixo_do_limiar_cobertura"] is False
        # Listas separadas, ordem alfabética neutra.
        assert [
            e["codigo_inep"] for e in biblioteca["escolas_sem_o_item"]
        ] == ["32000002", "32000023", "32000021"]
        assert all(
            e["situacao_item"] == "nao_tem_declarado"
            for e in biblioteca["escolas_sem_o_item"]
        )
        assert [
            e["codigo_inep"]
            for e in biblioteca["escolas_sem_declaracao_lista"]
        ] == ["32000022"]
        assert (
            biblioteca["escolas_sem_declaracao_lista"][0][
                "situacao_item"
            ]
            == "sem_declaracao"
        )
        assert "não é ranking de qualidade" in biblioteca["ordem"]
        # Internet: sem declaração não entra no percentual nem na
        # lista de quem declarou não ter.
        internet = _item(resposta, "internet")
        assert internet["escolas_com_o_item"] == 2
        assert internet["escolas_sem_o_item_declarado"] == 1
        assert internet["escolas_sem_declaracao"] == 2
        assert internet["cobertura_declaracao_percentual"] == 60.0
        assert (
            internet["percentual_sem_o_item_entre_as_que_declararam"]
            == 33.3
        )
        assert [
            e["codigo_inep"] for e in internet["escolas_sem_o_item"]
        ] == ["32000021"]
        # Acessibilidade derivada do campo invertido: declarou
        # "nenhum recurso" é não ter; campo vazio é sem declaração.
        acessibilidade = _item(resposta, "acessibilidade_algum_recurso")
        assert acessibilidade["escolas_com_o_item"] == 2
        assert acessibilidade["escolas_sem_o_item_declarado"] == 2
        assert acessibilidade["escolas_sem_declaracao"] == 1
        # Água potável: cobertura abaixo do limiar declarado gera
        # alerta e parcialidade, sem virar zero.
        agua = _item(resposta, "agua_potavel")
        assert agua["cobertura_declaracao_percentual"] == 40.0
        assert agua["abaixo_do_limiar_cobertura"] is True
        assert resposta["parcial"] is True
        assert any(
            "agua_potavel" in motivo
            for motivo in resposta["parcial_motivos"]
        )
        # Por rede e por etapa, com o mesmo denominador.
        por_rede = {r["rede"]: r for r in biblioteca["por_rede"]}
        assert por_rede["municipal"]["universo_escolas"] == 3
        assert por_rede["municipal"]["escolas_sem_o_item_declarado"] == 1
        assert por_rede["municipal"]["escolas_sem_declaracao"] == 1
        assert por_rede["estadual"]["universo_escolas"] == 2
        assert por_rede["estadual"]["escolas_sem_o_item_declarado"] == 2
        assert (
            por_rede["estadual"]["cobertura_declaracao_percentual"]
            == 100.0
        )
        por_etapa = {e["etapa"]: e for e in biblioteca["por_etapa"]}
        assert por_etapa["anos_iniciais"]["universo_escolas"] == 3
        assert por_etapa["ensino_medio"]["universo_escolas"] == 2
        assert por_etapa["creche"]["universo_escolas"] == 0
        assert (
            por_etapa["creche"]["cobertura_declaracao_percentual"]
            is None
        )
        assert "nunca zero" in por_etapa["creche"]["percentuais_motivo"]
        assert "mais de uma etapa" in biblioteca["por_etapa_nota"]

    # As seções são as mesmas nas duas bases.
    assert respostas["completa"]["itens"] == respostas["leve"]["itens"]
    assert (
        respostas["completa"]["escolas_listadas"]
        == respostas["leve"]["escolas_listadas"]
    )


def test_filtro_rede_etapa_item_e_limite(base_completa):
    resposta = consultas.escolas_sem_itens_essenciais_cidade(
        codigo_ibge="3205309",
        rede="municipal",
        etapa="anos_iniciais",
        item="biblioteca",
        caminho_base=base_completa,
    )
    assert [s["item"] for s in resposta["itens"]] == ["biblioteca"]
    biblioteca = _item(resposta, "biblioteca")
    assert biblioteca["universo_escolas"] == 3
    assert biblioteca["escolas_que_declararam"] == 2
    assert biblioteca["cobertura_declaracao_percentual"] == 66.7
    assert [e["etapa"] for e in biblioteca["por_etapa"]] == [
        "anos_iniciais"
    ]

    # Apelido de acessibilidade e limite truncando só a lista, nunca
    # as contagens do denominador.
    resposta = consultas.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES", item="acessibilidade", limite=1,
        caminho_base=base_completa,
    )
    secao = _item(resposta, "acessibilidade_algum_recurso")
    assert secao["escolas_sem_o_item_declarado"] == 2
    assert len(secao["escolas_sem_o_item"]) == 1
    assert secao["retornadas"]["pode_haver_mais_sem_o_item"] is True
    assert resposta["pode_haver_mais"] is True
    assert any(
        "truncada" in motivo for motivo in resposta["parcial_motivos"]
    )

    # Item fora da lista declarada é erro claro, com a lista.
    resposta = consultas.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES", item="piscina", caminho_base=base_completa
    )
    assert "Item essencial desconhecido" in resposta["erro"]
    assert "biblioteca" in resposta["erro"]
    assert resposta["fonte"]["fonte_oficial"].startswith("INEP")


def test_cartao_e_roteiro_de_cobranca(base_leve_db):
    resposta = consultas.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES", caminho_base=base_leve_db
    )
    cartao = resposta["cartao_compartilhavel"]
    assert "Vitória/ES" in cartao
    assert "sem ranking" in cartao
    assert "Censo Escolar de 2025" in cartao
    assert "Biblioteca: 3 de 4" in cartao
    assert "sem declaração não é 'não tem'" in cartao
    assert "ENEM por escola" in cartao and "2015" in cartao
    assert "endereço" in cartao
    assert "Fonte: INEP" in cartao
    assert "https://github.com/gersonfreire/escola-da-minha-cidade-mcp" in cartao
    assert "https://gersonfreire.github.io/" in cartao

    roteiro = resposta["roteiro_cobranca_secretaria_conselho"]
    temas = [pergunta["tema"] for pergunta in roteiro]
    for esperado in (
        "denominador_e_cobertura",
        "biblioteca_e_leitura",
        "internet_e_laboratorios",
        "quadra_agua_e_estrutura",
        "acessibilidade",
        "plano_prazo_e_acompanhamento",
    ):
        assert esperado in temas
    for pergunta in roteiro:
        assert pergunta["fato_da_fonte"]
        assert pergunta["lacuna_da_fonte"]
        assert pergunta["documento_a_pedir"]
        assert pergunta["pergunta_sugerida"].endswith("?")
    texto = str(resposta)
    assert "recomenda matrícula" in texto  # só na negação declarada
    assert "melhor escola" not in texto


def test_recorte_sem_escola_percentual_indisponivel(base_completa):
    resposta = consultas.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES", rede="privada", item="biblioteca",
        caminho_base=base_completa,
    )
    biblioteca = _item(resposta, "biblioteca")
    assert biblioteca["universo_escolas"] == 0
    assert biblioteca["cobertura_declaracao_percentual"] is None
    assert (
        biblioteca["percentual_sem_o_item_entre_as_que_declararam"]
        is None
    )
    assert "nunca zero" in biblioteca["percentuais_motivo"]
    assert any(
        "Nenhuma escola em atividade" in alerta
        for alerta in resposta["alertas"]
    )


def test_asset_leve_anterior_declara_parcialidade(
    tmp_path, base_leve_db
):
    # Asset anterior à comparação de escolas: diretório sem
    # infraestrutura por escola. Denominador do agregado responde,
    # lista nominal não — e nenhuma escola é nomeada do agregado.
    antiga = tmp_path / "escolas-leve-antiga.db"
    shutil.copy(base_leve_db, antiga)
    conexao = sqlite3.connect(antiga)
    for item in COLUNAS_INFRAESTRUTURA:
        conexao.execute(
            f"ALTER TABLE escolas_busca DROP COLUMN infra_{item}"
        )
    conexao.commit()
    conexao.close()

    resposta = consultas.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES", caminho_base=antiga
    )
    assert "erro" not in resposta, resposta
    assert resposta["lista_nominal_disponivel"] is False
    assert resposta["parcial"] is True
    assert resposta["escolas_listadas"] == []
    biblioteca = _item(resposta, "biblioteca")
    assert biblioteca["universo_escolas"] == 5
    assert biblioteca["escolas_que_declararam"] == 4
    assert biblioteca["escolas_sem_o_item_declarado"] == 3
    assert biblioteca["escolas_sem_declaracao"] == 1
    assert biblioteca["cobertura_declaracao_percentual"] == 80.0
    assert biblioteca["escolas_sem_o_item"] == []
    assert biblioteca["escolas_sem_declaracao_lista"] == []
    assert "nenhuma escola é nomeada" in biblioteca[
        "lista_nominal_motivo"
    ]
    por_rede = {r["rede"]: r for r in biblioteca["por_rede"]}
    assert por_rede["estadual"]["escolas_sem_o_item_declarado"] == 2
    por_etapa = {e["etapa"]: e for e in biblioteca["por_etapa"]}
    assert por_etapa["anos_iniciais"]["universo_escolas"] == 3
    assert "parcialidade declarada" in resposta["cartao_compartilhavel"]
    cobertura = consultas.cobertura_e_metodologia(caminho_base=antiga)
    assert (
        cobertura["base_local"]["itens_essenciais_completo_na_base_leve"]
        is False
    )
    assert (
        "escolas_sem_itens_essenciais_cidade"
        in cobertura["ferramentas_disponiveis"]
    )


def test_asset_leve_sem_diretorio_mantem_denominador(
    tmp_path, base_leve_db
):
    sem_diretorio = tmp_path / "escolas-leve-sem-diretorio.db"
    shutil.copy(base_leve_db, sem_diretorio)
    conexao = sqlite3.connect(sem_diretorio)
    conexao.execute("DROP TABLE escolas_busca")
    conexao.commit()
    conexao.close()

    resposta = consultas.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES", rede="municipal", etapa="anos_iniciais",
        item="internet", caminho_base=sem_diretorio,
    )
    assert "erro" not in resposta, resposta
    assert resposta["lista_nominal_disponivel"] is False
    internet = _item(resposta, "internet")
    assert internet["universo_escolas"] == 3
    assert internet["escolas_com_o_item"] == 1
    assert internet["escolas_sem_o_item_declarado"] == 1
    assert internet["escolas_sem_declaracao"] == 1


def test_exportacao_markdown_e_csv_com_fonte_e_parcialidade(
    monkeypatch, base_leve_db
):
    monkeypatch.setenv(
        "ESCOLA_DA_MINHA_CIDADE_BASE", str(base_leve_db)
    )
    markdown = server.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES", formato="markdown"
    )
    assert markdown["formato"] == "markdown"
    assert markdown["parcial"] is True  # cobertura baixa declarada
    conteudo = markdown["conteudo"]
    assert conteudo.startswith(
        "# Escola da Minha Cidade — escolas sem itens essenciais"
    )
    assert "Fonte oficial: INEP" in conteudo
    assert "Base utilizada: leve" in conteudo
    assert "agua_potavel" in conteudo
    assert "apoio_ao_projeto" not in conteudo

    csv_saida = server.escolas_sem_itens_essenciais_cidade(
        "Vitória", "ES", item="biblioteca", formato="csv"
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
    assert any("32000021" in linha for linha in linhas)
    assert any("sem_declaracao" in linha for linha in linhas)
