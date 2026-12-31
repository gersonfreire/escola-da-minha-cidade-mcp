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
# HTTP protegido é opt-in na mesma imagem: -p 8000:8000
# -e MCP_TRANSPORT=http -e MCP_HOST=0.0.0.0 e a proteção
# (MCP_TOKENS_POR_USUARIO, MCP_TOKEN e/ou MCP_SEGREDO_URL); sem proteção
# o servidor se recusa a iniciar fora da máquina local. Veja o README.
# Demonstração pública somente leitura também é opt-in e desligada por
# padrão: -e MCP_DEMONSTRACAO=1 (com MCP_TRANSPORT=http) sobre a base
# leve pré-provisionada em /dados (monte somente leitura), com limite
# de taxa por origem e teto mensal no processo. Nenhum endpoint está
# hospedado por esta imagem; decisão em docs/demonstracao.md.
ENV ESCOLA_DA_MINHA_CIDADE_BASE=/dados/escolas.db
EXPOSE 8000
CMD ["escola-da-minha-cidade-mcp"]
