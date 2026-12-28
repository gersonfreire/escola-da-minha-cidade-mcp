"""Testes offline do pipeline: retomada, schema, descartes e publicação."""

from __future__ import annotations

import hashlib
import io
import urllib.error
import zipfile

import pytest
from fixtures_base import gerar_base, gerar_censo_zip, gerar_ideb_dir

from escola_da_minha_cidade_mcp import ingestao
from escola_da_minha_cidade_mcp.ingestao import (
    IngestaoError,
    baixar_com_retomada,
    executar_ingestao,
    ler_censo,
    ler_ideb,
    ler_metadados,
)


# ---------------------------------------------------------------- download


class _Resposta:
    def __init__(self, conteudo: bytes, status: int = 200, falhar: bool = False):
        self._buffer = io.BytesIO(conteudo)
        self.status = status
        self.headers = {"Content-Length": str(len(conteudo))}
        self._falhar = falhar

    def read(self, tamanho: int = -1) -> bytes:
        if self._falhar and self._buffer.tell() > 0:
            self._falhar = False
            raise ConnectionResetError("conexão recusada no meio")
        return self._buffer.read(400 if self._falhar else tamanho)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_download_retoma_de_onde_parou(tmp_path):
    conteudo = b"x" * 1000
    pedidos = []

    def abrir(requisicao, timeout=None):
        pedidos.append(dict(requisicao.headers))
        if len(pedidos) == 1:
            resposta = _Resposta(conteudo, falhar=True)
            resposta.headers = {"Content-Length": str(len(conteudo))}
            return resposta
        faixa = requisicao.headers.get("Range", "")
        inicio = int(faixa.removeprefix("bytes=").removesuffix("-"))
        resposta = _Resposta(conteudo[inicio:], status=206)
        resposta.headers = {
            "Content-Length": str(len(conteudo) - inicio),
            "Content-Range": f"bytes {inicio}-{len(conteudo) - 1}/{len(conteudo)}",
        }
        return resposta

    destino = tmp_path / "arquivo.zip"
    baixar_com_retomada(
        "https://exemplo.invalid/arquivo.zip", destino,
        espera_inicial=0, abrir=abrir,
    )
    assert destino.read_bytes() == conteudo
    assert pedidos[1].get("Range") == "bytes=400-"
    assert not (tmp_path / "arquivo.zip.part").exists()


def test_download_404_nao_tenta_de_novo(tmp_path):
    chamadas = []

    def abrir(requisicao, timeout=None):
        chamadas.append(requisicao)
        raise urllib.error.HTTPError(requisicao.full_url, 404, "não achou", {}, None)

    with pytest.raises(IngestaoError, match="não encontrado"):
        baixar_com_retomada(
            "https://exemplo.invalid/x.zip", tmp_path / "x.zip",
            espera_inicial=0, abrir=abrir,
        )
    assert len(chamadas) == 1


# ---------------------------------------------------------------- Censo


def test_ler_censo_junta_tabelas_e_conta_descartes(tmp_path):
    caminho = gerar_censo_zip(tmp_path / "censo.zip")
    escolas, relatorio = ler_censo(caminho)
    assert relatorio["escolas_gravadas"] == 4
    alfa = next(e for e in escolas if e["codigo_inep"] == "32000001")
    assert alfa["rede"] == "municipal"
    assert alfa["situacao"] == "em_atividade"
    assert alfa["matriculas_total"] == 500
    assert alfa["docentes"] == 25
    assert alfa["infra_biblioteca"] == 1
    beta = next(e for e in escolas if e["codigo_inep"] == "32000002")
    assert beta["infra_internet"] is None  # vazio é faltante, nunca zero
    filial = next(e for e in escolas if e["codigo_inep"] == "32000003")
    assert filial["situacao"] == "paralisada"
    assert filial["matriculas_total"] is None


def test_ler_censo_schema_divergente_aborta(tmp_path):
    caminho = gerar_censo_zip(
        tmp_path / "censo.zip", omitir_colunas={"QT_DOC_BAS", "IN_BIBLIOTECA"}
    )
    with pytest.raises(IngestaoError, match="QT_DOC_BAS"):
        ler_censo(caminho)


def test_ler_censo_descarta_linha_invalida_contando(tmp_path):
    escolas = [
        ("32000001", "ESCOLA A", "3205309", "Vitória", "ES", "3", "1", "1", {}),
        ("32000001", "ESCOLA A DUPLICADA", "3205309", "Vitória", "ES", "3", "1", "1", {}),
        ("32000009", "ESCOLA SEM MUNICIPIO", "123", "?", "ES", "3", "1", "1", {}),
        ("32000010", "ESCOLA SITUACAO X", "3205309", "Vitória", "ES", "3", "1", "9", {}),
    ]
    caminho = gerar_censo_zip(tmp_path / "censo.zip", escolas=escolas)
    gravadas, relatorio = ler_censo(caminho)
    assert [e["codigo_inep"] for e in gravadas] == ["32000001"]
    descartes = relatorio["descartes_por_motivo"]
    assert descartes["escola_codigo_duplicado"] == 1
    assert descartes["escola_municipio_invalido"] == 1
    assert descartes["escola_situacao_desconhecida"] == 1


# ---------------------------------------------------------------- IDEB


def test_ler_ideb_formato_longo_e_faltante_nunca_zero(tmp_path):
    diretorio = gerar_ideb_dir(tmp_path / "ideb")
    registros, relatorio = ler_ideb(
        diretorio / "divulgacao_anos_iniciais_municipios_2025.zip",
        "anos_iniciais",
        "municipios",
    )
    municipal = [r for r in registros if r["rede"] == "municipal"
                 and r["codigo_ibge"] == "3205309"]
    por_ano = {r["ano"]: r for r in municipal}
    assert por_ano[2019]["ideb"] == 6.0
    assert por_ano[2021]["ideb"] is None  # '-' é faltante explícito, nunca zero
    assert por_ano[2025]["ideb"] == 6.5
    assert por_ano[2025]["indicador_rendimento"] == 0.95
    assert por_ano[2025]["nota_saeb_media"] == 6.8
    assert relatorio["descartes_por_motivo"]["linha_sem_uf_valida"] == 2
    assert relatorio["componentes_encontrados"] == {
        "indicador_rendimento": True,
        "nota_saeb_media": True,
    }


def test_ler_ideb_escola_sem_ideb_nao_vira_zero(tmp_path):
    diretorio = gerar_ideb_dir(tmp_path / "ideb")
    registros, _ = ler_ideb(
        diretorio / "divulgacao_anos_finais_escolas_2025.zip",
        "anos_finais",
        "escolas",
    )
    beta = {r["ano"]: r for r in registros if r["codigo_inep"] == "32000002"}
    assert beta[2023]["ideb"] == 5.3
    assert beta[2025]["ideb"] is None


def test_ler_ideb_md5_divergente_aborta(tmp_path):
    diretorio = gerar_ideb_dir(tmp_path / "ideb")
    caminho = diretorio / "divulgacao_anos_iniciais_escolas_2025.zip"
    with zipfile.ZipFile(caminho, "a") as zf:
        zf.writestr("divulgacao_anos_iniciais_escolas_2025.md5", "0" * 32)
    with pytest.raises(IngestaoError, match="MD5"):
        ler_ideb(caminho, "anos_iniciais", "escolas")


# ---------------------------------------------------------------- publicação


def test_pipeline_completo_e_metadados(tmp_path):
    destino = gerar_base(tmp_path)
    metadados = ler_metadados(destino)
    assert metadados["anos_censo"] == [2025]
    assert metadados["anos_ideb"] == [2019, 2021, 2023, 2025]
    assert metadados["censo"]["escolas_gravadas"] == 4
    assert len(metadados["ideb"]["arquivos"]) == 6


def test_falha_nao_altera_base_anterior(tmp_path):
    destino = gerar_base(tmp_path)
    antes = hashlib.md5(destino.read_bytes()).hexdigest()
    censo_ruim = gerar_censo_zip(
        tmp_path / "censo_ruim.zip", omitir_colunas={"QT_MAT_BAS"}
    )
    with pytest.raises(IngestaoError):
        executar_ingestao(
            destino, ano_censo=2025, censo_zip=censo_ruim, sem_ideb=True
        )
    assert hashlib.md5(destino.read_bytes()).hexdigest() == antes


def test_preserva_anos_acumulados_e_parte_nao_carregada(tmp_path):
    destino = gerar_base(tmp_path)
    censo_2024 = gerar_censo_zip(tmp_path / "microdados_censo_escolar_2024_.zip")
    executar_ingestao(
        destino, ano_censo=2024, censo_zip=censo_2024, sem_ideb=True,
        sem_rendimento=True,
    )
    metadados = ler_metadados(destino)
    assert metadados["anos_censo"] == [2024, 2025]
    assert metadados["anos_ideb"] == [2019, 2021, 2023, 2025]
    executar_ingestao(
        destino, ano_censo=2024, censo_zip=censo_2024, sem_ideb=True,
        sem_rendimento=True, recriar=True,
    )
    metadados = ler_metadados(destino)
    assert metadados["anos_censo"] == [2024]
    assert metadados["anos_ideb"] == []


def test_main_com_arquivos_locais(tmp_path, capsys):
    censo = gerar_censo_zip(tmp_path / "microdados_censo_escolar_2025_.zip")
    ideb = gerar_ideb_dir(tmp_path / "ideb")
    destino = tmp_path / "dados" / "escolas.db"
    codigo = ingestao.main([
        "--destino", str(destino),
        "--ano-censo", "2025", "--censo-zip", str(censo),
        "--ano-ideb", "2025", "--ideb-dir", str(ideb),
        "--sem-rendimento",
    ])
    assert codigo == 0
    assert destino.is_file()
    assert '"anos_censo": [' in capsys.readouterr().out
