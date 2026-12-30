"""Testes offline da base leve (issues #7 e #8).

Geração a partir da base-fixture completa, download com manifesto e
SHA-256 conferidos (abridor injetado, sem internet), cache, precedência
da base completa, falha clara sem número inventado e declaração de qual
base respondeu em `fonte.base`.
"""

from __future__ import annotations

import hashlib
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
    return gerar_base(tmp_path_factory.mktemp("base-leve-completa"))


@pytest.fixture(scope="module")
def asset(tmp_path_factory, base_completa):
    diretorio = tmp_path_factory.mktemp("base-leve-asset")
    caminho_asset = diretorio / base_leve.NOME_ASSET
    manifesto = base_leve.gerar_base_leve(base_completa, caminho_asset)
    return caminho_asset, manifesto


@pytest.fixture(scope="module")
def base_leve_db(tmp_path_factory, asset):
    caminho_asset, _manifesto = asset
    diretorio = tmp_path_factory.mktemp("base-leve-cache")
    cache = diretorio / "escolas-leve.db"
    respostas = _respostas(asset)
    base_leve.baixar_base_leve(
        cache,
        url_do_manifesto="https://exemplo.test/escolas-leve.json",
        url_do_asset="https://exemplo.test/escolas-leve.db.gz",
        abridor=_abridor(respostas),
    )
    return cache


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    server._respostas_por_sessao.clear()
    for nome in (
        "ESCOLA_DA_MINHA_CIDADE_BASE",
        "ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA",
        base_leve.ENV_ATIVADA,
        base_leve.ENV_URL_ASSET,
        base_leve.ENV_URL_MANIFESTO,
        base_leve.ENV_CACHE,
    ):
        monkeypatch.delenv(nome, raising=False)
    yield
    server._respostas_por_sessao.clear()


def _respostas(asset):
    caminho_asset, manifesto = asset
    return {
        "https://exemplo.test/escolas-leve.json": json.dumps(
            manifesto
        ).encode(),
        "https://exemplo.test/escolas-leve.db.gz": caminho_asset.read_bytes(),
    }


def _abridor(respostas, chamadas=None):
    def abrir(url, _tempo_limite):
        if chamadas is not None:
            chamadas.append(url)
        if url not in respostas:
            raise urllib.error.URLError(f"sem resposta para {url}")
        return io.BytesIO(respostas[url])

    return abrir


def _ambiente_download(monkeypatch, tmp_path, asset, chamadas=None):
    """Cwd sem base completa, cache e URLs apontando para o asset-fixture."""
    monkeypatch.chdir(tmp_path)
    cache = tmp_path / "dados" / "escolas-leve.db"
    monkeypatch.setenv(base_leve.ENV_CACHE, str(cache))
    monkeypatch.setenv(
        base_leve.ENV_URL_MANIFESTO, "https://exemplo.test/escolas-leve.json"
    )
    monkeypatch.setenv(
        base_leve.ENV_URL_ASSET, "https://exemplo.test/escolas-leve.db.gz"
    )
    monkeypatch.setattr(
        base_leve, "_abrir_url", _abridor(_respostas(asset), chamadas)
    )
    return cache


# ---------------------------------------------------------------- geração


def test_geracao_agregados_e_diretorio_de_busca(asset, tmp_path):
    caminho_asset, manifesto = asset
    assert manifesto["formato_base_leve"] == base_leve.FORMATO_BASE_LEVE
    assert manifesto["sha256"] == hashlib.sha256(
        caminho_asset.read_bytes()
    ).hexdigest()
    assert manifesto["bytes_asset"] == caminho_asset.stat().st_size
    assert manifesto["edicoes"]["anos_censo"] == [2025]
    assert manifesto["edicoes"]["anos_ideb"] == [2019, 2021, 2023, 2025]
    manifesto_em_disco = json.loads(
        (caminho_asset.parent / base_leve.NOME_MANIFESTO).read_text()
    )
    assert manifesto_em_disco == manifesto

    cache = tmp_path / "escolas-leve.db"
    base_leve.baixar_base_leve(
        cache,
        url_do_manifesto="https://exemplo.test/escolas-leve.json",
        url_do_asset="https://exemplo.test/escolas-leve.db.gz",
        abridor=_abridor(_respostas(asset)),
    )
    conexao = sqlite3.connect(f"file:{cache}?mode=ro", uri=True)
    tabelas = {
        linha[0]
        for linha in conexao.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    # Sem as tabelas da base completa; com os agregados e o diretório
    # leve de busca por nome (só escolas em atividade).
    assert "escolas" not in tabelas
    assert "ideb_escola" not in tabelas
    assert set(base_leve.TABELAS_LEVE) <= tabelas
    assert base_leve.TABELA_BUSCA in tabelas
    busca = conexao.execute(
        "SELECT codigo_inep, nome_normalizado, ideb_anos_iniciais, "
        "ideb_anos_iniciais_ano FROM escolas_busca ORDER BY codigo_inep"
    ).fetchall()
    # A filial paralisada (32000003) não entra no diretório.
    assert [linha[0] for linha in busca] == [
        "32000001", "32000002", "32000004"
    ]
    assert busca[0][1] == "ESCOLA MUNICIPAL ALFA"
    assert busca[0][2:] == (6.8, 2025)
    # Creche sem IDEB divulgado: faltante continua NULL, nunca zero.
    assert busca[2][2:] == (None, None)
    assert manifesto["registros"]["escolas_busca"] == 3
    metadados = dict(conexao.execute("SELECT chave, valor FROM metadados"))
    assert json.loads(metadados["tipo_base"]) == "leve"
    # Proveniência sem caminho da máquina que gerou.
    assert str(tmp_path) not in "".join(metadados.values())
    conexao.close()


def test_geracao_reproduzivel(base_completa, tmp_path):
    primeiro = base_leve.gerar_base_leve(
        base_completa, tmp_path / "a" / base_leve.NOME_ASSET
    )
    segundo = base_leve.gerar_base_leve(
        base_completa, tmp_path / "b" / base_leve.NOME_ASSET
    )
    assert primeiro["sha256"] == segundo["sha256"]
    assert primeiro["registros"] == segundo["registros"]


def test_geracao_sem_base_completa_erro_claro(tmp_path):
    with pytest.raises(base_leve.ErroBaseLeve, match="não existe"):
        base_leve.gerar_base_leve(
            tmp_path / "nao-existe.db", tmp_path / base_leve.NOME_ASSET
        )


def test_faltante_continua_faltante_na_base_leve(base_completa, tmp_path):
    copia = tmp_path / "completa-sem-matriculas.db"
    shutil.copy(base_completa, copia)
    conexao = sqlite3.connect(copia)
    conexao.execute(
        "UPDATE escolas SET matriculas_total = NULL, docentes = NULL "
        "WHERE codigo_ibge = '3205309'"
    )
    conexao.commit()
    conexao.close()
    caminho_asset = tmp_path / base_leve.NOME_ASSET
    manifesto = base_leve.gerar_base_leve(copia, caminho_asset)
    cache = tmp_path / "cache.db"
    base_leve.baixar_base_leve(
        cache,
        url_do_manifesto="https://exemplo.test/escolas-leve.json",
        url_do_asset="https://exemplo.test/escolas-leve.db.gz",
        abridor=_abridor(_respostas((caminho_asset, manifesto))),
    )
    resposta = consultas.escolas_da_cidade(
        "Vitória", "ES", caminho_base=cache
    )
    # Sem nenhum valor declarado, a soma é faltante — nunca zero.
    assert resposta["resumo"]["matriculas_total"] is None
    assert resposta["resumo"]["docentes_total"] is None
    assert resposta["resumo"]["escolas_sem_matriculas_declaradas"] == 2
    assert resposta["resumo"]["turmas_total"] == 45


# ---------------------------------------------------------------- consultas na leve


def test_escolas_da_cidade_leve_resumo_igual_sem_lista(
    base_completa, base_leve_db
):
    completa = consultas.escolas_da_cidade(
        "Vitória", "ES", caminho_base=base_completa
    )
    leve = consultas.escolas_da_cidade(
        "Vitória", "ES", caminho_base=base_leve_db
    )
    assert leve["total_escolas"] == completa["total_escolas"] == 2
    assert leve["resumo"] == completa["resumo"]
    assert leve["escolas"] == []
    assert leve["lista_escolas_disponivel"] is False
    assert leve["parcial"] is True
    assert leve["fonte"]["base"]["tipo"] == "leve"
    assert leve["fonte"]["base"]["edicoes"]["anos_censo"] == [2025]
    assert completa["fonte"]["base"]["tipo"] == "completa"

    for filtro in ({"etapa": "anos_iniciais"}, {"rede": "municipal"},
                   {"rede": "publica"}):
        completa_filtro = consultas.escolas_da_cidade(
            "Vitória", "ES", caminho_base=base_completa, **filtro
        )
        leve_filtro = consultas.escolas_da_cidade(
            "Vitória", "ES", caminho_base=base_leve_db, **filtro
        )
        assert leve_filtro["total_escolas"] == completa_filtro["total_escolas"]
        assert leve_filtro["resumo"] == completa_filtro["resumo"]


def test_ideb_evolucao_rendimento_infra_na_leve(base_completa, base_leve_db):
    for ferramenta, kwargs in (
        (consultas.ideb_da_cidade, {}),
        (consultas.evolucao_ideb_cidade, {}),
        (consultas.rendimento_escolar_cidade, {}),
        (consultas.infraestrutura_escolar, {}),
        (consultas.infraestrutura_escolar, {"rede": "municipal"}),
    ):
        completa = ferramenta(
            "Vitória", "ES", caminho_base=base_completa, **kwargs
        )
        leve = ferramenta("Vitória", "ES", caminho_base=base_leve_db, **kwargs)
        assert "erro" not in leve, leve
        for chave in (
            "series", "cobertura_escolas", "taxas", "itens",
            "total_escolas_em_atividade",
        ):
            if chave in completa:
                assert leve[chave] == completa[chave], (ferramenta, chave)
        assert leve["fonte"]["base"]["tipo"] == "leve"


def test_raio_x_e_comparar_na_leve(base_leve_db):
    raio = consultas.raio_x_educacao_cidade(
        "Vitória", "ES", caminho_base=base_leve_db
    )
    assert "erro" not in raio
    assert raio["rede_escolar"]["total_escolas_em_atividade"] == 2
    assert raio["fonte"]["base"]["tipo"] == "leve"
    assert any("base leve" in alerta for alerta in raio["alertas"])

    comparacao = consultas.comparar_educacao_cidades(
        ["Vitória/ES", "Serra/ES"], caminho_base=base_leve_db
    )
    assert "erro" not in comparacao
    assert comparacao["fonte"]["base"]["tipo"] == "leve"


def test_ferramentas_de_escola_exigem_base_completa(base_leve_db):
    ficha = consultas.ficha_da_escola(
        codigo_inep="32000001", caminho_base=base_leve_db
    )
    pressao = consultas.pressao_por_vagas_cidade(
        "Vitória", "ES", caminho_base=base_leve_db
    )
    caminho = consultas.caminho_do_aluno_cidade(
        "Vitória", "ES", caminho_base=base_leve_db
    )
    for resposta in (ficha, pressao, caminho):
        assert "exige a base completa" in resposta["erro"]
        assert "escola-da-minha-cidade-atualizar" in resposta["instrucao"]
        assert resposta["fonte"]["base"]["tipo"] == "leve"


def test_cobertura_na_leve_e_sem_base_nao_baixa(
    base_leve_db, monkeypatch, tmp_path
):
    cobertura = consultas.cobertura_e_metodologia(caminho_base=base_leve_db)
    assert cobertura["estado"] == "mvp_disponivel"
    assert cobertura["base_local"]["tipo"] == "leve"
    assert "escolas_municipio" in cobertura["base_local"]["registros"]
    assert cobertura["fonte"]["base"]["tipo"] == "leve"

    # Sem base nenhuma, cobertura só declara — não toca a rede.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(
        base_leve.ENV_CACHE, str(tmp_path / "dados" / "escolas-leve.db")
    )

    def explodir(url, _tempo):
        raise AssertionError(f"cobertura não devia baixar: {url}")

    monkeypatch.setattr(base_leve, "_abrir_url", explodir)
    sem_base = consultas.cobertura_e_metodologia()
    assert sem_base["estado"] == "mvp_sem_base_local"
    assert sem_base["base_local"]["base_leve"][
        "download_automatico_na_primeira_consulta"
    ] is True


# ---------------------------------------------------------------- download e precedência


def test_primeira_consulta_baixa_uma_vez_e_usa_cache(
    monkeypatch, tmp_path, asset
):
    chamadas: list[str] = []
    cache = _ambiente_download(monkeypatch, tmp_path, asset, chamadas)
    primeira = consultas.escolas_da_cidade("Vitória", "ES")
    assert "erro" not in primeira
    assert primeira["total_escolas"] == 2
    assert primeira["fonte"]["base"]["tipo"] == "leve"
    assert cache.is_file()
    assert len(chamadas) == 2  # manifesto + asset, uma única vez

    segunda = consultas.ideb_da_cidade("Vitória", "ES")
    assert "erro" not in segunda
    assert len(chamadas) == 2  # cache: nenhum download novo


def test_base_completa_tem_precedencia_sobre_a_leve(
    monkeypatch, tmp_path, asset, base_completa
):
    chamadas: list[str] = []
    cache = _ambiente_download(monkeypatch, tmp_path, asset, chamadas)
    # Cache da leve presente e válido...
    base_leve.baixar_base_leve(
        cache,
        url_do_manifesto="https://exemplo.test/escolas-leve.json",
        url_do_asset="https://exemplo.test/escolas-leve.db.gz",
        abridor=_abridor(_respostas(asset)),
    )
    # ...mas a base completa no caminho padrão responde, com lista.
    destino = tmp_path / "dados" / "escolas.db"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(base_completa, destino)
    resposta = consultas.escolas_da_cidade("Vitória", "ES")
    assert resposta["fonte"]["base"]["tipo"] == "completa"
    assert [e["nome"] for e in resposta["escolas"]] == [
        "ESCOLA ESTADUAL BETA",
        "ESCOLA MUNICIPAL ALFA",
    ]
    assert chamadas == []


def test_falha_de_download_erro_claro_sem_numero(
    monkeypatch, tmp_path, asset
):
    cache = _ambiente_download(monkeypatch, tmp_path, asset)

    def falhar(url, _tempo):
        raise urllib.error.URLError("sem rede")

    monkeypatch.setattr(base_leve, "_abrir_url", falhar)
    resposta = consultas.escolas_da_cidade("Vitória", "ES")
    assert "base leve" in resposta["erro"]
    assert "escola-da-minha-cidade-atualizar" in resposta["instrucao"]
    assert "total_escolas" not in resposta
    assert not cache.exists()


def test_download_recusa_sha_divergente_e_asset_corrompido(
    tmp_path, asset
):
    caminho_asset, manifesto = asset
    cache = tmp_path / "cache.db"

    manifesto_adulterado = {**manifesto, "sha256": "0" * 64}
    with pytest.raises(base_leve.ErroBaseLeve, match="SHA-256"):
        base_leve.baixar_base_leve(
            cache,
            url_do_manifesto="https://exemplo.test/escolas-leve.json",
            url_do_asset="https://exemplo.test/escolas-leve.db.gz",
            abridor=_abridor(
                _respostas((caminho_asset, manifesto_adulterado))
            ),
        )
    assert not cache.exists()

    corrompido = b"isto nao e gzip"
    manifesto_corrompido = {
        **manifesto,
        "sha256": hashlib.sha256(corrompido).hexdigest(),
        "bytes_asset": len(corrompido),
    }
    respostas = {
        "https://exemplo.test/escolas-leve.json": json.dumps(
            manifesto_corrompido
        ).encode(),
        "https://exemplo.test/escolas-leve.db.gz": corrompido,
    }
    with pytest.raises(base_leve.ErroBaseLeve, match="descomprimiu"):
        base_leve.baixar_base_leve(
            cache,
            url_do_manifesto="https://exemplo.test/escolas-leve.json",
            url_do_asset="https://exemplo.test/escolas-leve.db.gz",
            abridor=_abridor(respostas),
        )
    assert not cache.exists()


def test_download_desligado_por_ambiente(monkeypatch, tmp_path, asset):
    chamadas: list[str] = []
    _ambiente_download(monkeypatch, tmp_path, asset, chamadas)
    monkeypatch.setenv(base_leve.ENV_ATIVADA, "0")
    resposta = consultas.escolas_da_cidade("Vitória", "ES")
    assert "ainda não foi gerada" in resposta["erro"]
    assert "ESCOLA_DA_MINHA_CIDADE_BASE_LEVE=0" in resposta["instrucao"]
    assert chamadas == []


def test_caminho_explicito_inexistente_nao_baixa(
    monkeypatch, tmp_path, asset
):
    chamadas: list[str] = []
    _ambiente_download(monkeypatch, tmp_path, asset, chamadas)
    resposta = consultas.escolas_da_cidade(
        "Vitória", "ES", caminho_base=tmp_path / "nao-existe.db"
    )
    assert "não existe" in resposta["erro"]
    assert chamadas == []
