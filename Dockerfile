# Imagem do servidor MCP Escola da Minha Cidade (stdio, sem base embutida).
# A base local é gerada/montada em volume:
#   escola-da-minha-cidade-atualizar --destino /dados/escolas.db
#   ESCOLA_DA_MINHA_CIDADE_BASE=/dados/escolas.db
FROM python:3.12-slim

RUN useradd --uid 10001 --create-home app
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . && mkdir -p /dados && chown app /dados

USER app
ENTRYPOINT ["escola-da-minha-cidade-mcp"]
