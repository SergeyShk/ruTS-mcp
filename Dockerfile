FROM python:3.13-slim AS build

RUN pip install --no-cache-dir uv==0.13.9

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    RUTS_DATA_DIR=/opt/ruts-mcp/data

WORKDIR /app
COPY pyproject.toml uv.lock README.md README.en.md LICENSE.txt ./
COPY ruts_mcp ./ruts_mcp
RUN uv sync --locked --no-default-groups --no-editable \
    && /app/.venv/bin/ruts-mcp download \
    && rm -f "$RUTS_DATA_DIR"/dicts/*.zip

# В образ попадают только окружение и словари: uv, исходники и архивы остаются в ступени build
FROM python:3.13-slim

COPY --from=build /app/.venv /app/.venv
COPY --from=build /opt/ruts-mcp/data /opt/ruts-mcp/data

# Лицензии сервера, списка частых лемм ruTS, словаря ruMorph с моделью ruSyntax и словаря ударений
LABEL io.modelcontextprotocol.server.name="io.github.SergeyShk/ruts-mcp" \
      org.opencontainers.image.source="https://github.com/SergeyShk/ruTS-mcp" \
      org.opencontainers.image.description="MCP server for ruTS: statistics of Russian texts as tools for LLM agents" \
      org.opencontainers.image.licenses="MIT AND CC-BY-2.5 AND CC-BY-SA-4.0 AND CC0-1.0"

# На 0.0.0.0 fastmcp проверяет Host, только если список задан: пустой оставляет локальные адреса
ENV PATH="/app/.venv/bin:$PATH" \
    RUTS_DATA_DIR=/opt/ruts-mcp/data \
    FASTMCP_HTTP_ALLOWED_HOSTS=[] \
    MPLCONFIGDIR=/tmp/matplotlib
USER nobody
EXPOSE 8000
CMD ["ruts-mcp", "--transport", "http", "--host", "0.0.0.0", "--port", "8000"]
