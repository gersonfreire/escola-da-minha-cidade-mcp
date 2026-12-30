"""Configuração lida de variáveis de ambiente.

A fonte (INEP) não pede chave nenhuma. No modo HTTP opcional, quem opera
pode exigir token de quem chama — ver `servidor_http.py`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ENV_BASE = "ESCOLA_DA_MINHA_CIDADE_BASE"
ENV_TRANSPORTE = "MCP_TRANSPORT"
ENV_HOST = "MCP_HOST"
ENV_PORTA = "PORT"
ENV_PORTA_MCP = "MCP_PORT"
ENV_CAMINHO_HTTP = "MCP_HTTP_PATH"

URL_FONTE_OFICIAL = "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos"


def _int(nome: str, padrao: int) -> int:
    try:
        return int(os.environ.get(nome, padrao))
    except ValueError:
        return padrao


def _ligado(nome: str, padrao: bool = True) -> bool:
    bruto = os.environ.get(nome)
    if bruto is None:
        return padrao
    return bruto.strip().lower() not in ("0", "false", "nao", "não", "no", "off")


@dataclass(frozen=True)
class Config:
    # Arquivo SQLite com a base tratada do Censo Escolar e do IDEB.
    # None = base completa no caminho padrão do pipeline
    # (dados/escolas.db), senão cache/download da base leve
    # pré-agregada (base_leve.py); sem nenhuma, as ferramentas explicam
    # como gerar com escola-da-minha-cidade-atualizar.
    caminho_base: Path | None = None
    transporte: str = "stdio"
    # Modo HTTP (só com transporte http): endereço, porta e caminho do
    # endpoint MCP. O padrão escuta só na máquina local.
    host: str = "127.0.0.1"
    porta: int = 8000
    caminho_http: str = "/mcp"
    # Teto de caracteres por resposta, no padrão dos projetos irmãos.
    max_caracteres: int = 60_000
    # Pedido de estrela no GitHub, uma vez por sessão, fora do dado e do
    # bloco fonte. ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA=0 desliga.
    pedido_estrela: bool = True

    @classmethod
    def do_ambiente(cls) -> "Config":
        base = os.environ.get(ENV_BASE, "").strip()
        return cls(
            caminho_base=Path(base) if base else None,
            transporte=os.environ.get(ENV_TRANSPORTE, "stdio").strip().lower() or "stdio",
            host=os.environ.get(ENV_HOST, "127.0.0.1").strip() or "127.0.0.1",
            porta=_int(ENV_PORTA, _int(ENV_PORTA_MCP, 8000)),
            caminho_http=os.environ.get(ENV_CAMINHO_HTTP, "/mcp").strip() or "/mcp",
            pedido_estrela=_ligado("ESCOLA_DA_MINHA_CIDADE_PEDIDO_ESTRELA"),
        )
