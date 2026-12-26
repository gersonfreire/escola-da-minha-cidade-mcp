"""Servidor MCP das escolas e do IDEB da cidade (dados abertos do INEP).

Estrutura inicial: expõe `cobertura_e_metodologia`, que declara o estado
do projeto, a fonte e as limitações. As ferramentas de consulta do MVP
entram depois do pipeline de ingestão (ROADMAP, itens 1 e 2). Nada aqui
inventa dado: sem base gerada, a resposta diz isso.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import __version__
from .config import Config
from .fonte import LIMITACOES, montar_fonte

INSTRUCOES = """\
Consulta as escolas e o IDEB da cidade nos dados abertos do INEP (Censo
Escolar e IDEB por escola, rede e município).

Estado atual: em desenvolvimento. O spike de validação da fonte está
concluído e o pipeline de ingestão é o próximo passo; por enquanto a
única ferramenta é cobertura_e_metodologia, que declara fonte, cobertura
medida e limitações. Não invente escola, IDEB nem número nenhum a partir
deste servidor enquanto as ferramentas de consulta não existirem.

Limitações que valem desde já:
- ENEM por escola/cidade não existe como divulgação oficial desde 2015 e
  está fora do MVP; média calculada por terceiros a partir de microdados
  de participante não é divulgação oficial.
- Dado anual (Censo) e bienal (IDEB); toda resposta declara o ano.
- IDEB reflete contexto socioeconômico e participação, não só a escola:
  nunca ordene escolas por "qualidade" nem monte lista de "melhores".
  Escola sem IDEB divulgado é dita assim, nunca como zero.
- Sem endereço, bairro ou CEP na fonte: não prometa proximidade.
- Respostas com município trarão "cruzamento_sugerido" com o código IBGE
  para os projetos irmãos (mcp-portal-transparencia, preco-na-bomba-mcp e
  siconfi-mcp). Nenhum servidor chama o outro.
- Não há chave nem cadastro: a fonte é dado aberto.
"""

LEITURA = ToolAnnotations(
    read_only_hint=True, open_world_hint=False, idempotent_hint=True, destructive_hint=False
)

mcp = MCPServer(
    "escola-da-minha-cidade",
    title="Escola da Minha Cidade",
    instructions=INSTRUCOES,
    version=__version__,
    website_url="https://github.com/gersonfreire/escola-da-minha-cidade-mcp",
)


@mcp.tool(
    title="Cobertura e metodologia",
    description=(
        "Estado do projeto, fonte oficial (Censo Escolar e IDEB do INEP), "
        "cobertura medida no spike de validação, limitações declaradas "
        "(ENEM fora do MVP, sem endereço/bairro, sem ranking de escolas) e "
        "próximos passos do roadmap. Use para saber o que este servidor já "
        "responde e o que ainda não responde."
    ),
    annotations=LEITURA,
)
def cobertura_e_metodologia() -> dict[str, Any]:
    """Cobertura, metodologia e limitações, com bloco `fonte`."""
    return {
        "estado": "em_desenvolvimento",
        "versao": __version__,
        "ferramentas_disponiveis": ["cobertura_e_metodologia"],
        "ferramentas_planejadas_mvp": [
            "escolas_da_cidade",
            "ficha_da_escola",
            "ideb_da_cidade",
            "infraestrutura_escolar",
        ],
        "cobertura_medida_no_spike": {
            "censo_escolar_2025": {
                "escolas": 214192,
                "escolas_em_atividade": 180540,
                "municipios": 5571,
                "matriculas_educacao_basica": 46018380,
            },
            "ideb_2025": {
                "serie_historica": (
                    "anos iniciais e finais desde 2005; ensino médio desde 2017, "
                    "no mesmo arquivo"
                ),
                "ideb_preenchido_escolas": "64% a 79% conforme a etapa",
                "ideb_preenchido_municipios": "82% a 95% conforme a etapa",
            },
        },
        "limitacoes": list(LIMITACOES),
        "proximo_passo": (
            "Pipeline de ingestão com base local (ROADMAP, item 1), depois as "
            "ferramentas do MVP (item 2)."
        ),
        "fonte": montar_fonte(
            ano_censo=2025,
            ano_ideb=2025,
            metodo=(
                "Spike de validação sobre os arquivos oficiais baixados em "
                "25/12/2026; relatório em docs/validacao-fonte-inep.md."
            ),
        ),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="escola-da-minha-cidade-mcp",
        description="Servidor MCP das escolas e do IDEB da cidade (INEP).",
    )
    parser.add_argument(
        "--transporte",
        choices=["stdio", "http"],
        default=None,
        help="stdio (padrão, clientes locais) ou http (streamable-http).",
    )
    args = parser.parse_args(argv)
    config = Config.do_ambiente()
    transporte = args.transporte or config.transporte
    if transporte == "http":
        print(
            "O modo HTTP protegido ainda não entrou (ROADMAP, item 9); "
            "por enquanto use o transporte stdio.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
