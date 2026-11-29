FROM python:3.13-slim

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
    && rm -rf /root/.cache

LABEL io.modelcontextprotocol.server.name="io.github.SergeyShk/ruts-mcp" \
      org.opencontainers.image.source="https://github.com/SergeyShk/ruTS-mcp" \
      org.opencontainers.image.description="MCP server for ruTS: statistics of Russian texts as tools for LLM agents" \
      org.opencontainers.image.licenses="MIT"

# На 0.0.0.0 fastmcp проверяет Host по списку: пустой пускает только localhost и 127.0.0.1
ENV PATH="/app/.venv/bin:$PATH" \
    FASTMCP_HTTP_ALLOWED_HOSTS=[] \
    MPLCONFIGDIR=/tmp/matplotlib
USER nobody
EXPOSE 8000
CMD ["ruts-mcp", "--transport", "http", "--host", "0.0.0.0", "--port", "8000"]
