# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv

FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS builder

COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14

LABEL maintainer="Hugo Galley" \
      description="Serveur MCP pour Suivi Budget" \
      org.opencontainers.image.title="Numera MCP" \
      org.opencontainers.image.licenses="MIT"

# Empêcher Python de buffer stdout/stderr
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"

# glibc, zlib1g, libzstd1, krb5, OpenSSL : l'image de base peut retarder sur les correctifs de sécurité Debian (CVE-2026-76844,
# CVE-2026-85091, CVE-2026-124851 ; glibc : CVE-2026-136270 ; krb5 : CVE-2026-71199 à CVE-2026-119079 ; OpenSSL : CVE-2026-107494, CVE-2026-124709) ;
# la mise à niveau ciblée est sans effet une fois le digest de base à jour.
RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade libc6 libc-bin zlib1g libzstd1 libkrb5-3 libk5crypto3 libgssapi-krb5-2 libkrb5support0 libssl3t64 openssl openssl-provider-legacy \
    && rm -rf /var/lib/apt/lists/*

# Utilisateur non-root pour la sécurité
RUN groupadd --gid 1000 mcp && useradd --uid 1000 --gid mcp --no-create-home --shell /usr/sbin/nologin mcp

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app
COPY server.py ./
COPY numera_mcp ./numera_mcp

USER mcp

# Derrière Nginx (/mcp) : aucun secret, les tokens des clients sont validés par l'API
ENV MCP_API_URL=http://backend:8001 \
    MCP_TRANSPORT=streamable-http \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8100 \
    MCP_SERVER_NAME="Numera"

EXPOSE 8100

# Le port répond (le endpoint /mcp exige un token : on teste seulement l'ouverture du socket)
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=5 \
    CMD ["python", "-c", "import socket; socket.create_connection(('127.0.0.1', 8100), 3).close()"]

CMD ["python", "server.py"]
