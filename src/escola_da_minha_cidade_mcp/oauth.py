"""OAuth 2.1 no modo HTTP: este servidor como *resource server*.

Quem opera o HTTP pode delegar a autenticação a um servidor de
autorização externo (o provedor de identidade que já usa): este módulo
valida o access token JWT enviado como ``Authorization: Bearer <token>``
e publica os metadados do recurso protegido (RFC 9728) para o cliente
descobrir onde se autenticar. Não há servidor de autorização, contas,
cadastro nem cobrança aqui: nenhuma ferramenta depende de plano, escopo
pago ou pagamento, e o modo local/stdio continua gratuito e completo,
sem OAuth nenhum.

Configuração (todas opcionais; OAuth só liga com emissor e recurso):

- ``MCP_OAUTH_ISSUER``: emissor (``iss``) do servidor de autorização,
  por exemplo ``https://login.exemplo.com.br``.
- ``MCP_OAUTH_RESOURCE``: URL pública canônica deste endpoint MCP, por
  exemplo ``https://mcp.exemplo.com.br/mcp``. É a audiência (``aud``)
  exigida no token: token emitido para outro recurso é recusado.
- ``MCP_OAUTH_JWKS_URL``: URL do JWKS do emissor. Sem ela, o endereço é
  descoberto nos metadados do emissor
  (``/.well-known/oauth-authorization-server``, RFC 8414, e depois
  ``/.well-known/openid-configuration``).
- ``MCP_OAUTH_SCOPES``: escopos exigidos de todo token, separados por
  espaço ou vírgula (por exemplo ``escolas:ler``). Sem ela, nenhum
  escopo é exigido. Escopo aqui é autorização de acesso ao servidor,
  não plano: quem entra chama as dezesseis ferramentas, todas de leitura.
- ``MCP_OAUTH_ALGORITHMS``: algoritmos de assinatura aceitos, separados
  por vírgula. Padrão ``RS256,ES256``; só algoritmos assimétricos da
  lista permitida (``none`` e HMAC são sempre recusados).

A validação confere assinatura contra o JWKS do emissor (cache de
``CACHE_JWKS_SEGUNDOS`` segundos, com uma nova busca quando aparece um
``kid`` desconhecido, para rotação de chave não exigir reinício),
``iss``, ``aud``, ``exp`` (obrigatório), ``nbf``/``iat`` quando
presentes, ``sub`` obrigatório e os escopos exigidos (claims ``scope``
ou ``scp``). A identidade usada dentro do processo é um resumo
(sha256) de emissor+``sub``: o ``sub`` em si não é guardado nem
mostrado. Tokens opacos (sem assinatura verificável) não são aceitos:
não há introspecção (RFC 7662) nesta versão.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

import jwt

ENV_EMISSOR = "MCP_OAUTH_ISSUER"
ENV_RECURSO = "MCP_OAUTH_RESOURCE"
ENV_JWKS = "MCP_OAUTH_JWKS_URL"
ENV_ESCOPOS = "MCP_OAUTH_SCOPES"
ENV_ALGORITMOS = "MCP_OAUTH_ALGORITHMS"

CACHE_JWKS_SEGUNDOS = 300.0
# Intervalo mínimo entre buscas forçadas por kid desconhecido, para um
# token forjado com kid aleatório não virar amplificação contra o emissor.
INTERVALO_MINIMO_BUSCA_SEGUNDOS = 10.0
TIMEOUT_BUSCA_SEGUNDOS = 5.0
MAX_RESPOSTA_BUSCA = 1024 * 1024
MAX_TOKEN = 16 * 1024
TOLERANCIA_RELOGIO_SEGUNDOS = 60

ALGORITMOS_PERMITIDOS = frozenset(
    {
        "RS256",
        "RS384",
        "RS512",
        "PS256",
        "PS384",
        "PS512",
        "ES256",
        "ES384",
        "ES512",
    }
)
ALGORITMOS_PADRAO = ("RS256", "ES256")
_FAMILIA_CHAVE = {
    **{alg: "RSA" for alg in ALGORITMOS_PERMITIDOS if alg[0] in "RP"},
    **{alg: "EC" for alg in ALGORITMOS_PERMITIDOS if alg.startswith("ES")},
}
# scope-token da RFC 6749: ASCII visível, exceto aspas e barra invertida.
_ESCOPO_VALIDO = re.compile(r"^[\x21\x23-\x5B\x5D-\x7E]+$")

Buscador = Callable[[str], dict[str, Any]]


class ErroOAuth(Exception):
    """Token recusado. A mensagem é interna; a resposta HTTP é genérica."""


class ErroEscopoInsuficiente(ErroOAuth):
    """Token válido, mas sem todos os escopos exigidos (HTTP 403)."""


def _host_local(host: str) -> bool:
    return host in ("localhost", "127.0.0.1", "::1") or host.startswith("127.")


def _validar_url(nome: str, valor: str, *, consulta: bool = False) -> str:
    partes = urllib.parse.urlsplit(valor)
    if partes.scheme not in ("https", "http") or not partes.hostname:
        raise ValueError(f"{nome} precisa ser uma URL https válida: {valor!r}.")
    if partes.scheme == "http" and not _host_local(partes.hostname):
        raise ValueError(
            f"{nome} precisa usar https fora da máquina local: {valor!r}."
        )
    if partes.username or partes.password:
        raise ValueError(f"{nome} não pode trazer usuário nem senha na URL.")
    if partes.fragment or (partes.query and not consulta):
        raise ValueError(f"{nome} não pode trazer fragmento nem consulta.")
    return valor


def _sem_barra_final(url: str) -> str:
    return url.rstrip("/")


@dataclass(frozen=True)
class ConfiguracaoOAuth:
    emissor: str
    recurso: str
    jwks_url: str | None = None
    escopos_exigidos: tuple[str, ...] = ()
    algoritmos: tuple[str, ...] = ALGORITMOS_PADRAO

    def __post_init__(self) -> None:
        _validar_url(ENV_EMISSOR, self.emissor)
        _validar_url(ENV_RECURSO, self.recurso)
        if self.jwks_url is not None:
            _validar_url(ENV_JWKS, self.jwks_url, consulta=True)
        for escopo in self.escopos_exigidos:
            if not _ESCOPO_VALIDO.match(escopo):
                raise ValueError(f"Escopo inválido em {ENV_ESCOPOS}: {escopo!r}.")
        if not self.algoritmos:
            raise ValueError(f"{ENV_ALGORITMOS} não pode ficar vazio.")
        for algoritmo in self.algoritmos:
            if algoritmo not in ALGORITMOS_PERMITIDOS:
                raise ValueError(
                    f"Algoritmo não aceito em {ENV_ALGORITMOS}: "
                    f"{algoritmo!r}. Aceitos (assimétricos): "
                    + ", ".join(sorted(ALGORITMOS_PERMITIDOS))
                    + "."
                )

    @property
    def url_metadados(self) -> str:
        """URL dos metadados do recurso protegido (RFC 9728).

        O caminho bem conhecido entra entre a origem e o caminho do
        recurso: ``https://exemplo.com/mcp`` vira
        ``https://exemplo.com/.well-known/oauth-protected-resource/mcp``.
        """
        partes = urllib.parse.urlsplit(self.recurso)
        caminho = partes.path.rstrip("/")
        return urllib.parse.urlunsplit(
            (
                partes.scheme,
                partes.netloc,
                f"/.well-known/oauth-protected-resource{caminho}",
                "",
                "",
            )
        )

    def documento_metadados(self) -> dict[str, Any]:
        documento: dict[str, Any] = {
            "resource": self.recurso,
            "authorization_servers": [self.emissor],
            "bearer_methods_supported": ["header"],
            "resource_name": "Escola da Minha Cidade",
        }
        if self.escopos_exigidos:
            documento["scopes_supported"] = list(self.escopos_exigidos)
        return documento

    def desafio(self, erro: str | None = None) -> str:
        """Valor do cabeçalho WWW-Authenticate da resposta 401/403."""
        partes = [f'Bearer resource_metadata="{self.url_metadados}"']
        if self.escopos_exigidos:
            partes.append(f'scope="{" ".join(self.escopos_exigidos)}"')
        if erro:
            partes.append(f'error="{erro}"')
        return ", ".join(partes)


@dataclass(frozen=True)
class IdentidadeOAuth:
    # Identidade interna (resumo de emissor+sub), para contagens por
    # pessoa dentro do processo. Nunca é o sub em si.
    usuario: str
    escopos: tuple[str, ...] = ()


class _RedirecionamentoSeguro(urllib.request.HTTPRedirectHandler):
    """Segue redirecionamento só para https (ou http na máquina local)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        partes = urllib.parse.urlsplit(newurl)
        if partes.scheme == "http" and not _host_local(partes.hostname or ""):
            raise ErroOAuth("redirecionamento para http recusado")
        if partes.scheme not in ("https", "http"):
            raise ErroOAuth("redirecionamento recusado")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def buscar_json(url: str) -> dict[str, Any]:
    """Busca um documento JSON do emissor (metadados ou JWKS).

    Só endereços que quem opera configurou ou que os metadados desse
    emissor declaram; com timeout, teto de tamanho e sem guardar nada
    além do documento. Qualquer falha vira ErroOAuth genérico.
    """
    pedido = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "escola-da-minha-cidade-mcp (OAuth resource server)",
        },
    )
    abridor = urllib.request.build_opener(_RedirecionamentoSeguro())
    try:
        with abridor.open(pedido, timeout=TIMEOUT_BUSCA_SEGUNDOS) as resposta:
            corpo = resposta.read(MAX_RESPOSTA_BUSCA + 1)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise ErroOAuth(f"busca ao emissor falhou: {exc}") from None
    if len(corpo) > MAX_RESPOSTA_BUSCA:
        raise ErroOAuth("resposta do emissor grande demais")
    try:
        documento = json.loads(corpo.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ErroOAuth("resposta do emissor não é JSON") from None
    if not isinstance(documento, dict):
        raise ErroOAuth("resposta do emissor não é um objeto JSON")
    return documento


@dataclass
class ValidadorOAuth:
    """Valida access tokens JWT contra o JWKS do emissor configurado."""

    config: ConfiguracaoOAuth
    buscador: Buscador = field(default=buscar_json, repr=False)
    relogio: Callable[[], float] = field(default=time.monotonic, repr=False)
    _chaves: list[dict[str, Any]] = field(default_factory=list, repr=False)
    _jwks_url_resolvida: str | None = field(default=None, repr=False)
    _buscado_em: float | None = field(default=None, repr=False)
    _ultima_tentativa: float | None = field(default=None, repr=False)
    _trava: threading.Lock = field(default_factory=threading.Lock, repr=False)

    # ---------------------------------------------------------- descoberta

    def _urls_descoberta(self) -> list[str]:
        partes = urllib.parse.urlsplit(self.config.emissor)
        origem = urllib.parse.urlunsplit((partes.scheme, partes.netloc, "", "", ""))
        caminho = partes.path.rstrip("/")
        # RFC 8414: o trecho bem conhecido entra antes do caminho do
        # emissor. OpenID Connect Discovery: depois do caminho.
        return [
            f"{origem}/.well-known/oauth-authorization-server{caminho}",
            f"{_sem_barra_final(self.config.emissor)}/.well-known/openid-configuration",
        ]

    def _resolver_jwks_url(self) -> str:
        if self.config.jwks_url:
            return self.config.jwks_url
        if self._jwks_url_resolvida:
            return self._jwks_url_resolvida
        ultimo_erro: ErroOAuth | None = None
        for url in self._urls_descoberta():
            try:
                metadados = self.buscador(url)
            except ErroOAuth as exc:
                ultimo_erro = exc
                continue
            emissor_declarado = metadados.get("issuer")
            if not isinstance(emissor_declarado, str) or _sem_barra_final(
                emissor_declarado
            ) != _sem_barra_final(self.config.emissor):
                ultimo_erro = ErroOAuth("metadados de outro emissor")
                continue
            jwks_url = metadados.get("jwks_uri")
            if not isinstance(jwks_url, str) or not jwks_url:
                ultimo_erro = ErroOAuth("metadados sem jwks_uri")
                continue
            try:
                _validar_url("jwks_uri", jwks_url, consulta=True)
            except ValueError as exc:
                ultimo_erro = ErroOAuth(str(exc))
                continue
            self._jwks_url_resolvida = jwks_url
            return jwks_url
        raise ultimo_erro or ErroOAuth("descoberta do emissor falhou")

    # --------------------------------------------------------------- JWKS

    def _buscar_chaves(self) -> None:
        """Atualiza o cache de chaves; falha mantém o cache anterior."""
        agora = self.relogio()
        self._ultima_tentativa = agora
        documento = self.buscador(self._resolver_jwks_url())
        chaves = documento.get("keys")
        if not isinstance(chaves, list) or not all(
            isinstance(chave, dict) for chave in chaves
        ):
            raise ErroOAuth("JWKS sem lista de chaves")
        self._chaves = chaves
        self._buscado_em = agora

    def _chave_para(self, kid: str, algoritmo: str) -> Any:
        with self._trava:
            agora = self.relogio()
            fresco = (
                self._buscado_em is not None
                and agora - self._buscado_em < CACHE_JWKS_SEGUNDOS
            )
            candidata = self._procurar(kid, algoritmo) if self._chaves else None
            if candidata is not None and fresco:
                return candidata
            # Cache velho, vazio ou kid desconhecido (rotação de chave):
            # busca de novo, respeitando o intervalo mínimo entre buscas
            # forçadas. Com cache anterior, uma falha de busca não derruba
            # quem já validava: usa a chave conhecida e tenta depois.
            pode_buscar = (
                self._ultima_tentativa is None
                or agora - self._ultima_tentativa >= INTERVALO_MINIMO_BUSCA_SEGUNDOS
                or not fresco
            )
            if pode_buscar:
                try:
                    self._buscar_chaves()
                except ErroOAuth:
                    if candidata is None:
                        raise
                    return candidata
                candidata = self._procurar(kid, algoritmo)
            if candidata is None:
                raise ErroOAuth("kid desconhecido no JWKS do emissor")
            return candidata

    def _procurar(self, kid: str, algoritmo: str) -> Any | None:
        for jwk in self._chaves:
            if jwk.get("kid") != kid:
                continue
            if jwk.get("kty") != _FAMILIA_CHAVE[algoritmo]:
                continue
            if jwk.get("use") not in (None, "sig"):
                continue
            if jwk.get("alg") not in (None, algoritmo):
                continue
            operacoes = jwk.get("key_ops")
            if operacoes is not None and "verify" not in operacoes:
                continue
            try:
                return jwt.PyJWK(jwk, algorithm=algoritmo).key
            except Exception:
                continue
        return None

    # ------------------------------------------------------------ validação

    def validar(self, token: str) -> IdentidadeOAuth:
        if not token or len(token) > MAX_TOKEN or token.count(".") != 2:
            raise ErroOAuth("token malformado")
        try:
            cabecalho = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError:
            raise ErroOAuth("cabeçalho do token ilegível") from None
        algoritmo = cabecalho.get("alg")
        if algoritmo not in self.config.algoritmos:
            raise ErroOAuth("algoritmo não aceito")
        tipo = cabecalho.get("typ")
        if tipo is not None and str(tipo).lower() not in ("jwt", "at+jwt"):
            raise ErroOAuth("tipo de token não aceito")
        kid = cabecalho.get("kid")
        if not isinstance(kid, str) or not kid or len(kid) > 256:
            raise ErroOAuth("token sem kid")
        chave = self._chave_para(kid, algoritmo)
        try:
            # iss/aud são conferidos logo abaixo, aceitando a variante
            # com barra final que alguns emissores declaram; o restante
            # (assinatura, exp, nbf, iat) é do PyJWT, com tolerância de
            # relógio declarada.
            claims = jwt.decode(
                token,
                chave,
                algorithms=[algoritmo],
                leeway=TOLERANCIA_RELOGIO_SEGUNDOS,
                options={
                    "require": ["exp", "iss", "aud", "sub"],
                    "verify_iss": False,
                    "verify_aud": False,
                },
            )
        except jwt.InvalidTokenError:
            raise ErroOAuth("token inválido ou expirado") from None
        emissor = claims.get("iss")
        if not isinstance(emissor, str) or _sem_barra_final(
            emissor
        ) != _sem_barra_final(self.config.emissor):
            raise ErroOAuth("emissor inesperado")
        audiencia = claims.get("aud")
        audiencias = (
            [audiencia]
            if isinstance(audiencia, str)
            else audiencia
            if isinstance(audiencia, list)
            else []
        )
        if _sem_barra_final(self.config.recurso) not in {
            _sem_barra_final(str(item)) for item in audiencias
        }:
            raise ErroOAuth("audiência inesperada")
        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub or len(sub) > 255:
            raise ErroOAuth("token sem sub válido")
        escopos = _escopos_das_claims(claims)
        faltantes = [
            escopo
            for escopo in self.config.escopos_exigidos
            if escopo not in escopos
        ]
        if faltantes:
            raise ErroEscopoInsuficiente(
                "escopos faltantes: " + " ".join(faltantes)
            )
        resumo = hashlib.sha256(
            f"{_sem_barra_final(self.config.emissor)}\0{sub}".encode()
        ).hexdigest()[:24]
        return IdentidadeOAuth(usuario=f"oauth:{resumo}", escopos=escopos)


def _escopos_das_claims(claims: dict[str, Any]) -> tuple[str, ...]:
    escopos: list[str] = []
    for nome in ("scope", "scp"):
        valor = claims.get(nome)
        if isinstance(valor, str):
            escopos += valor.split()
        elif isinstance(valor, list):
            escopos += [str(item) for item in valor]
    return tuple(dict.fromkeys(escopos))


def configuracao_do_ambiente() -> ConfiguracaoOAuth | None:
    """Lê a configuração OAuth do ambiente; None = OAuth desligado.

    Ligar exige emissor e recurso juntos: um sem o outro é erro de
    configuração, não OAuth pela metade. Variáveis auxiliares sozinhas
    também são erro, para ninguém achar que ligou o que não ligou.
    """
    emissor = (os.environ.get(ENV_EMISSOR) or "").strip()
    recurso = (os.environ.get(ENV_RECURSO) or "").strip()
    auxiliares = {
        nome: (os.environ.get(nome) or "").strip()
        for nome in (ENV_JWKS, ENV_ESCOPOS, ENV_ALGORITMOS)
    }
    if not emissor and not recurso:
        presentes = [nome for nome, valor in auxiliares.items() if valor]
        if presentes:
            raise ValueError(
                f"{', '.join(presentes)} definido sem {ENV_EMISSOR} e "
                f"{ENV_RECURSO}: OAuth continua desligado. Defina os dois "
                "ou retire a variável auxiliar."
            )
        return None
    if not emissor or not recurso:
        raise ValueError(
            f"OAuth exige {ENV_EMISSOR} e {ENV_RECURSO} juntos "
            "(emissor do servidor de autorização e URL pública deste "
            "endpoint MCP, a audiência do token)."
        )
    escopos = tuple(
        parte
        for parte in re.split(r"[\s,]+", auxiliares[ENV_ESCOPOS])
        if parte
    )
    algoritmos = (
        tuple(
            parte.strip().upper()
            for parte in auxiliares[ENV_ALGORITMOS].split(",")
            if parte.strip()
        )
        if auxiliares[ENV_ALGORITMOS]
        else ALGORITMOS_PADRAO
    )
    return ConfiguracaoOAuth(
        emissor=emissor,
        recurso=recurso,
        jwks_url=auxiliares[ENV_JWKS] or None,
        escopos_exigidos=escopos,
        algoritmos=algoritmos,
    )


def validador_do_ambiente() -> ValidadorOAuth | None:
    config = configuracao_do_ambiente()
    return ValidadorOAuth(config) if config is not None else None
