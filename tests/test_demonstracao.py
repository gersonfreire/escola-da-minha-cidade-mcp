"""Modo demonstração (#13): somente leitura, limite de taxa e teto.

Sem internet e sem hospedagem: o app ASGI é chamado em processo e o
middleware de tetos é exercitado com relógio falso. A decisão de não
hospedar/contratar agora está em docs/demonstracao.md.
"""

import asyncio
import json
import sqlite3
from datetime import datetime, timezone

import pytest

try:
    import httpx2 as httpx
except ImportError:  # pragma: no cover
    import httpx

from escola_da_minha_cidade_mcp import demonstracao, server, servidor_http
from escola_da_minha_cidade_mcp.demonstracao import (
    ConfiguracaoDemonstracaoInvalida,
    Demonstracao,
    LimiteDemonstracao,
)
from escola_da_minha_cidade_mcp.servidor_http import (
    ConfiguracaoInvalida,
    Protecao,
)

INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "teste", "version": "1"},
    },
}
CAB = {"accept": "application/json, text/event-stream",
       "content-type": "application/json"}


async def _sequencia(demo, pedidos):
    """Várias requisições no mesmo app: os contadores são do processo."""
    app, _ = servidor_http.criar_app(
        server.mcp, host="0.0.0.0", demonstracao=demo
    )
    interno = app.app  # LimiteDemonstracao envolve o app do SDK
    respostas = []
    async with interno.router.lifespan_context(interno):
        for pedido in pedidos:
            cliente = pedido.get("cliente", ("203.0.113.10", 1234))
            transporte = httpx.ASGITransport(app=app, client=cliente)
            async with httpx.AsyncClient(
                transport=transporte,
                base_url="http://demonstracao.exemplo",
            ) as http:
                if pedido.get("metodo", "POST") == "GET":
                    respostas.append(await http.get(
                        pedido.get("caminho", "/health"),
                        headers=pedido.get("cabecalhos") or {},
                    ))
                else:
                    respostas.append(await http.post(
                        pedido.get("caminho", "/mcp"), json=INIT,
                        headers={**CAB, **(pedido.get("cabecalhos") or {})},
                    ))
    return respostas


def test_configuracao_padrao_e_invalida(monkeypatch):
    monkeypatch.delenv(demonstracao.ENV_DEMONSTRACAO, raising=False)
    assert Demonstracao.do_ambiente().ativa is False
    monkeypatch.setenv(demonstracao.ENV_DEMONSTRACAO, "1")
    demo = Demonstracao.do_ambiente()
    assert demo.ativa
    assert demo.limite_por_minuto == 30
    assert demo.teto_mensal == 50_000
    assert demo.confiar_proxy is False
    for nome, valor in [
        (demonstracao.ENV_LIMITE_POR_MINUTO, "0"),
        (demonstracao.ENV_LIMITE_POR_MINUTO, "muitas"),
        (demonstracao.ENV_TETO_MENSAL, "-1"),
        (demonstracao.ENV_TETO_MENSAL, "999999999"),
    ]:
        monkeypatch.setenv(nome, valor)
        with pytest.raises(ConfiguracaoDemonstracaoInvalida):
            Demonstracao.do_ambiente()
        monkeypatch.delenv(nome)


def test_limite_por_origem_com_retry_after():
    demo = Demonstracao(ativa=True, limite_por_minuto=2, teto_mensal=100)
    primeira, segunda, recusada, outra = asyncio.run(_sequencia(demo, [
        {}, {}, {}, {"cliente": ("203.0.113.11", 1234)},
    ]))
    assert primeira.status_code == 200
    assert segunda.status_code == 200
    assert recusada.status_code == 429
    assert int(recusada.headers["retry-after"]) >= 1
    assert recusada.headers["cache-control"] == "no-store"
    corpo = recusada.json()
    assert "Limite de requisições por minuto" in corpo["erro"]
    assert corpo["demonstracao"]["teto_mensal_requisicoes"] == 100
    assert "instalacao_local_completa" in corpo["demonstracao"]
    # Outra origem, outra janela: o limite é por origem, não global.
    assert outra.status_code == 200


def test_teto_mensal_global_e_health_fora_dos_tetos(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "ESCOLA_DA_MINHA_CIDADE_BASE", str(tmp_path / "escolas-leve.db")
    )
    monkeypatch.setenv(demonstracao.ENV_DEMONSTRACAO, "1")
    demo = Demonstracao(ativa=True, limite_por_minuto=100, teto_mensal=2)
    # Teto mensal é global: origem nova também recebe 429. O
    # healthcheck, na mesma sequência, passa fora dos tetos.
    primeira, segunda, recusada, saude = asyncio.run(_sequencia(demo, [
        {},
        {"cliente": ("203.0.113.11", 1)},
        {"cliente": ("203.0.113.12", 1)},
        {"metodo": "GET", "caminho": "/health"},
    ]))
    assert primeira.status_code == 200
    assert segunda.status_code == 200
    assert recusada.status_code == 429
    assert "Teto mensal" in recusada.json()["erro"]
    assert int(recusada.headers["retry-after"]) > 60
    assert saude.status_code == 200
    assert saude.json()["demonstracao"] is True


def test_janela_e_mes_viram_com_relogio_falso():
    instantes = {"agora": datetime(2026, 12, 31, 23, 59,
                                    tzinfo=timezone.utc),
                 "mono": 0.0}
    chamadas = []

    async def app(scope, receive, send):
        chamadas.append(scope["path"])
        await send({"type": "http.response.start", "status": 200,
                    "headers": [(b"content-length", b"2")]})
        await send({"type": "http.response.body", "body": b"ok"})

    demo = Demonstracao(ativa=True, limite_por_minuto=1, teto_mensal=1)
    limite = LimiteDemonstracao(
        app, demo, "/mcp",
        agora=lambda: instantes["agora"],
        monotonico=lambda: instantes["mono"],
    )

    def chamar():
        respostas = []

        async def send(mensagem):
            respostas.append(mensagem)

        asyncio.run(limite(
            {"type": "http", "path": "/mcp", "headers": [],
             "client": ("203.0.113.10", 1)},
            None, send,
        ))
        return respostas[0]["status"]

    assert chamar() == 200
    assert chamar() == 429  # janela de um minuto e teto do mês
    # Mês novo e janela vencida: volta a responder, sem reiniciar.
    instantes["agora"] = datetime(2027, 1, 1, 0, 1, tzinfo=timezone.utc)
    instantes["mono"] = 61.0
    assert chamar() == 200
    assert chamadas == ["/mcp", "/mcp"]
    # Origem guardada só como resumo, nunca o endereço.
    assert all("203.0.113" not in origem
               for origem in limite._contadores.por_origem)


def test_origem_atras_de_proxy_so_com_confianca_explicita():
    cab = {"x-forwarded-for": "198.51.100.7, 10.0.0.1"}
    forjado = {"x-forwarded-for": "198.51.100.99"}
    sem_confianca = Demonstracao(ativa=True, limite_por_minuto=1,
                                 teto_mensal=100)
    # Sem confiar no proxy, trocar o cabeçalho não troca a origem.
    respostas = asyncio.run(_sequencia(sem_confianca, [
        {"cabecalhos": cab}, {"cabecalhos": forjado},
    ]))
    assert [r.status_code for r in respostas] == [200, 429]
    com_confianca = Demonstracao(ativa=True, limite_por_minuto=1,
                                 teto_mensal=100, confiar_proxy=True)
    respostas = asyncio.run(_sequencia(com_confianca, [
        {"cabecalhos": cab}, {"cabecalhos": forjado},
        {"cabecalhos": cab},
    ]))
    assert [r.status_code for r in respostas] == [200, 200, 429]


def test_demonstracao_nao_combina_com_protecao_e_libera_exposicao(monkeypatch):
    monkeypatch.delenv(servidor_http.ENV_SEM_AUTENTICACAO, raising=False)
    demo = Demonstracao(ativa=True)
    # Pública com tetos: pode escutar fora da máquina local sem chave.
    servidor_http.verificar_exposicao("0.0.0.0", Protecao(), demo)
    # Mas nunca meio pública, meio protegida.
    for protecao in (Protecao(token="t" * 32),
                     Protecao(segredo="s" * 24),
                     Protecao(tokens_por_usuario=(("ana", "a" * 32),))):
        with pytest.raises(ConfiguracaoInvalida):
            servidor_http.verificar_exposicao("0.0.0.0", protecao, demo)
        with pytest.raises(ConfiguracaoInvalida):
            servidor_http.criar_app(
                server.mcp, host="0.0.0.0",
                protecao=protecao, demonstracao=demo,
            )
    assert servidor_http.MAX_SESSOES_DEMONSTRACAO == 100
    assert servidor_http.MAX_CORPO_DEMONSTRACAO == 256 * 1024


def _base(tmp_path, tabelas):
    caminho = tmp_path / "base.db"
    conexao = sqlite3.connect(caminho)
    for tabela in tabelas:
        conexao.execute(f"CREATE TABLE {tabela} (id INTEGER)")
    conexao.commit()
    conexao.close()
    return caminho


def test_base_da_demonstracao_e_so_a_leve_preprovisionada(tmp_path):
    leve = _base(tmp_path, ["escolas_municipio", "metadados"])
    assert demonstracao.validar_base_demonstracao(leve) == leve
    caminho_completa = tmp_path / "completa.db"
    conexao = sqlite3.connect(caminho_completa)
    conexao.execute("CREATE TABLE escolas (id INTEGER)")
    conexao.execute("CREATE TABLE escolas_municipio (id INTEGER)")
    conexao.commit()
    conexao.close()
    with pytest.raises(ConfiguracaoDemonstracaoInvalida):
        demonstracao.validar_base_demonstracao(caminho_completa)
    with pytest.raises(ConfiguracaoDemonstracaoInvalida):
        demonstracao.validar_base_demonstracao(tmp_path / "nao-existe.db")
    with pytest.raises(ConfiguracaoDemonstracaoInvalida):
        demonstracao.validar_base_demonstracao(None)


def test_resposta_declara_demonstracao_e_sem_pedido_de_estrela(
        tmp_path, monkeypatch):
    monkeypatch.setenv(demonstracao.ENV_DEMONSTRACAO, "1")
    monkeypatch.setenv(
        "ESCOLA_DA_MINHA_CIDADE_BASE", str(tmp_path / "nao-existe.db")
    )
    server._respostas_por_sessao.clear()
    for _ in range(6):
        resposta = server.cobertura_e_metodologia()
        aviso = resposta["demonstracao"]
        assert aviso["base"] == "leve"
        assert aviso["limite_por_minuto_por_origem"] == 30
        assert aviso["teto_mensal_requisicoes"] == 50_000
        assert aviso["disponibilidade_garantida"] is False
        assert "apoio_ao_projeto" not in resposta
    server._respostas_por_sessao.clear()
    texto = json.dumps(resposta, ensure_ascii=False)
    assert "instalacao_local_completa" in texto


def test_demonstracao_exige_http_e_base_leve_na_subida(tmp_path, monkeypatch):
    monkeypatch.setenv(demonstracao.ENV_DEMONSTRACAO, "1")
    monkeypatch.delenv("MCP_TRANSPORT", raising=False)
    with pytest.raises(SystemExit):
        server.main([])
    # HTTP sem base leve pré-provisionada: recusa antes de subir,
    # sem baixar nada a pedido de visitante.
    monkeypatch.setenv(
        "ESCOLA_DA_MINHA_CIDADE_BASE", str(tmp_path / "nao-existe.db")
    )
    with pytest.raises(SystemExit):
        server.main(["--transporte", "http", "--host", "0.0.0.0"])
