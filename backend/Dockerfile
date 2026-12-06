# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13.12@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb AS uv

# Étape de build : compilateur et uv n'atteignent jamais l'image finale
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS builder

COPY --from=uv /uv /usr/local/bin/uv
# uv : environnement figé par uv.lock, hors de /app pour ne pas être masqué par les volumes
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends gcc python3-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock /app/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# Image finale : interpréteur, git (sauvegarde vers GitHub), venv et code, rien d'autre
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

LABEL org.opencontainers.image.title="Numera backend" \
      org.opencontainers.image.licenses="MIT"

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/tmp

# Utilisateur non-root (UID 1000 : celui du premier utilisateur Linux, pour les volumes ./data et ./backups)
# zlib1g, libzstd1, krb5, OpenSSL : l'image de base peut retarder sur les correctifs de sécurité Debian (CVE-2026-76844,
# CVE-2026-85091, CVE-2026-124851 ; krb5 : CVE-2026-71199 à CVE-2026-119079 ; OpenSSL : CVE-2026-107494, CVE-2026-124709) ;
# la mise à niveau ciblée est sans effet une fois le digest de base à jour.
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && apt-get install -y --no-install-recommends --only-upgrade zlib1g libzstd1 libkrb5-3 libk5crypto3 libgssapi-krb5-2 libkrb5support0 libssl3t64 openssl openssl-provider-legacy \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 numera \
    && useradd --uid 1000 --gid numera --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin numera \
    && mkdir -p /app/data /app/backups \
    && chown -R numera:numera /app

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app
COPY --chown=numera:numera . /app

USER numera

HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8001/health', timeout=4)"]
