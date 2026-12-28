"""OAuth 2.1 como resource server: JWT/JWKS, descoberta e metadados.

Sem internet: as chaves são geradas no teste e o JWKS/metadados vêm de
um buscador falso injetado no validador. Nenhuma ferramenta depende de
pagamento: OAuth é só uma forma a mais de autenticar no HTTP, ao lado
dos tokens estáticos, e o stdio não muda.
"""

import asyncio
import base64
import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa

try:
    import httpx2 as httpx
except ImportError:  # pragma: no cover
    import httpx

from escola_da_minha_cidade_mcp import oauth, server, servidor_http
from escola_da_minha_cidade_mcp.oauth import (
    ConfiguracaoOAuth,
    ErroEscopoInsuficiente,
    ErroOAuth,
    ValidadorOAuth,
)
from escola_da_minha_cidade_mcp.servidor_http import Protecao

EMISSOR = "https://login.exemplo.com.br"
RECURSO = "https://mcp.exemplo.com.br/mcp"
JWKS_URL = "https://login.exemplo.com.br/.well-known/jwks.json"
TOKEN_ESTATICO = "t" * 32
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
CAB = {"accept": "application/json, text/event-stream", "content-type": "application/json"}


def _b64(numero: int, tamanho: int | None = None) -> str:
    bruto = numero.to_bytes(tamanho or (numero.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(bruto).rstrip(b"=").decode()


@pytest.fixture(scope="module")
def chave_rsa():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def chave_ec():
    return ec.generate_private_key(ec.SECP256R1())


def _jwk_rsa(chave, kid="rsa-1"):
    numeros = chave.public_key().public_numbers()
    return {
        "kty": "RSA",
        "kid": kid,
        "use": "sig",
        "alg": "RS256",
        "n": _b64(numeros.n),
        "e": _b64(numeros.e),
    }


def _jwk_ec(chave, kid="ec-1"):
    numeros = chave.public_key().public_numbers()
    return {
        "kty": "EC",
        "kid": kid,
        "use": "sig",
        "alg": "ES256",
        "crv": "P-256",
        "x": _b64(numeros.x, 32),
        "y": _b64(numeros.y, 32),
    }


def _token(chave, kid="rsa-1", algoritmo="RS256", **claims):
    agora = int(time.time())
    base = {
        "iss": EMISSOR,
        "aud": RECURSO,
        "sub": "pessoa-123",
        "iat": agora - 10,
        "exp": agora + 600,
        "scope": "escolas:ler",
    }
    base.update(claims)
    for nome in [n for n, v in base.items() if v is None]:
        del base[nome]
    return jwt.encode(base, chave, algorithm=algoritmo, headers={"kid": kid})


class BuscadorFalso:
    def __init__(self, documentos):
        self.documentos = documentos
        self.chamadas = []

    def __call__(self, url):
        self.chamadas.append(url)
        documento = self.documentos.get(url)
        if documento is None:
            raise ErroOAuth("não encontrado (teste)")
        if isinstance(documento, Exception):
            raise documento
        return documento


def _validador(chave_rsa, buscador=None, relogio=None, **config):
    buscador = buscador or BuscadorFalso({JWKS_URL: {"keys": [_jwk_rsa(chave_rsa)]}})
    return ValidadorOAuth(
        ConfiguracaoOAuth(
            emissor=EMISSOR, recurso=RECURSO, jwks_url=JWKS_URL, **config
        ),
        buscador=buscador,
        relogio=relogio or time.monotonic,
    ), buscador


# ------------------------------------------------------------ validação


def test_token_valido_identidade_sem_expor_sub(chave_rsa):
    validador, buscador = _validador(chave_rsa, escopos_exigidos=("escolas:ler",))
    identidade = validador.validar(_token(chave_rsa))
    assert identidade.usuario.startswith("oauth:")
    assert "pessoa-123" not in identidade.usuario
    assert identidade.escopos == ("escolas:ler",)
    # Segunda validação usa o cache do JWKS, sem nova busca.
    validador.validar(_token(chave_rsa, sub="outra-pessoa"))
    assert buscador.chamadas == [JWKS_URL]


def test_token_ec_valido(chave_rsa, chave_ec):
    buscador = BuscadorFalso({JWKS_URL: {"keys": [_jwk_ec(chave_ec)]}})
    validador, _ = _validador(chave_rsa, buscador=buscador)
    token = _token(chave_ec, kid="ec-1", algoritmo="ES256")
    assert validador.validar(token).usuario.startswith("oauth:")


@pytest.mark.parametrize(
    "claims",
    [
        {"exp": int(time.time()) - 3600},  # expirado
        {"iss": "https://outro.exemplo.com.br"},  # emissor errado
        {"aud": "https://outro.exemplo.com.br/mcp"},  # outro recurso
        {"aud": None},
        {"sub": None},
        {"sub": ""},
        {"exp": None},
        {"nbf": int(time.time()) + 3600},  # ainda não vale
    ],
)
def test_token_invalido_recusado(chave_rsa, claims):
    validador, _ = _validador(chave_rsa)
    with pytest.raises(ErroOAuth):
        validador.validar(_token(chave_rsa, **claims))


def test_assinatura_de_outra_chave_e_kid_desconhecido(chave_rsa):
    outra = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    validador, _ = _validador(chave_rsa)
    with pytest.raises(ErroOAuth):
        validador.validar(_token(outra))  # mesmo kid, chave errada
    with pytest.raises(ErroOAuth):
        validador.validar(_token(chave_rsa, kid="nao-existe"))


def test_algoritmos_simetricos_e_none_recusados(chave_rsa):
    validador, _ = _validador(chave_rsa)
    agora = int(time.time())
    claims = {"iss": EMISSOR, "aud": RECURSO, "sub": "x", "exp": agora + 600}
    hs = jwt.encode(claims, "segredo-qualquer-com-mais-de-32-bytes", algorithm="HS256", headers={"kid": "rsa-1"})
    with pytest.raises(ErroOAuth):
        validador.validar(hs)
    nenhum = jwt.encode(claims, key="", algorithm="none", headers={"kid": "rsa-1"})
    with pytest.raises(ErroOAuth):
        validador.validar(nenhum)
    with pytest.raises(ErroOAuth):
        validador.validar("token-opaco-sem-pontos")


def test_escopo_faltante_e_scp_como_lista(chave_rsa):
    validador, _ = _validador(chave_rsa, escopos_exigidos=("escolas:ler",))
    with pytest.raises(ErroEscopoInsuficiente):
        validador.validar(_token(chave_rsa, scope="outro:escopo"))
    identidade = validador.validar(
        _token(chave_rsa, scope=None, scp=["escolas:ler", "extra"])
    )
    assert "escolas:ler" in identidade.escopos


def test_rotacao_de_chave_sem_reiniciar(chave_rsa):
    nova = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    buscador = BuscadorFalso({JWKS_URL: {"keys": [_jwk_rsa(chave_rsa)]}})
    agora = [1000.0]
    validador, _ = _validador(chave_rsa, buscador=buscador, relogio=lambda: agora[0])
    validador.validar(_token(chave_rsa))
    # O emissor rotaciona: JWKS passa a trazer a chave nova.
    buscador.documentos[JWKS_URL] = {"keys": [_jwk_rsa(nova, kid="rsa-2")]}
    agora[0] += oauth.INTERVALO_MINIMO_BUSCA_SEGUNDOS + 1
    identidade = validador.validar(_token(nova, kid="rsa-2"))
    assert identidade.usuario.startswith("oauth:")
    assert buscador.chamadas == [JWKS_URL, JWKS_URL]


def test_falha_de_busca_com_cache_nao_derruba(chave_rsa):
    buscador = BuscadorFalso({JWKS_URL: {"keys": [_jwk_rsa(chave_rsa)]}})
    agora = [1000.0]
    validador, _ = _validador(chave_rsa, buscador=buscador, relogio=lambda: agora[0])
    validador.validar(_token(chave_rsa))
    buscador.documentos[JWKS_URL] = ErroOAuth("emissor fora do ar (teste)")
    agora[0] += oauth.CACHE_JWKS_SEGUNDOS + 1
    # Cache vencido e busca falhando: a chave conhecida continua valendo.
    assert validador.validar(_token(chave_rsa)).usuario.startswith("oauth:")


# ------------------------------------------------------------ descoberta


def test_descoberta_pelos_metadados_do_emissor(chave_rsa):
    buscador = BuscadorFalso(
        {
            f"{EMISSOR}/.well-known/oauth-authorization-server": {
                "issuer": EMISSOR,
                "jwks_uri": JWKS_URL,
            },
            JWKS_URL: {"keys": [_jwk_rsa(chave_rsa)]},
        }
    )
    validador = ValidadorOAuth(
        ConfiguracaoOAuth(emissor=EMISSOR, recurso=RECURSO), buscador=buscador
    )
    assert validador.validar(_token(chave_rsa)).usuario.startswith("oauth:")


def test_descoberta_openid_com_caminho_no_emissor(chave_rsa):
    emissor = "https://login.exemplo.com.br/realms/escola"
    jwks = "https://login.exemplo.com.br/realms/escola/protocol/openid-connect/certs"
    buscador = BuscadorFalso(
        {
            # RFC 8414 não responde; o OpenID Connect Discovery responde.
            f"{emissor}/.well-known/openid-configuration": {
                "issuer": emissor,
                "jwks_uri": jwks,
            },
            jwks: {"keys": [_jwk_rsa(chave_rsa)]},
        }
    )
    validador = ValidadorOAuth(
        ConfiguracaoOAuth(emissor=emissor, recurso=RECURSO), buscador=buscador
    )
    token = _token(chave_rsa, iss=emissor)
    assert validador.validar(token).usuario.startswith("oauth:")
    assert buscador.chamadas[0] == (
        "https://login.exemplo.com.br"
        "/.well-known/oauth-authorization-server/realms/escola"
    )


def test_metadados_de_outro_emissor_recusados(chave_rsa):
    buscador = BuscadorFalso(
        {
            f"{EMISSOR}/.well-known/oauth-authorization-server": {
                "issuer": "https://outro.exemplo.com.br",
                "jwks_uri": JWKS_URL,
            },
            f"{EMISSOR}/.well-known/openid-configuration": {
                "issuer": "https://outro.exemplo.com.br",
                "jwks_uri": JWKS_URL,
            },
            JWKS_URL: {"keys": [_jwk_rsa(chave_rsa)]},
        }
    )
    validador = ValidadorOAuth(
        ConfiguracaoOAuth(emissor=EMISSOR, recurso=RECURSO), buscador=buscador
    )
    with pytest.raises(ErroOAuth):
        validador.validar(_token(chave_rsa))


# ------------------------------------------------------------ configuração


def _ambiente_limpo(monkeypatch):
    for nome in (
        oauth.ENV_EMISSOR,
        oauth.ENV_RECURSO,
        oauth.ENV_JWKS,
        oauth.ENV_ESCOPOS,
        oauth.ENV_ALGORITMOS,
        servidor_http.ENV_TOKEN,
        servidor_http.ENV_TOKENS_POR_USUARIO,
        servidor_http.ENV_SEGREDO,
    ):
        monkeypatch.delenv(nome, raising=False)


def test_configuracao_do_ambiente(monkeypatch):
    _ambiente_limpo(monkeypatch)
    assert oauth.configuracao_do_ambiente() is None
    monkeypatch.setenv(oauth.ENV_EMISSOR, EMISSOR)
    monkeypatch.setenv(oauth.ENV_RECURSO, RECURSO)
    monkeypatch.setenv(oauth.ENV_ESCOPOS, "escolas:ler, extra")
    config = oauth.configuracao_do_ambiente()
    assert config.escopos_exigidos == ("escolas:ler", "extra")
    assert config.algoritmos == ("RS256", "ES256")
    protecao = Protecao.do_ambiente()
    assert protecao.oauth is not None and protecao.exige_token and protecao.ativa


@pytest.mark.parametrize(
    "variaveis",
    [
        {oauth.ENV_EMISSOR: EMISSOR},  # sem recurso
        {oauth.ENV_RECURSO: RECURSO},  # sem emissor
        {oauth.ENV_ESCOPOS: "escolas:ler"},  # auxiliar sozinha
        {oauth.ENV_EMISSOR: "http://login.exemplo.com.br", oauth.ENV_RECURSO: RECURSO},
        {oauth.ENV_EMISSOR: EMISSOR, oauth.ENV_RECURSO: "http://mcp.exemplo.com.br/mcp"},
        {oauth.ENV_EMISSOR: EMISSOR, oauth.ENV_RECURSO: RECURSO,
         oauth.ENV_ALGORITMOS: "HS256"},
        {oauth.ENV_EMISSOR: EMISSOR, oauth.ENV_RECURSO: RECURSO,
         oauth.ENV_ESCOPOS: 'escopo"invalido'},
        {oauth.ENV_EMISSOR: EMISSOR, oauth.ENV_RECURSO: RECURSO,
         oauth.ENV_JWKS: "http://login.exemplo.com.br/jwks.json"},
    ],
)
def test_configuracao_invalida_recusada(monkeypatch, variaveis):
    _ambiente_limpo(monkeypatch)
    for nome, valor in variaveis.items():
        monkeypatch.setenv(nome, valor)
    with pytest.raises(servidor_http.ConfiguracaoInvalida):
        Protecao.do_ambiente()


def test_oauth_localhost_http_aceito_para_desenvolvimento():
    config = ConfiguracaoOAuth(
        emissor="http://127.0.0.1:9000", recurso="http://127.0.0.1:8000/mcp"
    )
    assert config.url_metadados == (
        "http://127.0.0.1:8000/.well-known/oauth-protected-resource/mcp"
    )


# ------------------------------------------------------------ HTTP


async def _requisitar(protecao, metodo, caminho, cabecalhos=None):
    app, _ = servidor_http.criar_app(server.mcp, host="127.0.0.1", protecao=protecao)
    starlette_app = app.app if isinstance(app, servidor_http.ExigirToken) else app
    async with starlette_app.router.lifespan_context(starlette_app):
        transporte = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transporte, base_url="http://127.0.0.1:8000"
        ) as cliente:
            if metodo == "GET":
                return await cliente.get(caminho, headers=cabecalhos or {})
            return await cliente.post(
                caminho, json=INIT, headers={**CAB, **(cabecalhos or {})}
            )


def _post(protecao, cabecalhos=None, caminho="/mcp"):
    return asyncio.run(_requisitar(protecao, "POST", caminho, cabecalhos))


def test_http_oauth_aceita_token_e_recusa_sem_ele(chave_rsa):
    validador, _ = _validador(chave_rsa, escopos_exigidos=("escolas:ler",))
    protecao = Protecao(oauth=validador)
    sem = _post(protecao)
    assert sem.status_code == 401
    desafio = sem.headers["www-authenticate"]
    assert 'resource_metadata="https://mcp.exemplo.com.br' in desafio
    assert "/.well-known/oauth-protected-resource/mcp" in desafio
    assert 'scope="escolas:ler"' in desafio
    invalido = _post(protecao, {"authorization": "Bearer nao-e-token"})
    assert invalido.status_code == 401
    assert 'error="invalid_token"' in invalido.headers["www-authenticate"]
    valido = _post(protecao, {"authorization": f"Bearer {_token(chave_rsa)}"})
    assert valido.status_code == 200


def test_http_escopo_insuficiente_e_403(chave_rsa):
    validador, _ = _validador(chave_rsa, escopos_exigidos=("escolas:ler",))
    resposta = _post(
        protecao=Protecao(oauth=validador),
        cabecalhos={
            "authorization": f"Bearer {_token(chave_rsa, scope='outro')}"
        },
    )
    assert resposta.status_code == 403
    assert 'error="insufficient_scope"' in resposta.headers["www-authenticate"]


def test_http_metadados_do_recurso_protegido_abertos(chave_rsa):
    validador, _ = _validador(chave_rsa, escopos_exigidos=("escolas:ler",))
    protecao = Protecao(oauth=validador)
    for caminho in (
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/mcp",
    ):
        resposta = asyncio.run(_requisitar(protecao, "GET", caminho))
        assert resposta.status_code == 200
        dados = resposta.json()
        assert dados["resource"] == RECURSO
        assert dados["authorization_servers"] == [EMISSOR]
        assert dados["scopes_supported"] == ["escolas:ler"]
        assert dados["bearer_methods_supported"] == ["header"]
    # Sem OAuth configurado, o caminho bem conhecido não existe.
    sem_oauth = asyncio.run(
        _requisitar(
            Protecao(token=TOKEN_ESTATICO),
            "GET",
            "/.well-known/oauth-protected-resource",
        )
    )
    assert sem_oauth.status_code == 404


def test_http_token_estatico_e_oauth_convivem(chave_rsa):
    validador, _ = _validador(chave_rsa)
    protecao = Protecao(token=TOKEN_ESTATICO, oauth=validador)
    assert (
        _post(protecao, {"authorization": f"Bearer {TOKEN_ESTATICO}"}).status_code
        == 200
    )
    assert (
        _post(protecao, {"authorization": f"Bearer {_token(chave_rsa)}"}).status_code
        == 200
    )
    assert _post(protecao, {"authorization": "Bearer errado"}).status_code == 401


def test_oauth_sozinho_conta_como_protecao(chave_rsa, monkeypatch):
    monkeypatch.delenv(servidor_http.ENV_SEM_AUTENTICACAO, raising=False)
    validador, _ = _validador(chave_rsa)
    servidor_http.verificar_exposicao("0.0.0.0", Protecao(oauth=validador))
    # E o health continua aberto sem mostrar emissor nem recurso.
    resposta = asyncio.run(
        _requisitar(Protecao(oauth=validador), "GET", "/health")
    )
    assert resposta.status_code == 200
    assert EMISSOR not in resposta.text and RECURSO not in resposta.text
    assert json.loads(resposta.text)["status"] == "ok"
