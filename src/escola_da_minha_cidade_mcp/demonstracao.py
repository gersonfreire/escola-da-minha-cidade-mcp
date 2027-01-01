"""Modo demonstração: endpoint público somente leitura, com tetos.

Decisão registrada em ``docs/demonstracao.md`` (#13): o código fica
pronto, mas nenhum endpoint é hospedado nem custo é contratado sem
decisão nova de quem mantém o projeto. Quando alguém operar a
demonstração, ela é deliberadamente menor que o modo local:

- sem chave, conta ou cadastro para quem experimenta — e, por isso,
  incompatível com token, caminho secreto e OAuth, que são o modo
  HTTP protegido de quem opera para pessoas conhecidas;
- somente leitura de verdade: as dezesseis ferramentas já são de
  leitura e a base é aberta com ``mode=ro``; além disso a
  demonstração exige a base leve pré-provisionada por quem opera
  (nunca a completa, nunca download disparado por quem chama) e
  recusa iniciar sem ela. Ferramenta que exige a base completa
  declara a parcialidade na resposta, como já faz na base leve;
- limite de taxa por origem e teto mensal global de requisições,
  os dois no próprio processo, com ``429`` e ``Retry-After`` ao
  estourar. O teto mensal é o freio de custo operacional: ao
  atingi-lo, a demonstração para de responder até o mês seguinte
  (ou até quem opera desligar/reconfigurar), em vez de gerar conta
  aberta. Ele não é um teto financeiro — custo de hospedagem só
  existe com decisão e contrato de quem mantém, fora deste código;
- sem dado pessoal: a origem entra só como resumo (sha256) em
  memória, para contar a janela de um minuto; nada é gravado em
  disco, nenhum log de acesso é emitido pelo processo neste modo e
  não há dado individual de aluno na base (regra do projeto).
  Logs de proxy/plataforma, se existirem, são de quem opera;
- ``GET /health`` continua aberto e fora dos tetos, para a
  plataforma verificar o processo sem consumir a cota de ninguém.

Os contadores vivem em memória: reiniciar o processo zera a janela
e o mês em curso. Quem opera atrás de proxy só deve ligar
``MCP_DEMONSTRACAO_CONFIAR_PROXY=1`` se o proxy sobrescrever o
``X-Forwarded-For`` (senão quem chama forja a própria origem e
escapa do limite por origem; o teto mensal global continua valendo
de qualquer forma).
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ENV_DEMONSTRACAO = "MCP_DEMONSTRACAO"
ENV_LIMITE_POR_MINUTO = "MCP_DEMONSTRACAO_LIMITE_POR_MINUTO"
ENV_TETO_MENSAL = "MCP_DEMONSTRACAO_TETO_MENSAL"
ENV_CONFIAR_PROXY = "MCP_DEMONSTRACAO_CONFIAR_PROXY"

# Padrões declarados da demonstração: generosos para experimentar
# (uma conversa usa poucas chamadas por minuto) e pequenos o bastante
# para uma instância mínima não virar custo nem alvo de abuso.
LIMITE_POR_MINUTO_PADRAO = 30
TETO_MENSAL_PADRAO = 50_000
MAX_LIMITE_POR_MINUTO = 10_000
MAX_TETO_MENSAL = 10_000_000
# Origens distintas lembradas ao mesmo tempo (só resumos, em memória).
MAX_ORIGENS = 10_000
JANELA_SEGUNDOS = 60.0

URL_INSTALACAO_LOCAL = (
    "https://github.com/gersonfreire/escola-da-minha-cidade-mcp"
    "#instalação-e-clientes"
)


class ConfiguracaoDemonstracaoInvalida(ValueError):
    pass


def _ligado(nome: str) -> bool:
    return (os.environ.get(nome) or "").strip().lower() in (
        "1",
        "true",
        "sim",
        "yes",
    )


def _inteiro(nome: str, padrao: int, maximo: int) -> int:
    bruto = (os.environ.get(nome) or "").strip()
    if not bruto:
        return padrao
    try:
        valor = int(bruto)
    except ValueError:
        raise ConfiguracaoDemonstracaoInvalida(
            f"{nome} precisa ser um número inteiro positivo; "
            f"recebido: {bruto!r}."
        ) from None
    if not 1 <= valor <= maximo:
        raise ConfiguracaoDemonstracaoInvalida(
            f"{nome} precisa ficar entre 1 e {maximo}; recebido: {valor}. "
            "Zero não desliga o teto: demonstração sem teto não é "
            "demonstração, é exposição aberta."
        )
    return valor


@dataclass(frozen=True)
class Demonstracao:
    ativa: bool = False
    limite_por_minuto: int = LIMITE_POR_MINUTO_PADRAO
    teto_mensal: int = TETO_MENSAL_PADRAO
    confiar_proxy: bool = False

    @classmethod
    def do_ambiente(cls) -> "Demonstracao":
        if not _ligado(ENV_DEMONSTRACAO):
            return cls()
        return cls(
            ativa=True,
            limite_por_minuto=_inteiro(
                ENV_LIMITE_POR_MINUTO,
                LIMITE_POR_MINUTO_PADRAO,
                MAX_LIMITE_POR_MINUTO,
            ),
            teto_mensal=_inteiro(
                ENV_TETO_MENSAL, TETO_MENSAL_PADRAO, MAX_TETO_MENSAL
            ),
            confiar_proxy=_ligado(ENV_CONFIAR_PROXY),
        )

    def aviso(self, resposta: dict[str, Any]) -> None:
        """Declara a demonstração e seus limites dentro da resposta."""
        if not self.ativa or "demonstracao" in resposta:
            return
        resposta["demonstracao"] = {
            "modo": "demonstracao_publica_somente_leitura",
            "base": "leve",
            "limite_por_minuto_por_origem": self.limite_por_minuto,
            "teto_mensal_requisicoes": self.teto_mensal,
            "sem_conta_sem_chave_sem_cobranca": True,
            "disponibilidade_garantida": False,
            "limites": (
                "Demonstração sobre a base leve: ferramenta que exige "
                "a base completa declara a parcialidade na resposta. "
                "Sem dado individual de aluno. A instalação local "
                "(stdio) é gratuita, completa e sem estes tetos."
            ),
            "instalacao_local_completa": URL_INSTALACAO_LOCAL,
        }


def validar_base_demonstracao(caminho: Path | None) -> Path:
    """Exige a base leve pré-provisionada; devolve o caminho validado.

    A demonstração nunca baixa base nem serve a completa: quem opera
    provisiona o asset leve antes (montado somente leitura, de
    preferência) e aponta ``ESCOLA_DA_MINHA_CIDADE_BASE`` para ele,
    ou deixa a base leve já em cache. Sem isso, o processo recusa
    iniciar em vez de transformar a primeira chamada de um visitante
    em download e escrita em disco.
    """
    if caminho is None or not Path(caminho).is_file():
        raise ConfiguracaoDemonstracaoInvalida(
            "Modo demonstração exige a base leve pré-provisionada: "
            "baixe o asset da release (escolas-leve.db) antes de subir "
            "e aponte ESCOLA_DA_MINHA_CIDADE_BASE para ele. A "
            "demonstração não baixa base a pedido de quem chama."
        )
    caminho = Path(caminho)
    try:
        conexao = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)
        try:
            tabelas = {
                linha[0]
                for linha in conexao.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        finally:
            conexao.close()
    except sqlite3.Error as erro:
        raise ConfiguracaoDemonstracaoInvalida(
            f"A base da demonstração não pôde ser lida ({erro})."
        ) from erro
    if "escolas" in tabelas or "escolas_municipio" not in tabelas:
        raise ConfiguracaoDemonstracaoInvalida(
            "Modo demonstração roda só sobre a base leve "
            "(agregados por município/rede/etapa com diretório de "
            "busca), não sobre a base completa do pipeline. Aponte "
            "ESCOLA_DA_MINHA_CIDADE_BASE para o asset leve da release."
        )
    return caminho


@dataclass
class _Contadores:
    # Resumo da origem -> instantes (monotônicos) na janela de 1 min.
    por_origem: dict[str, deque[float]] = field(default_factory=dict)
    mes: tuple[int, int] | None = None
    requisicoes_no_mes: int = 0


class LimiteDemonstracao:
    """Middleware ASGI: limite por origem e teto mensal no endpoint MCP.

    Só conta requisições ao caminho do endpoint MCP; ``/health`` e
    qualquer outra rota passam fora dos tetos. A origem é o endereço
    do cliente da conexão — ou o primeiro ``X-Forwarded-For``, só com
    ``confiar_proxy`` ligado por quem opera atrás de proxy que
    sobrescreve o cabeçalho — guardada apenas como sha256 em memória.
    """

    def __init__(
        self,
        app: Any,
        demonstracao: Demonstracao,
        caminho: str,
        *,
        agora: Callable[[], datetime] | None = None,
        monotonico: Callable[[], float] | None = None,
    ):
        self.app = app
        self._demonstracao = demonstracao
        self._caminho = caminho.rstrip("/")
        self._agora = agora or (lambda: datetime.now(timezone.utc))
        self._monotonico = monotonico or time.monotonic
        self._contadores = _Contadores()

    def _origem(self, scope: dict[str, Any]) -> str:
        endereco = ""
        if self._demonstracao.confiar_proxy:
            for nome, valor in scope.get("headers", []):
                if nome.lower() == b"x-forwarded-for":
                    endereco = (
                        valor.decode("latin-1").split(",")[0].strip()
                    )
                    break
        if not endereco:
            cliente = scope.get("client") or ("", 0)
            endereco = str(cliente[0] or "desconhecida")
        return hashlib.sha256(endereco.encode()).hexdigest()

    async def _recusar(self, send, mensagem: str, repetir_em: int) -> None:
        corpo = json.dumps(
            {
                "erro": mensagem,
                "demonstracao": {
                    "limite_por_minuto_por_origem": (
                        self._demonstracao.limite_por_minuto
                    ),
                    "teto_mensal_requisicoes": (
                        self._demonstracao.teto_mensal
                    ),
                    "instalacao_local_completa": URL_INSTALACAO_LOCAL,
                },
            },
            ensure_ascii=False,
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 429,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"content-length", str(len(corpo)).encode()),
                    (b"retry-after", str(max(1, repetir_em)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": corpo})

    async def __call__(self, scope, receive, send):
        caminho = scope.get("path", "").rstrip("/") or "/"
        if scope["type"] != "http" or caminho != self._caminho:
            await self.app(scope, receive, send)
            return
        agora = self._agora()
        contadores = self._contadores
        mes = (agora.year, agora.month)
        if contadores.mes != mes:
            contadores.mes = mes
            contadores.requisicoes_no_mes = 0
        if contadores.requisicoes_no_mes >= self._demonstracao.teto_mensal:
            if agora.month == 12:
                virada = agora.replace(
                    year=agora.year + 1, month=1, day=1,
                    hour=0, minute=0, second=0, microsecond=0,
                )
            else:
                virada = agora.replace(
                    month=agora.month + 1, day=1,
                    hour=0, minute=0, second=0, microsecond=0,
                )
            repetir = int((virada - agora).total_seconds()) + 1
            await self._recusar(
                send,
                "Teto mensal da demonstração atingido: ela volta no "
                "mês seguinte. A instalação local é gratuita, "
                "completa e sem teto.",
                repetir,
            )
            return
        instante = self._monotonico()
        origem = self._origem(scope)
        janela = contadores.por_origem.get(origem)
        if janela is None:
            if len(contadores.por_origem) >= MAX_ORIGENS:
                self._limpar_origens(instante)
            if len(contadores.por_origem) >= MAX_ORIGENS:
                await self._recusar(
                    send,
                    "Demonstração lotada neste minuto; tente de novo "
                    "em instantes ou instale localmente, sem teto.",
                    int(JANELA_SEGUNDOS),
                )
                return
            janela = contadores.por_origem[origem] = deque()
        while janela and instante - janela[0] >= JANELA_SEGUNDOS:
            janela.popleft()
        if len(janela) >= self._demonstracao.limite_por_minuto:
            repetir = int(JANELA_SEGUNDOS - (instante - janela[0])) + 1
            await self._recusar(
                send,
                "Limite de requisições por minuto da demonstração "
                "atingido para esta origem; aguarde um pouco ou "
                "instale localmente, sem limite.",
                repetir,
            )
            return
        janela.append(instante)
        contadores.requisicoes_no_mes += 1
        await self.app(scope, receive, send)

    def _limpar_origens(self, instante: float) -> None:
        vencidas = [
            origem
            for origem, janela in self._contadores.por_origem.items()
            if not janela or instante - janela[-1] >= JANELA_SEGUNDOS
        ]
        for origem in vencidas:
            del self._contadores.por_origem[origem]
