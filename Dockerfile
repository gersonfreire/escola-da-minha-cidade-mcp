FROM python:3.12-slim

LABEL org.opencontainers.image.title="escola-da-minha-cidade-mcp" \
      org.opencontainers.image.description="Servidor MCP para escolas e IDEB por cidade, dos dados abertos do INEP" \
      org.opencontainers.image.source="https://github.com/gersonfreire/escola-da-minha-cidade-mcp" \
      org.opencontainers.image.licenses="MIT"

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . \
 && useradd --create-home --uid 10001 appuser \
 && mkdir /dados \
 && chown appuser:appuser /dados
USER appuser

# Padrão stdio: rode com -i, sem -p. A imagem não embute a base de
# escolas; gere a base num volume com escola-da-minha-cidade-atualizar
# (veja o README) e monte o mesmo volume ao subir o servidor. Os ZIPs
# baixados do INEP ficam em cache no volume (/dados/cache-inep), para a
# próxima atualização não baixar tudo de novo.
ENV ESCOLA_DA_MINHA_CIDADE_BASE=/dados/escolas.db
CMD ["escola-da-minha-cidade-mcp"]
