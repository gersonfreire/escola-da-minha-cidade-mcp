"""Testes offline do servidor, da fonte e da configuração."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from escola_da_minha_cidade_mcp import __version__
from escola_da_minha_cidade_mcp.config import Config
from escola_da_minha_cidade_mcp.fonte import cruzamento_sugerido, montar_fonte
from escola_da_minha_cidade_mcp.server import cobertura_e_metodologia, mcp

RAIZ = Path(__file__).resolve().parents[1]

# Teto de descrições no padrão dos projetos irmãos.
MAX_DESCRICAO = 400
MAX_TOTAL_DESCRICOES = 6_000


def test_versao_coerente():
    assert __version__ == "0.17.0"
    server_json = json.loads((RAIZ / "server.json").read_text(encoding="utf-8"))
    assert server_json["version"] == __version__
    assert server_json["packages"][0]["version"] == __version__
    assert server_json["name"] == "io.github.gersonfreire/escola-da-minha-cidade-mcp"
    assert len(server_json["description"]) <= 100


def test_marcador_mcp_name_no_readme_do_pacote():
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "<!-- mcp-name: io.github.gersonfreire/escola-da-minha-cidade-mcp -->" in readme


def test_readmes_citam_os_quatro_projetos():
    for nome in ("README.md", "README.en.md"):
        texto = (RAIZ / nome).read_text(encoding="utf-8")
        for projeto in (
            "escola-da-minha-cidade-mcp",
            "mcp-portal-transparencia",
            "preco-na-bomba-mcp",
            "siconfi-mcp",
        ):
            assert projeto in texto, (nome, projeto)


def test_cobertura_declara_estado_e_limitacoes(monkeypatch, tmp_path):
    monkeypatch.setenv(
        "ESCOLA_DA_MINHA_CIDADE_BASE", str(tmp_path / "nao-existe.db")
    )
    resposta = cobertura_e_metodologia()
    assert resposta["estado"] == "mvp_sem_base_local"
    assert resposta["ferramentas_disponiveis"] == [
        "escolas_da_cidade",
        "ficha_da_escola",
        "buscar_escola_por_nome",
        "comparar_escolas_da_familia",
        "escolas_que_avancaram_cidade",
        "escolas_sem_itens_essenciais_cidade",
        "tamanho_das_turmas_cidade",
        "inclusao_educacao_especial_cidade",
        "ideb_da_cidade",
        "infraestrutura_escolar",
        "raio_x_educacao_cidade",
        "comparar_educacao_cidades",
        "evolucao_ideb_cidade",
        "rendimento_escolar_cidade",
        "pressao_por_vagas_cidade",
        "caminho_do_aluno_cidade",
        "cobertura_e_metodologia",
    ]
    assert "enem_da_cidade" not in resposta["ferramentas_disponiveis"]
    texto = json.dumps(resposta, ensure_ascii=False)
    assert "ENEM" in texto and "2015" in texto
    assert resposta["fonte"]["ano_censo"] == 2025
    assert resposta["fonte"]["limitacoes"]


def test_fonte_e_cruzamento():
    fonte = montar_fonte(ano_censo=2025, amostra=10)
    assert fonte["fonte_oficial"].startswith("INEP")
    assert fonte["amostra"] == 10
    cruzamento = cruzamento_sugerido("3205309")
    assert cruzamento["identificador"] == {
        "tipo": "codigo_ibge_municipio",
        "valor": "3205309",
    }
    assert cruzamento["projetos_irmaos"] == [
        "mcp-portal-transparencia",
        "preco-na-bomba-mcp",
        "siconfi-mcp",
    ]


def test_config_do_ambiente(monkeypatch):
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_BASE", "/tmp/escolas.db")
    monkeypatch.setenv("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA", "0")
    config = Config.do_ambiente()
    assert str(config.caminho_base) == "/tmp/escolas.db"
    assert config.pedido_estrela is False
    assert config.transporte == "stdio"


def test_ferramentas_registradas_e_teto_de_descricoes():
    ferramentas = asyncio.run(mcp.list_tools())
    assert [f.name for f in ferramentas] == [
        "escolas_da_cidade",
        "ficha_da_escola",
        "buscar_escola_por_nome",
        "comparar_escolas_da_familia",
        "escolas_que_avancaram_cidade",
        "escolas_sem_itens_essenciais_cidade",
        "tamanho_das_turmas_cidade",
        "inclusao_educacao_especial_cidade",
        "ideb_da_cidade",
        "infraestrutura_escolar",
        "raio_x_educacao_cidade",
        "comparar_educacao_cidades",
        "evolucao_ideb_cidade",
        "rendimento_escolar_cidade",
        "pressao_por_vagas_cidade",
        "caminho_do_aluno_cidade",
        "cobertura_e_metodologia",
    ]
    total = sum(len(f.description or "") for f in ferramentas)
    assert total <= MAX_TOTAL_DESCRICOES
    for ferramenta in ferramentas:
        assert len(ferramenta.description or "") <= MAX_DESCRICAO
