"""Testes offline das taxas de rendimento: ingestão, ferramenta e raio-x."""

from __future__ import annotations

import sqlite3

import pytest
from fixtures_base import (
    gerar_base,
    gerar_censo_zip,
    gerar_ideb_dir,
    gerar_rendimento_tecnico_zip,
    gerar_rendimento_xlsx,
)

from escola_da_minha_cidade_mcp import consultas, server
from escola_da_minha_cidade_mcp.ingestao import (
    IngestaoError,
    executar_ingestao,
    ler_metadados,
    ler_rendimento,
)


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    return gerar_base(tmp_path_factory.mktemp("base-rendimento"))


@pytest.fixture(autouse=True)
def _ambiente_limpo(monkeypatch):
    server._respostas_por_sessao.clear()
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_BASE", raising=False)
    monkeypatch.delenv("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA", raising=False)
    yield
    server._respostas_por_sessao.clear()


# ---------------------------------------------------------------- ingestão


def test_ler_rendimento_detecta_abas_etapas_e_faltante(tmp_path):
    caminho = gerar_rendimento_xlsx(tmp_path / "taxas_2024.xlsx")
    registros, relatorio = ler_rendimento(caminho)
    assert relatorio["anos"] == [2024]
    assert relatorio["taxa_nao_resposta_na_fonte"] is True
    assert relatorio["municipios"] == 2
    # Localização Urbana fica fora; só a Total entra.
    assert relatorio["descartes_por_motivo"]["localizacao_nao_total"] == 4
    municipal = next(
        r for r in registros
        if r["codigo_ibge"] == "3205309" and r["rede"] == "municipal"
        and r["etapa"] == "anos_iniciais"
    )
    assert municipal["taxa_aprovacao"] == 98.0
    assert municipal["taxa_reprovacao"] == 1.5
    assert municipal["taxa_abandono"] == 0.5
    assert municipal["taxa_nao_resposta"] == 0.2
    # `--` é faltante explícito, nunca zero.
    sem_medio = next(
        r for r in registros
        if r["codigo_ibge"] == "3205309" and r["rede"] == "municipal"
        and r["etapa"] == "ensino_medio"
    )
    assert sem_medio["taxa_aprovacao"] is None
    assert sem_medio["taxa_abandono"] is None


def test_ler_rendimento_sem_aba_de_taxa_aborta(tmp_path):
    caminho = gerar_rendimento_xlsx(
        tmp_path / "taxas_2024.xlsx", omitir_abas={"Taxa de Abandono"}
    )
    with pytest.raises(IngestaoError, match="abandono"):
        ler_rendimento(caminho)


def test_ler_rendimento_sem_nao_resposta_declara_ausencia(tmp_path):
    caminho = gerar_rendimento_xlsx(
        tmp_path / "taxas_2024.xlsx", omitir_abas={"Taxa de Não Resposta"}
    )
    registros, relatorio = ler_rendimento(caminho)
    assert relatorio["taxa_nao_resposta_na_fonte"] is False
    assert all(r["taxa_nao_resposta"] is None for r in registros)


def test_ler_rendimento_formato_tecnico_do_arquivo_real(tmp_path):
    caminho = gerar_rendimento_tecnico_zip(
        tmp_path / "tx_rend_municipios_2025.zip"
    )
    registros, relatorio = ler_rendimento(caminho)
    assert relatorio["formato"] == "tecnico_inep"
    assert relatorio["anos"] == [2025]
    # O arquivo real não traz a taxa de não resposta: ausência declarada.
    assert relatorio["taxa_nao_resposta_na_fonte"] is False
    assert relatorio["municipios"] == 2
    # Urbana fora, rodapé de fonte fora; só localização Total entra.
    assert relatorio["descartes_por_motivo"] == {
        "linha_sem_municipio_valido": 1,
        "localizacao_nao_total": 1,
    }
    municipal = next(
        r for r in registros
        if r["codigo_ibge"] == "3205309" and r["rede"] == "municipal"
        and r["etapa"] == "anos_iniciais"
    )
    assert municipal["taxa_aprovacao"] == 99.2
    assert municipal["taxa_reprovacao"] == 0.6
    assert municipal["taxa_abandono"] == 0.2
    assert municipal["taxa_nao_resposta"] is None
    # `--` é faltante explícito, nunca zero.
    sem_medio = next(
        r for r in registros
        if r["codigo_ibge"] == "3205309" and r["rede"] == "municipal"
        and r["etapa"] == "ensino_medio"
    )
    assert sem_medio["taxa_aprovacao"] is None
    assert sem_medio["taxa_abandono"] is None


def test_ler_rendimento_tecnico_sem_coluna_aborta(tmp_path):
    caminho = gerar_rendimento_tecnico_zip(
        tmp_path / "tx_rend_municipios_2025.zip",
        omitir_colunas={"3_CAT_MED"},
    )
    with pytest.raises(IngestaoError, match="3_CAT_MED"):
        ler_rendimento(caminho)


def test_download_automatico_das_taxas_com_volta_de_ano(tmp_path):
    # Sem --rendimento-arquivo, o comando baixa o ZIP oficial; edição
    # do ano corrente ausente volta ano a ano até achar a publicada.
    fixture = gerar_rendimento_tecnico_zip(
        tmp_path / "fixture_2025.zip", ano=2025
    )
    urls = []

    def baixar_fake(url, destino):
        urls.append(url)
        if "_2025.zip" not in url:
            raise IngestaoError(f"Arquivo não encontrado (HTTP 404): {url}")
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(fixture.read_bytes())
        return destino

    destino = tmp_path / "dados" / "escolas.db"
    relatorio = executar_ingestao(
        destino, sem_censo=True, sem_ideb=True, baixar=baixar_fake
    )
    assert urls[-1].endswith(
        "/indicadores_educacionais/2025/tx_rend_municipios_2025.zip"
    )
    assert relatorio["arquivos"]["rendimento"]["ano"] == 2025
    assert relatorio["arquivos"]["rendimento"]["url"] == urls[-1]
    assert ler_metadados(destino)["anos_rendimento"] == [2025]
    resposta = consultas.rendimento_escolar_cidade(
        "Vitória", "ES", rede="municipal", etapa="anos_iniciais",
        caminho_base=destino,
    )
    assert resposta["ano_rendimento"] == 2025
    assert resposta["taxas"][0]["taxa_aprovacao"] == 99.2


def test_pipeline_preserva_anos_de_rendimento(tmp_path):
    destino = gerar_base(tmp_path)
    assert ler_metadados(destino)["anos_rendimento"] == [2024]
    taxas_2023 = gerar_rendimento_xlsx(
        tmp_path / "taxas_2023.xlsx", ano=2023
    )
    executar_ingestao(
        destino, sem_censo=True, sem_ideb=True,
        rendimento_arquivo=taxas_2023,
    )
    metadados = ler_metadados(destino)
    assert metadados["anos_rendimento"] == [2023, 2024]
    assert metadados["anos_censo"] == [2025]
    # Rodada com --sem-rendimento preserva o acumulado sem baixar nada.
    executar_ingestao(
        destino, sem_censo=True, sem_ideb=True, sem_rendimento=True
    )
    assert ler_metadados(destino)["anos_rendimento"] == [2023, 2024]


# ---------------------------------------------------------------- ferramenta


def test_rendimento_por_rede_e_etapa_com_denominador(base):
    resposta = consultas.rendimento_escolar_cidade(
        "Vitória", "ES", caminho_base=base
    )
    assert resposta["municipio"]["codigo_ibge"] == "3205309"
    assert resposta["ano_rendimento"] == 2024
    assert "aprovado + reprovado + abandono" in resposta["denominador"]
    taxas = {(t["etapa"], t["rede"]): t for t in resposta["taxas"]}
    municipal = taxas[("anos_iniciais", "municipal")]
    assert municipal["taxa_aprovacao"] == 98.0
    assert municipal["taxa_abandono"] == 0.5
    assert municipal["soma_aprovacao_reprovacao_abandono"] == 100.0
    assert "situação informada" in municipal["denominador"]
    # Faltante: sem campo de taxa, com motivo, nunca zero.
    medio_municipal = taxas[("ensino_medio", "municipal")]
    assert "taxa_aprovacao" not in medio_municipal
    assert "taxa_abandono" in medio_municipal["faltantes"]
    assert "nunca" in medio_municipal["motivo_faltante"] or (
        "não é zero" in medio_municipal["motivo_faltante"]
    )
    assert resposta["fonte"]["ano_rendimento"] == 2024
    assert resposta["cruzamento_sugerido"]["identificador"]["valor"] == "3205309"
    assert any("não ordene" in alerta for alerta in resposta["alertas"])


def test_rendimento_filtros_e_recusas(base):
    filtrada = consultas.rendimento_escolar_cidade(
        codigo_ibge="3205309", etapa="anos_finais", rede="estadual",
        caminho_base=base,
    )
    assert len(filtrada["taxas"]) == 1
    assert filtrada["taxas"][0]["taxa_reprovacao"] == 6.0

    ano_fora = consultas.rendimento_escolar_cidade(
        "Vitória", "ES", ano=1999, caminho_base=base
    )
    assert "anos disponíveis: [2024]" in ano_fora["erro"]

    etapa_fora = consultas.rendimento_escolar_cidade(
        "Vitória", "ES", etapa="creche", caminho_base=base
    )
    assert "fora do cálculo" in etapa_fora["erro"]

    sem_dado = consultas.rendimento_escolar_cidade(
        "Serra", "ES", rede="estadual", caminho_base=base
    )
    assert sem_dado["taxas"] == []
    assert any("ausência não é zero" in a for a in sem_dado["alertas"])


def test_rendimento_base_antiga_sem_tabela_recusa_com_instrucao(tmp_path):
    # Base gerada sem as taxas (como as anteriores a esta ferramenta).
    censo = gerar_censo_zip(tmp_path / "microdados_censo_escolar_2025_.zip")
    ideb = gerar_ideb_dir(tmp_path / "ideb")
    destino = tmp_path / "dados" / "escolas.db"
    executar_ingestao(
        destino, ano_censo=2025, ano_ideb=2025, censo_zip=censo,
        ideb_dir=ideb, sem_rendimento=True,
    )
    # Simula a base antiga de verdade: sem a tabela nova.
    conexao = sqlite3.connect(destino)
    conexao.execute("DROP TABLE rendimento_municipio")
    conexao.commit()
    conexao.close()

    resposta = consultas.rendimento_escolar_cidade(
        "Vitória", "ES", caminho_base=destino
    )
    assert "ainda não tem as taxas" in resposta["erro"]
    assert "escola-da-minha-cidade-atualizar" in resposta["instrucao"]
    assert "taxas" not in resposta

    # No raio-x, a seção falha parcial sem derrubar as outras.
    raio = consultas.raio_x_educacao_cidade(
        "Vitória", "ES", caminho_base=destino
    )
    assert raio["parcial"] is True
    assert "erro" in raio["rendimento_escolar"]
    assert raio["rede_escolar"]["matriculas_total"] == 1300
    assert raio["ideb"]["series"]


def test_raio_x_traz_secao_de_rendimento(base):
    resposta = consultas.raio_x_educacao_cidade(
        "Vitória", "ES", caminho_base=base
    )
    assert "parcial" not in resposta
    assert resposta["ano_rendimento"] == 2024
    secao = resposta["rendimento_escolar"]
    assert secao["ano_rendimento"] == 2024
    taxas = {(t["etapa"], t["rede"]): t for t in secao["taxas"]}
    assert taxas[("ensino_medio", "total")]["taxa_abandono"] == 4.0
    assert resposta["fonte"]["ano_rendimento"] == 2024
    assert any(
        "taxas de rendimento de 2024" in alerta
        for alerta in resposta["alertas"]
    )


def test_cobertura_declara_rendimento(base):
    resposta = consultas.cobertura_e_metodologia(caminho_base=base)
    assert "rendimento_escolar_cidade" in resposta["ferramentas_disponiveis"]
    assert resposta["base_local"]["anos_rendimento"] == [2024]
    assert resposta["base_local"]["registros"]["rendimento_municipio"] == 15
    assert resposta["fonte"]["ano_rendimento"] == 2024
    texto = " ".join(resposta["metodologia"] + resposta["limitacoes"])
    assert "denominador" in texto and "não resposta" in texto


def test_servidor_rendimento_cruzamento_e_exportacao(base, monkeypatch):
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", str(base))
    resposta = server.rendimento_escolar_cidade("Vitória", "ES")
    assert resposta["cruzamento_sugerido"]["identificador"]["valor"] == "3205309"
    markdown = server.rendimento_escolar_cidade(
        "Vitória", "ES", formato="markdown"
    )
    assert "rendimento escolar da cidade" in markdown["conteudo"]
    assert "Ano das taxas de rendimento: 2024" in markdown["conteudo"]
    csv = server.rendimento_escolar_cidade("Vitória", "ES", formato="csv")
    assert "taxa_aprovacao" in csv["conteudo"]
    assert "apoio_ao_projeto" not in csv["conteudo"]
