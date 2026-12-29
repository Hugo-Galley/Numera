# Déploiement de la landing

Servie par `serveur-2.local` (conteneur nginx `numera-landing`, port local 8096, exposé par le tunnel Cloudflare sur numera.galleyhugo.com).

```bash
./landing/deploy/deploy.sh
```

Le script copie la config et la page (sans les pistes de logo `logos.html`, `logo/[abc]-*.svg`) dans `~/numera-landing` puis reconstruit le conteneur.
La CSP de `nginx.conf` autorise `analytics.galleyhugo.com` (Umami, `umami.js` : visites et events seulement, ni replays, ni heatmaps, ni texte copié).

## La page

`index.html` (textes et mise en page), `landing.js` (animations, sans dépendance ni build) et `etf.js` (composition des ETF de la démo).
Dans `index.html`, les éléments `data-item` sont pré-rendus pour les moteurs de recherche : au chargement, `landing.js` les recrée depuis le `<template>` qui les précède, avec les valeurs de `renderVals()`.

`versions.sh` ajoute `?v=<empreinte>` aux scripts et aux images au moment du déploiement. Cloudflare garde les images 7 jours et les `.js` 4 h : sans ces versions, une page neuve s'affiche avec d'anciens fichiers.
