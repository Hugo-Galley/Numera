# Déploiement de la landing

Servie par `serveur-2.local` (conteneur nginx `numera-landing`, port local 8096, exposé par le tunnel Cloudflare sur numera.galleyhugo.com).

```bash
./landing/deploy/deploy.sh
```

Le script copie la config et la page (sans les pistes de logo `logos.html`, `logo/[abc]-*.svg`) dans `~/numera-landing` puis reconstruit le conteneur.
La CSP de `nginx.conf` autorise `analytics.galleyhugo.com` (Umami : tracker et replays, `umami.js`).
