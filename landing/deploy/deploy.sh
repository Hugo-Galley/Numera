#!/usr/bin/env bash
# Déploie la landing sur serveur-2.local (voir README.md).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
src="$(dirname "$here")"
host="hugo@serveur-2.local"
rsync -a "$here/nginx.conf" "$here/Dockerfile" "$here/docker-compose.yml" "$here/versions.sh" "$host:numera-landing/"
rsync -a --delete --exclude deploy --exclude logos.html --exclude 'logo/[abc]-*.svg' "$src/" "$host:numera-landing/public/"
ssh "$host" 'cd ~/numera-landing && bash versions.sh public && docker compose up -d --build 2>&1 | tail -3'
