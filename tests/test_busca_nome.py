"""Testes offline da busca nacional por nome da escola (issue #8).

Busca pelo nome sem saber a cidade, desambiguação cidade/UF/rede e
ficha simples (rede, etapas, IDEB mais recente por etapa e rendimento
do município/rede), respondendo igual sobre a base leve (diretório de
busca) e sobre a completa. Faltante nunca vira zero, escola paralisada
não aparece e asset leve antigo, sem o diretório, recusa com instrução.
"""

from __future__ import annotations

import io
import json
import shutil
import sqlite3
import urllib.error

import pytest
from fixtures_base import gerar_base

from escola_da_minha_cidade_mcp import base_leve, consultas, server


@pytest.fixture(scope="module")
def base_completa(tmp_path_factory):
    return gerar_base(tmp_path_factory.mktemp("busca-completa"))


@pytest.fixture(scope="module")
def base_leve_db(tmp_path_factory, base_completa):
    diretorio = tmp_path_factory.mktemp("busca-leve")
    caminho_asset = diretorio / base_leve.NOME_ASSET
    manifesto = base_leve.gerar_base_leve(base_completa, caminho_asset)
    cache = diretorio / "escolas-leve.db"
    respostas = {
        "https://exemplo.test/escolas-leve.json": json.dumps(
            manifesto
        ).encode(),
        "https://exemplo.test/escolas-leve.db.gz": caminho_asset.read_bytes(),
    }

    def abrir(url, _tempo_limite):
        if url not in respostas:
            raise urllib.error.URLError(f"sem resposta para {url}")
        return io.BytesIO(respostas[url])

    base_leve.baixar_base_leve(
        cache,
        url_do_manifesto="https://exemplo.test/escolas-leve.json",
        url_do_asset="https://exemplo.test/escolas-leve.db.gz",
        abridor=abrir,
    )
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


def test_busca_nacional_sem_cidade_nas_duas_bases(base_completa, base_leve_db):
    for caminho, tipo in ((base_completa, "completa"), (base_leve_db, "leve")):
        resposta = consultas.buscar_escola_por_nome(
            "escola alfa", caminho_base=caminho
        )
        assert "erro" not in resposta, resposta
        assert resposta["fonte"]["base"]["tipo"] == tipo
        assert resposta["ano_censo"] == 2025
        # A filial paralisada com o mesmo nome não aparece.
        assert resposta["total_encontradas"] == 1
        escola = resposta["escolas"][0]
        assert escola["codigo_inep"] == "32000001"
        assert escola["nome"] == "ESCOLA MUNICIPAL ALFA"
        assert escola["municipio"] == {
            "nome": "Vitória",
            "uf": "ES",
            "codigo_ibge": "3205309",
        }
        assert escola["rede"] == "municipal"
        assert escola["etapas"] == ["pre_escola", "anos_iniciais"]
        assert escola["matriculas_total"] == 500
        assert escola["ideb"]["anos_iniciais"] == {
            "rotulo": "Ensino fundamental — anos iniciais",
            "ano": 2025,
            "ideb": 6.8,
        }
        rendimento = escola["rendimento_municipio_rede"]
        assert "não é a taxa desta escola" in rendimento["escopo"]
        assert rendimento["ano"] == 2024
        assert rendimento["rede"] == "municipal"
        assert (
            rendimento["etapas"]["anos_iniciais"]["taxa_aprovacao"] == 98.0
        )

    completa = consultas.buscar_escola_por_nome(
        "escola", caminho_base=base_completa
    )
    leve = consultas.buscar_escola_por_nome(
        "escola", caminho_base=base_leve_db
    )
    assert completa["escolas"] == leve["escolas"]
    assert completa["total_encontradas"] == leve["total_encontradas"] == 2
    assert completa["cidades_com_resultado"] == ["Vitória/ES"]


def test_desambiguacao_cidade_uf_rede(base_leve_db):
    # Nome genérico aparece em mais de uma cidade: alerta de desambiguação.
    todas = consultas.buscar_escola_por_nome(
        "municipal", caminho_base=base_leve_db
    )
    assert todas["total_encontradas"] == 2
    assert todas["cidades_com_resultado"] == ["Serra/ES", "Vitória/ES"]
    assert any("desambiguar" in alerta for alerta in todas["alertas"])

    serra = consultas.buscar_escola_por_nome(
        "municipal", cidade="Serra", uf="ES", caminho_base=base_leve_db
    )
    assert [e["codigo_inep"] for e in serra["escolas"]] == ["32000004"]

    outra_uf = consultas.buscar_escola_por_nome(
        "alfa", uf="SP", caminho_base=base_leve_db
    )
    assert outra_uf["total_encontradas"] == 0
    assert outra_uf["escolas"] == []

    estadual = consultas.buscar_escola_por_nome(
        "escola", rede="estadual", caminho_base=base_leve_db
    )
    assert [e["codigo_inep"] for e in estadual["escolas"]] == ["32000002"]


def test_faltante_nunca_vira_zero(base_leve_db, base_completa, tmp_path):
    # Beta: IDEB de anos finais só até 2023 (2025 sem divulgação) e
    # rendimento estadual de anos iniciais faltante na fonte.
    beta = consultas.buscar_escola_por_nome(
        "beta", caminho_base=base_leve_db
    )["escolas"][0]
    assert beta["ideb"]["anos_finais"]["ano"] == 2023
    assert beta["ideb"]["anos_finais"]["ideb"] == 5.3
    assert beta["ideb"]["ensino_medio"]["ideb"] == 4.7
    rendimento = beta["rendimento_municipio_rede"]["etapas"]
    assert rendimento["anos_finais"]["taxa_aprovacao"] == 92.0
    assert rendimento["ensino_medio"]["taxa_aprovacao"] == 87.0

    # Creche: sem IDEB nem rendimento para a etapa, dito com motivo.
    gama = consultas.buscar_escola_por_nome(
        "gama", caminho_base=base_leve_db
    )["escolas"][0]
    assert gama["etapas"] == ["creche"]
    assert gama["ideb"] == {}
    assert "não têm IDEB" in gama["ideb_motivo"]
    assert "motivo" in gama["rendimento_municipio_rede"]

    # Matrículas não declaradas continuam faltantes na ficha simples.
    copia = tmp_path / "completa-sem-matriculas.db"
    shutil.copy(base_completa, copia)
    conexao = sqlite3.connect(copia)
    conexao.execute(
        "UPDATE escolas SET matriculas_total = NULL, "
        "matriculas_pre_escola = NULL, matriculas_anos_iniciais = NULL "
        "WHERE codigo_inep = '32000001'"
    )
    conexao.commit()
    conexao.close()
    alfa = consultas.buscar_escola_por_nome(
        "alfa", caminho_base=copia
    )["escolas"][0]
    assert alfa["matriculas_total"] is None
    assert alfa["etapas"] == []
    assert "etapas_motivo" in alfa


def test_erros_claros_e_limite(base_leve_db):
    curto = consultas.buscar_escola_por_nome("ab", caminho_base=base_leve_db)
    assert "pelo menos 3 letras" in curto["erro"]
    uf_ruim = consultas.buscar_escola_por_nome(
        "alfa", uf="XX", caminho_base=base_leve_db
    )
    assert "UF desconhecida" in uf_ruim["erro"]
    rede_ruim = consultas.buscar_escola_por_nome(
        "alfa", rede="particular", caminho_base=base_leve_db
    )
    assert "Rede desconhecida" in rede_ruim["erro"]

    truncada = consultas.buscar_escola_por_nome(
        "municipal", limite=1, caminho_base=base_leve_db
    )
    assert truncada["total_encontradas"] == 2
    assert truncada["escolas_retornadas"] == 1
    assert truncada["pode_haver_mais"] is True
    assert truncada["parcial"] is True


def test_base_leve_antiga_sem_diretorio_recusa_com_instrucao(
    base_leve_db, tmp_path
):
    antiga = tmp_path / "escolas-leve-antiga.db"
    shutil.copy(base_leve_db, antiga)
    conexao = sqlite3.connect(antiga)
    conexao.execute("DROP TABLE escolas_busca")
    conexao.commit()
    conexao.close()
    # O asset antigo continua válido para as consultas de cidade...
    assert base_leve.validar_base_leve(antiga)["tipo_base"] == "leve"
    cidade = consultas.escolas_da_cidade(
        "Vitória", "ES", caminho_base=antiga
    )
    assert "erro" not in cidade
    # ...mas a busca por nome recusa, sem estimar dos agregados.
    busca = consultas.buscar_escola_por_nome("alfa", caminho_base=antiga)
    assert "diretório de busca" in busca["erro"]
    assert "escolas" not in busca
    assert busca["fonte"]["base"]["tipo"] == "leve"


def test_primeira_consulta_de_busca_baixa_a_base_leve(
    monkeypatch, tmp_path, base_completa
):
    diretorio = tmp_path / "asset"
    diretorio.mkdir()
    caminho_asset = diretorio / base_leve.NOME_ASSET
    manifesto = base_leve.gerar_base_leve(base_completa, caminho_asset)
    respostas = {
        "https://exemplo.test/escolas-leve.json": json.dumps(
            manifesto
        ).encode(),
        "https://exemplo.test/escolas-leve.db.gz": caminho_asset.read_bytes(),
    }
    chamadas = []

    def abrir(url, _tempo_limite):
        chamadas.append(url)
        return io.BytesIO(respostas[url])

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(
        base_leve.ENV_CACHE, str(tmp_path / "dados" / "escolas-leve.db")
    )
    monkeypatch.setenv(
        base_leve.ENV_URL_MANIFESTO, "https://exemplo.test/escolas-leve.json"
    )
    monkeypatch.setenv(
        base_leve.ENV_URL_ASSET, "https://exemplo.test/escolas-leve.db.gz"
    )
    monkeypatch.setattr(base_leve, "_abrir_url", abrir)

    resposta = server.buscar_escola_por_nome("alfa")
    assert "erro" not in resposta, resposta
    assert resposta["escolas"][0]["codigo_inep"] == "32000001"
    assert resposta["fonte"]["base"]["tipo"] == "leve"
    assert len(chamadas) == 2

    # Exportação da ferramenta nova, com a fonte dentro do conteúdo.
    relatorio = server.buscar_escola_por_nome(
        "alfa", formato="markdown"
    )
    assert "busca de escola por nome" in relatorio["conteudo"]
    assert "ESCOLA MUNICIPAL ALFA" in relatorio["conteudo"]
