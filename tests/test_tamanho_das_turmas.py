"""Testes offline do tamanho das turmas na cidade (issue #15).

Distribuição entre escolas da média de alunos por turma de cada
escola (matrículas totais / turmas declaradas), com mediana,
percentis, razão pareada e faixas declaradas, por rede e por etapa,
sempre com denominador (universo, escolas no cálculo, fora do cálculo
por motivo e cobertura) — ausência nunca vira zero e nenhum tamanho
de turma da etapa é inventado, porque turmas na fonte são totais da
escola. Cartão de até 700 caracteres, roteiro para famílias e
conselho, evolução entre anos na base completa e paridade na base
leve; asset leve anterior declara a parcialidade, mantém o
denominador do agregado e não estima distribuição nenhuma.
"""

from __future__ import annotations

import gzip
import shutil
import sqlite3

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import base_leve, consultas, server

# Escolas acrescentadas à fixture de Vitória/ES, além da Alfa
# (municipal, 500 matrículas / 20 turmas = 25) e da Beta (estadual,
# 800 / 25 = 32). A Alfa Filial está paralisada e nunca entra.
# (código, nome, rede, matrículas total, turmas, matrículas por etapa)
_ESCOLAS_EXTRA = [
    ("32000021", "ESCOLA MUNICIPAL DELTA", "municipal", 300, 30,
     {"matriculas_anos_iniciais": 300}),
    ("32000022", "ESCOLA MUNICIPAL EPSILON", "municipal", 200, 10,
     {"matriculas_anos_iniciais": 200}),
    ("32000023", "ESCOLA ESTADUAL ZETA", "estadual", 250, 5,
     {"matriculas_ensino_medio": 250}),
    ("32000024", "ESCOLA MUNICIPAL ETA", "municipal", None, 10, {}),
    ("32000025", "ESCOLA ESTADUAL THETA", "estadual", 100, None,
     {"matriculas_anos_finais": 100}),
    ("32000026", "ESCOLA PRIVADA IOTA", "privada", 0, 4,
     {"matriculas_creche": 0}),
    ("32000027", "ESCOLA PRIVADA KAPPA", "privada", 60, 0,
     {"matriculas_creche": 60}),
]


def _enriquecer_base(caminho) -> None:
    """Acrescenta faixas, faltantes e um ano anterior à fixture."""
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row
    modelo = dict(
        conexao.execute(
            "SELECT * FROM escolas WHERE codigo_inep = '32000001'"
        ).fetchone()
    )
    colunas = list(modelo)
    for codigo, nome, rede, matriculas, turmas, por_etapa in _ESCOLAS_EXTRA:
        escola = dict(modelo)
        escola.update(
            codigo_inep=codigo,
            nome=nome,
            rede=rede,
            matriculas_total=matriculas,
            matriculas_creche=None,
            matriculas_pre_escola=None,
            matriculas_anos_iniciais=None,
            matriculas_anos_finais=None,
            matriculas_ensino_medio=None,
            matriculas_eja=None,
            turmas=turmas,
        )
        escola.update(por_etapa)
        conexao.execute(
            f"INSERT INTO escolas ({', '.join(colunas)}) "
            f"VALUES ({', '.join('?' for _coluna in colunas)})",
            [escola[coluna] for coluna in colunas],
        )
    # Ano anterior do Censo: as mesmas escolas em atividade de
    # Vitória, com o dobro de turmas declaradas (mediana pela
    # metade), para a evolução entre anos no mesmo recorte.
    linhas_2025 = [
        dict(linha)
        for linha in conexao.execute(
            "SELECT * FROM escolas WHERE codigo_ibge = '3205309' "
            "AND situacao = 'em_atividade' AND ano_censo = 2025"
        )
    ]
    for escola in linhas_2025:
        escola["ano_censo"] = 2024
        if escola["turmas"]:
            escola["turmas"] = escola["turmas"] * 2
        conexao.execute(
            f"INSERT INTO escolas ({', '.join(colunas)}) "
            f"VALUES ({', '.join('?' for _coluna in colunas)})",
            [escola[coluna] for coluna in colunas],
        )
    conexao.commit()
    conexao.close()


@pytest.fixture(scope="module")
def base_completa(tmp_path_factory):
    caminho = gerar_base(tmp_path_factory.mktemp("turmas-completa"))
    _enriquecer_base(caminho)
    return caminho


@pytest.fixture(scope="module")
def base_leve_db(tmp_path_factory, base_completa):
    diretorio = tmp_path_factory.mktemp("turmas-leve")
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


def test_distribuicao_e_denominador_nas_duas_bases(
    base_completa, base_leve_db
):
    respostas = {}
    for caminho, tipo in ((base_completa, "completa"), (base_leve_db, "leve")):
        resposta = consultas.tamanho_das_turmas_cidade(
            "Vitória", "ES", caminho_base=caminho
        )
        respostas[tipo] = resposta
        assert "erro" not in resposta, resposta
        assert resposta["fonte"]["base"]["tipo"] == tipo
        assert resposta["ano_censo"] == 2025
        assert resposta["distribuicao_disponivel"] is True
        resumo = resposta["resumo"]
        # Alfa 25, Beta 32, Delta 10, Epsilon 20 e Zeta 50 entram;
        # Eta, Theta, Iota e Kappa ficam fora, cada uma por um motivo.
        assert resumo["universo_escolas"] == 9
        assert resumo["escolas_no_calculo"] == 5
        assert resumo["escolas_fora_do_calculo"] == 4
        assert resumo["fora_do_calculo_por_motivo"] == {
            "sem_matriculas_declaradas": 1,
            "matriculas_zero_declaradas": 1,
            "sem_turmas_declaradas": 1,
            "turmas_zero_declaradas": 1,
        }
        assert resumo["cobertura_calculo_percentual"] == 55.6
        assert resumo["abaixo_do_limiar_cobertura"] is False
        assert resumo["matriculas_no_calculo"] == 2050
        assert resumo["turmas_no_calculo"] == 90
        assert resumo["alunos_por_turma_razao_pareada"] == 22.78
        assert resumo["mediana_alunos_por_turma_entre_escolas"] == 25.0
        assert (
            resumo["percentil_25_alunos_por_turma_entre_escolas"] == 20.0
        )
        assert (
            resumo["percentil_75_alunos_por_turma_entre_escolas"] == 32.0
        )
        faixas = {f["faixa"]: f for f in resposta["faixas"]}
        assert faixas["ate_15"]["escolas"] == 1
        assert faixas["ate_15"]["percentual_escolas"] == 20.0
        assert faixas["ate_15"]["denominador_escolas"] == 5
        assert faixas["ate_15"]["matriculas_nas_escolas_da_faixa"] == 300
        assert faixas["ate_15"]["percentual_matriculas"] == 14.6
        assert faixas["ate_15"]["denominador_matriculas"] == 2050
        assert faixas["mais_de_20_a_25"]["escolas"] == 1  # Alfa, no teto
        assert faixas["mais_de_25_a_30"]["escolas"] == 0
        assert faixas["acima_de_35"]["escolas"] == 1
        assert sum(f["escolas"] for f in faixas.values()) == 5
        cartao = resposta["cartao_compartilhavel"]
        assert len(cartao) <= 700
        assert "Vitória/ES" in cartao and "2025" in cartao
        assert "25,00" in cartao
        assert "ENEM" in cartao and "2015" in cartao
        assert "nem vaga livre" in cartao
        roteiro = resposta["roteiro_perguntas_familias_conselho"]
        assert len(roteiro) == 5
        for pergunta in roteiro:
            assert pergunta["fato_da_fonte"]
            assert pergunta["lacuna_da_fonte"]
            assert pergunta["documento_a_pedir"]
            assert pergunta["pergunta_sugerida"]
    # Paridade: os números da distribuição são os mesmos nas duas bases.
    for chave in ("resumo", "faixas", "por_rede", "por_etapa"):
        assert respostas["completa"][chave] == respostas["leve"][chave]


def test_por_rede_e_por_etapa_sem_turma_da_etapa_inventada(base_completa):
    resposta = consultas.tamanho_das_turmas_cidade(
        "Vitória", "ES", caminho_base=base_completa
    )
    por_rede = {r["rede"]: r for r in resposta["por_rede"]}
    municipal = por_rede["municipal"]
    assert municipal["universo_escolas"] == 4
    assert municipal["escolas_no_calculo"] == 3
    assert municipal["mediana_alunos_por_turma_entre_escolas"] == 20.0
    assert municipal["alunos_por_turma_razao_pareada"] == 16.67
    estadual = por_rede["estadual"]
    assert estadual["mediana_alunos_por_turma_entre_escolas"] == 41.0
    privada = por_rede["privada"]
    assert privada["escolas_no_calculo"] == 0
    assert privada["mediana_alunos_por_turma_entre_escolas"] is None
    assert "nunca zero" in privada["motivo_sem_distribuicao"]

    por_etapa = {e["etapa"]: e for e in resposta["por_etapa"]}
    iniciais = por_etapa["anos_iniciais"]
    assert iniciais["escolas_que_oferecem"] == 3
    assert iniciais["matriculas_etapa"] == 900
    assert iniciais["mediana_alunos_por_turma_entre_escolas"] == 20.0
    assert iniciais["tamanho_turma_da_etapa_disponivel"] is False
    assert "não por etapa" in iniciais["motivo_tamanho_turma_da_etapa"]
    medio = por_etapa["ensino_medio"]
    assert medio["escolas_que_oferecem"] == 2
    assert medio["mediana_alunos_por_turma_entre_escolas"] == 41.0
    creche = por_etapa["creche"]
    assert creche["escolas_que_oferecem"] == 1  # só a Kappa, com 60
    assert creche["escolas_no_calculo"] == 0  # turmas zero declaradas
    eja = por_etapa["eja"]
    assert eja["escolas_que_oferecem"] == 0
    assert eja["matriculas_etapa"] is None  # ausência nunca vira zero
    assert eja["mediana_alunos_por_turma_entre_escolas"] is None


def test_filtros_de_rede_e_etapa_e_cobertura_baixa(base_completa):
    resposta = consultas.tamanho_das_turmas_cidade(
        "Vitória", "ES", rede="municipal", etapa="anos_iniciais",
        caminho_base=base_completa,
    )
    assert resposta["resumo"]["universo_escolas"] == 3
    assert resposta["resumo"]["mediana_alunos_por_turma_entre_escolas"] == 20.0
    assert [e["etapa"] for e in resposta["por_etapa"]] == ["anos_iniciais"]

    publica = consultas.tamanho_das_turmas_cidade(
        "Vitória", "ES", rede="publica", caminho_base=base_completa
    )
    assert publica["resumo"]["universo_escolas"] == 7
    assert publica["resumo"]["escolas_no_calculo"] == 5

    privada = consultas.tamanho_das_turmas_cidade(
        "Vitória", "ES", rede="privada", caminho_base=base_completa
    )
    assert privada["resumo"]["cobertura_calculo_percentual"] == 0.0
    assert privada["resumo"]["abaixo_do_limiar_cobertura"] is True
    assert privada["parcial"] is True
    assert any(
        "cobertura do cálculo" in motivo
        for motivo in privada["parcial_motivos"]
    )
    assert len(privada["cartao_compartilhavel"]) <= 700

    desconhecida = consultas.tamanho_das_turmas_cidade(
        "Vitória", "ES", etapa="fundamental", caminho_base=base_completa
    )
    assert "erro" in desconhecida
    assert desconhecida["fonte"]["fonte_oficial"].startswith("INEP")


def test_evolucao_entre_anos_e_ausencia_declarada(
    base_completa, base_leve_db
):
    completa = consultas.tamanho_das_turmas_cidade(
        "Vitória", "ES", caminho_base=base_completa
    )
    evolucao = completa["evolucao_entre_anos"]
    assert evolucao["disponivel"] is True
    assert [linha["ano_censo"] for linha in evolucao["serie"]] == [
        2024, 2025,
    ]
    assert (
        evolucao["serie"][0]["mediana_alunos_por_turma_entre_escolas"]
        == 12.5
    )
    variacao = evolucao["variacao_primeiro_ultimo_ano"]
    assert variacao["comparavel"] is True
    assert variacao["variacao_mediana_alunos_por_turma"] == 12.5

    leve = consultas.tamanho_das_turmas_cidade(
        "Vitória", "ES", caminho_base=base_leve_db
    )
    assert leve["evolucao_entre_anos"]["disponivel"] is False
    assert "base leve" in leve["evolucao_entre_anos"]["motivo"]
    assert leve["evolucao_entre_anos"]["serie"] == []

    # Serra/ES só tem o Censo de 2025 na fixture: um ano só na
    # completa também declara a ausência, sem estimar.
    serra = consultas.tamanho_das_turmas_cidade(
        "Serra", "ES", caminho_base=base_completa
    )
    assert serra["resumo"]["universo_escolas"] == 1
    assert serra["resumo"]["mediana_alunos_por_turma_entre_escolas"] == 20.0


def test_asset_leve_anterior_declara_parcialidade(tmp_path, base_leve_db):
    antiga = tmp_path / "escolas-leve-antiga.db"
    shutil.copy(base_leve_db, antiga)
    conexao = sqlite3.connect(antiga)
    conexao.execute("ALTER TABLE escolas_busca DROP COLUMN turmas")
    conexao.commit()
    conexao.close()

    resposta = consultas.tamanho_das_turmas_cidade(
        "Vitória", "ES", caminho_base=antiga
    )
    assert "erro" not in resposta, resposta
    assert resposta["distribuicao_disponivel"] is False
    assert resposta["parcial"] is True
    resumo = resposta["resumo"]
    assert resumo["universo_escolas"] == 9
    assert resumo["matriculas_declaradas_soma"] == 2210
    assert resumo["turmas_declaradas_soma"] == 104
    assert resumo["escolas_sem_matriculas_declaradas"] == 1
    assert resumo["escolas_sem_turmas_declaradas"] == 1
    assert resumo["mediana_alunos_por_turma_entre_escolas"] is None
    assert resumo["faixas"] == []
    assert "indisponíveis" in resumo["motivo_sem_distribuicao"]
    assert "parcialidade declarada" in resposta["cartao_compartilhavel"]
    assert len(resposta["cartao_compartilhavel"]) <= 700
    cobertura = consultas.cobertura_e_metodologia(caminho_base=antiga)
    assert (
        cobertura["base_local"]["tamanho_turmas_completo_na_base_leve"]
        is False
    )
    assert (
        "tamanho_das_turmas_cidade"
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

    resposta = consultas.tamanho_das_turmas_cidade(
        "Vitória", "ES", rede="municipal", etapa="anos_iniciais",
        caminho_base=sem_diretorio,
    )
    assert "erro" not in resposta, resposta
    assert resposta["distribuicao_disponivel"] is False
    assert resposta["resumo"]["universo_escolas"] == 3
    assert resposta["por_etapa"][0]["escolas_que_oferecem"] == 3


def test_exportacao_markdown_e_csv_com_fonte_e_limites(
    monkeypatch, base_leve_db
):
    monkeypatch.setenv(
        "ESCOLA_DA_MINHA_CIDADE_BASE", str(base_leve_db)
    )
    markdown = server.tamanho_das_turmas_cidade(
        "Vitória", "ES", formato="markdown"
    )
    assert markdown["formato"] == "markdown"
    conteudo = markdown["conteudo"]
    assert conteudo.startswith(
        "# Escola da Minha Cidade — tamanho das turmas na cidade"
    )
    assert "Fonte oficial: INEP" in conteudo
    assert "Base utilizada: leve" in conteudo
    assert "mediana_alunos_por_turma_entre_escolas" in conteudo
    assert "ENEM" in conteudo
    assert "apoio_ao_projeto" not in conteudo

    csv_saida = server.tamanho_das_turmas_cidade(
        "Vitória", "ES", formato="csv"
    )
    assert csv_saida["formato"] == "csv"
    linhas = csv_saida["conteudo"].splitlines()
    assert linhas[0].startswith("# Fonte oficial: INEP")
    cabecalho = next(
        linha for linha in linhas if not linha.startswith("#")
    )
    assert cabecalho.startswith("secao,")
    assert any(linha.startswith("Faixas,") for linha in linhas)
    assert any("acima_de_35" in linha for linha in linhas)
    assert any("Por rede," in linha for linha in linhas)
