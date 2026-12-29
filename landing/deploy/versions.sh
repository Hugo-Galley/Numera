#!/usr/bin/env bash
# Ajoute ?v=<empreinte> aux scripts et images appelés par la page (à lancer dans le dossier servi).
# Cloudflare fait garder les .js 4 h et les images 7 jours aux navigateurs : sans ça, une page neuve
# peut tourner avec un vieux script, et plus rien ne s'anime.
set -euo pipefail
cd "$1"
tamponner() {
  local v; v="$(md5sum "$1" | cut -c1-10)"
  sed -i -E "s#([\"'(/])${1//./\\.}(\?v=[0-9a-f]+)?([\"')&])#\1$1?v=$v\3#g" "${@:2}"
}
for f in img/*.webp img/*.png; do tamponner "$f" index.html landing.js; done
for f in etf.js umami.js landing.js; do tamponner "$f" index.html; done
