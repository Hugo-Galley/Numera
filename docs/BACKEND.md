# Documentation Complète du Backend Numera

Ce document fournit une vue d'ensemble technique, opérationnelle et architecturale du backend de l'application **Numera**. Il est destiné aux développeurs et aux administrateurs système pour comprendre comment le système fonctionne, comment le monitorer et comment le déployer.

---

## 1. Stack Technique & Choix Architecturaux

Le backend de Numera est conçu selon le principe **Local-First & Privacy**. Il s'exécute localement et stocke les données sans faire appel à des services cloud tiers (à l'exception des taux de change Frankfurter, des chiffres fiscaux officiels (Service-Public, OpenFisca), des cotations/profils de titres Yahoo Finance, des logos de titres demandés une fois par titre aux services listés dans `ARCHITECTURE.md` et, seulement si l'utilisateur s'en sert, des notifications ntfy / Telegram, du service favicon de Google pour les logos et de l'envoi des sauvegardes chiffrées vers un dépôt GitHub privé ; liste de référence : `ARCHITECTURE.md`).

### La Stack Technique

| Technologie | Composant / Rôle | Version / Détails |
| :--- | :--- | :--- |
| **Langage** | [Python](https://www.python.org/) | Python 3.12 (image Docker) ; 3.11 fonctionne en local, 3.14 est incompatible avec pydantic-core |
| **Framework Web** | [FastAPI](https://fastapi.tiangolo.com/) | `0.116.1` (ASGI, asynchrone) |
| **Serveur ASGI** | [Uvicorn](https://www.uvicorn.org/) | `0.35.0` (standard) |
| **Base de Données** | [SQLite](https://sqlite.org/) | Fichier local `suivi_budget.db` |
| **ORM** | [SQLAlchemy](https://www.sqlalchemy.org/) | `2.0.43` (syntaxe moderne 2.0 `Mapped`) |
| **Migrations** | [Alembic](https://alembic.sqlalchemy.org/) | `1.16.5` |
| **Validation & Schémas** | [Pydantic](https://docs.pydantic.dev/) | `v2.11.7` & `pydantic-settings` |
| **Sécurité** | [PyJWT](https://pyjwt.readthedocs.io) & [bcrypt](https://github.com/pyca/bcrypt) | JWT token HS256 / Hashage de mot de passe |
| **Tests** | [Pytest](https://docs.pytest.org/) | `8.3.3` — `PYTHONPATH=. python3.11 -m pytest tests` depuis `backend/` (`make test` attend un `backend/venv` absent ici) |

### Pourquoi cette Stack ?

1. **FastAPI & Pydantic v2** : Offrent des performances exceptionnelles (grâce au cœur de validation de Pydantic v2 écrit en Rust) et un typage fort. La génération automatique de la documentation interactive Swagger UI (`/docs`) et ReDoc (`/redoc`) facilite grandement l'intégration avec le frontend.
2. **SQLite** : Parfaitement adapté au modèle **mono-utilisateur** (Single Admin). SQLite élimine le besoin d'installer, configurer et administrer un serveur de base de données complet comme PostgreSQL ou MySQL. Cela garantit une empreinte système minimale et un respect total de la vie privée (les données restent sur la machine de l'utilisateur).
3. **SQLAlchemy 2.0 & Alembic** : Permettent de modéliser proprement les relations complexes (par exemple, le chaînage des virements internes, les liaisons de transactions récurrentes) tout en conservant une flexibilité totale de migration de schéma lors des mises à jour applicatives.
4. **Authentification JWT simple** : Conforme au modèle de déploiement privé, l'application utilise un unique compte d'administration ; le jeton expire après une heure d'inactivité (renouvelé pendant l'utilisation, session bornée à 12 h).

---

## 2. Architecture & Fonctionnement Interne

### Arborescence du Code Backend

```text
backend/
├── alembic/                # Scripts de migrations de schéma de base de données
├── app/                    # Code source principal de l'application
│   ├── controllers/        # Routers FastAPI, par domaine (budget, comptes, investissement, analytics, systeme) + deps.py
│   ├── services/           # Cas d'usage (commit, erreurs métier), même arborescence par domaine (+ audit/)
│   ├── repositories/       # Requêtes SQLAlchemy, même arborescence par domaine, sans commit
│   ├── domain/             # Calculs purs (sans Session)
│   ├── integrations/       # Appels externes (Frankfurter, Yahoo Finance, ntfy/Telegram, logos, backup)
│   ├── core/               # Transverse : configuration, sécurité, erreurs, logs, migrations
│   ├── db/                 # Connexion et session SQLAlchemy
│   ├── models/             # Modèles de l'ORM SQLAlchemy
│   ├── schemas/            # Schémas de validation Pydantic (v2)
│   └── main.py             # Point d'entrée de l'application FastAPI
├── data/                   # Répertoire contenant le fichier SQLite (exclu de Git)
├── scripts/                # Scripts utilitaires (backups, seeds, migrations)
├── tests/                  # Tests unitaires et d'intégration avec Pytest
├── Dockerfile              # Dockerfile pour le conteneur backend
├── pyproject.toml          # Dépendances Python (uv) ; groupe dev : pytest, ruff, mypy
├── uv.lock                 # Versions figées (uv sync --frozen)
└── alembic.ini             # Configuration d'Alembic
```

### Diagramme des Flux Applicatifs

```mermaid
graph TD
    Client[Client Frontend React] -->|HTTPS Requests + JWT| API[FastAPI Gateway app/main.py]
    API -->|Validation & Security Depends| Auth[Security Middleware app/controllers/deps.py]
    API -->|Routing| Controllers[API Routers app/controllers/*]
    Controllers -->|Use cases| Services[Services app/services/*]
    Services -->|Queries| Repositories[Repositories app/repositories/*]
    Services -->|Pure calculations| Domain[Domain app/domain/*]
    Services -->|External calls| Integrations[Integrations app/integrations/*]
    Repositories -->|SessionLocal| DB[(SQLite Database backend/data/suivi_budget.db)]
    Integrations -->|Live Rates Fetch| Frankfurter[Frankfurter API]
    Integrations -->|History Rates cache| DB
    BackupService[Backup Scheduler scripts/backup_scheduler.py] -->|Backup & encrypt| Backups[(Encrypted backups backups/*.enc)]
    DB -->|Source data| BackupService
```

### Cycle de vie & Tâches d'arrière-plan

Au démarrage de l'application (événement `lifespan` configuré dans [backend/app/main.py](file:///Users/hugogalley/DEV/numera/backend/app/main.py)) :
1. **Migrations automatiques** : Si `APP_ENV` n'est pas configuré sur `test`, Alembic est exécuté automatiquement via `run_migrations()` dans [backend/app/core/migrations.py](file:///Users/hugogalley/DEV/numera/backend/app/core/migrations.py) pour mettre à jour la structure de la base de données.
2. **Peuplement par défaut (Seeding)** : Les catégories fondamentales et les profils ETF système sont insérés s'ils sont absents via `seed_all()` dans `backend/app/services/systeme/seeds.py`.
3. **Tâche récurrente asynchrone** : Une boucle asynchrone permanente (`recurring_transactions_task`) est lancée en tâche de fond ; chaque passage s'exécute dans un thread (`asyncio.to_thread(run_background_cycle)`) avec sa propre boucle, pour que le SQL synchrone ne fige pas l'API. Elle s'exécute toutes les heures pour :
   - Générer automatiquement les instances de transactions récurrentes (abonnements, charges fixes) définies par l'utilisateur (`backend/app/services/budget/recurring.py`).
   - Vérifier et générer les transactions liées aux salaires configurés et jours de télétravail déclarés (`backend/app/services/budget/salary_generation.py`).

### Worker unique et état en mémoire

Le backend doit tourner avec **un seul worker uvicorn** (`docker-compose.prod.yml`). Plusieurs états vivent dans la mémoire du processus et ne sont pas partagés entre workers : cache des taux (`integrations/currency.py`), cache des cotations et cache négatif (`services/investissement/market/quotes.py`), cache de valorisation (`services/investissement/portfolio/cache.py`), disjoncteurs (`core/circuit_breaker.py`) et limiteurs de connexion (`core/login_rate_limit.py`). Avec `--workers N`, chaque worker aurait ses propres copies : valorisation périmée après une écriture traitée par un autre worker, limite de tentatives de connexion multipliée par N. Passer à plusieurs workers suppose d'abord de déplacer ces états en base ou dans un cache partagé.

Les routes sont des `def` (threadpool) : le calcul et SQLAlchemy ne bloquent pas la boucle d'événements. Les services qui attendent du réseau restent `async` et sont appelés par `run_async` (`core/sync_bridge.py`).

### Règles Métier Majeures

- **Calcul du Solde Cumulé (Running Balance)** : Contrairement à d'autres architectures, le solde cumulé à un instant T (`running_balance`) est stocké directement sur chaque transaction financière. Lors de l'ajout, modification ou suppression d'une transaction, le backend recalcule récursivement et chronologiquement les soldes cumulés du compte concerné via `recalculate_running_balances` (`backend/app/services/budget/balances.py`, appelée aussi par l'import CSV et la génération de salaire) afin de garantir l'intégrité absolue des graphiques temporels.
- **Gestion Multidevises** :
  - L'application supporte nativement les transactions en devises étrangères (USD, GBP, CHF, etc.).
  - Le taux de change de référence est l'**EUR**. Les conversions s'effectuent via l'API publique Frankfurter.
  - Les taux courants sont mis en cache mémoire pendant 6 heures. Les taux historiques sont mis en cache de manière prévisible dans la table SQL `historical_exchange_rates`.
  - En cas d'indisponibilité réseau, le système bascule sur des taux de secours (fallback offline) codés en dur dans [backend/app/integrations/currency.py](file:///Users/hugogalley/DEV/numera/backend/app/integrations/currency.py).
- **Auto-catégorisation & Normalisation** :
  - Le moteur de catégorisation automatique applique des motifs textuels basés sur les marchands via la table `categorization_rules`.
  - Les alias de commerçants sont normalisés à l'aide des tables `merchants` et `merchant_aliases` afin de nettoyer les libellés bancaires bruts (par exemple, mapper `INTERMARCHE PARIS 15` et `INTERMARCHE LYON` vers le marchand canonique `Intermarché`).

---

## 3. Sécurité & Authentification

L'application implémente un système d'authentification simple mais robuste :
- **Authentification Unique** : Un compte administrateur unique est géré par les variables d'environnement `ADMIN_USERNAME` (par défaut `admin`) et `ADMIN_PASSWORD_HASH`.
- **Génération de mot de passe** : Pour générer ou modifier le mot de passe, un script utilitaire est fourni. Vous devez hacher le mot de passe avant de l'ajouter dans votre fichier `.env` :
  ```bash
  python3 scripts/ops/change_password.py "votre_mot_de_passe"   # depuis la racine du dépôt
  ```
- **JWT (JSON Web Tokens)** : Lors de la connexion (`POST /auth/token`), un token JWT signé en `HS256` avec la clé `SECRET_KEY` est généré. Sa validité est fixée à **60 minutes** (configurable via `ACCESS_TOKEN_EXPIRE_MINUTES` dans [backend/app/core/config.py](file:///Users/hugogalley/DEV/numera/backend/app/core/config.py)).
- **Dépendance de Sécurité** : Toutes les routes métier incluent la dépendance `Depends(get_current_user)` (`app/controllers/deps.py`) qui valide le jeton (`401` si invalide/expiré, `403` si le `sub` ne correspond pas à l'admin courant). `POST /auth/token` est limité par `LoginRateLimiter` (5 échecs / 15 min par défaut, configurable via `LOGIN_*`). Le nom et le hash du mot de passe peuvent aussi être modifiés depuis l'UI (`PUT /admin/profile`, stockés dans `system_settings` et prioritaires sur le `.env`).
- **Plafond global des échecs** (`global_failure_limiter`, `services/systeme/login_guard.py`) : en plus des compteurs `IP:identifiant` et `IP:totp`, tous les échecs (mot de passe, code TOTP, passkey) partagent un compteur global, toutes IP confondues : `LOGIN_GLOBAL_MAX_FAILURES` (50) en `LOGIN_GLOBAL_WINDOW_SECONDS` (1 h) bloquent la connexion par mot de passe et l'étape TOTP pendant `LOGIN_LOCKOUT_SECONDS` (15 min), et poussent une alerte sur ntfy / Telegram si un canal est activé (`services/systeme/security_alerts.py`, envoi dans un thread). Une réussite ne remet pas ce compteur à zéro. Pendant le blocage, la passkey reste ouverte (impossible à deviner) : l'utilisateur garde un accès. L'étape TOTP compte aussi ses échecs par `mfa_token`, quelle que soit l'IP.
- **Jetons MCP** : 90 jours de validité par défaut (`mcp_tokens.expires_at`, réglable à la création dans Paramètres → Sécurité), 401 une fois expirés ; lecture seule par défaut, ni `/admin` ni `/export/…`. Un jeton créé avec « Autoriser Claude à modifier mes données » (`can_write`, 90 jours au plus) écrit sous `/agent-edits/` seulement ; tout est journalisé et annulable dans Paramètres → Sécurité.
- **Passkey** : le défi signé est à usage unique (`core/used_once.py`), refusé s'il revient avant ses 300 s d'expiration.
- **Secrets au repos** : secret TOTP et jetons ntfy / Telegram chiffrés dans `system_settings` (`core/secret_box.py`, Fernet, clé dérivée de `SECRET_KEY` par HKDF-SHA256). **Changer `SECRET_KEY` les rend illisibles** : ils sont alors lus vides ; il faut ressaisir les jetons de notification et reconfigurer le TOTP (connexion avec un code de secours, qui reste valable car stocké en empreinte, ou par passkey).
- **SSRF** : le serveur ntfy est refusé s'il vise le réseau interne (bouclage, privé, link-local, noms de service Docker, noms sans point, `.local`…), à l'enregistrement puis à l'envoi sur chaque adresse résolue (`core/url_safety.py`). Un serveur ntfy auto-hébergé sur le réseau local s'autorise par `NTFY_ALLOWED_HOSTS=ntfy.lan,192.168.1.20`.
- **JWT dans `localStorage`, pas en cookie httpOnly** : choix assumé. Un cookie httpOnly exigerait une protection CSRF sur toutes les routes d'écriture, un second mode d'authentification à côté du jeton bearer (que le serveur MCP et les tokens `nmr_` continuent d'utiliser), et la reprise du renouvellement de session (`/auth/refresh`) et de la déconnexion côté client : un chantier disproportionné pour une instance mono-utilisateur. Le risque (vol du jeton par un script injecté) est borné par la CSP (`frontend/nginx.conf` : `script-src 'self'` sans inline, `img-src` limité au site et aux logos de banques, `connect-src 'self'` + `unpkg.com`), aucune dépendance de script tierce, une session de 60 min renouvelable au plus 12 h (`SESSION_MAX_HOURS`) et « Déconnecter tous les appareils ».

---

## 4. Monitoring & Journalisation

### Journalisation (Logging)

L'application utilise le module de journalisation natif de Python configuré dans [backend/app/core/logging.py](file:///Users/hugogalley/DEV/numera/backend/app/core/logging.py).

> [!NOTE]
> En mode développement (`APP_ENV=dev`), le niveau de log par défaut est `DEBUG`. En production (`APP_ENV=prod`), il est limité à `INFO`.

Les logs sont envoyés sur la sortie standard `sys.stdout`. En environnement conteneurisé, ces logs sont capturés par Docker et peuvent être consultés avec :
```bash
docker logs -f numera-backend-prod
```

#### Middleware de log automatique
Un middleware HTTP personnalisé intercepte toutes les requêtes :
- **Suivi des requêtes** : Chaque requête reçoit une ligne de log récapitulative contenant la méthode HTTP, le chemin de la ressource, le code de statut HTTP et le temps de traitement en millisecondes.
  ```text
  2026-06-24 18:00:00,000 - app.main - INFO - method=GET path=/accounts status=200 duration=12.45ms
  ```
- **Gestion des exceptions** : Toutes les erreurs non gérées au niveau des endpoints sont attrapées par le middleware, journalisées au niveau `ERROR` avec la trace d'exécution complète (traceback) avant d'être renvoyées sous forme d'erreur HTTP 500 pour préserver la stabilité de l'application.
- **Filtrage de bruit** : Les appels de surveillance de santé réussis (`GET /health` retournant un statut `200`) sont exclus des logs pour éviter de polluer les fichiers de journalisation.

### Surveillance de l'état (Healthcheck)

Le conteneur de production intègre une directive de surveillance `healthcheck` :
```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:8001/health"]
  interval: 10s
  timeout: 5s
  retries: 5
  start_period: 20s
```
L'endpoint `/health` vérifie simplement que l'application répond correctement. Si 5 vérifications consécutives échouent, Docker marque le conteneur comme `unhealthy` et le redémarre automatiquement si `restart: always` est configuré.

---

## 5. Procédures de Déploiement

Le déploiement est entièrement orchestré via **Docker** et **Docker Compose** pour une installation et des mises à jour en un clic.

### Configuration Initiale

Avant de lancer le serveur de production, exécutez le script d'initialisation :
```bash
make setup
# ou
./setup.sh
```
Ce script effectue les tâches suivantes :
1. Crée un fichier de configuration `.env` à partir de `.env.example` si celui-ci n'existe pas.
2. Génère de manière sécurisée une clé aléatoire pour `SECRET_KEY`.
3. Génère une clé de chiffrement symétrique Fernet (`BACKUP_KEY`) nécessaire aux sauvegardes de bases de données.
4. Crée les dossiers locaux `backend/data/` (base de données active) et `backups/` (sauvegardes chiffrées).

### Exécution du Serveur

Le projet propose deux configurations d'exécution gérées par le [Makefile](file:///Users/hugogalley/DEV/numera/Makefile) :

#### Mode Développement
Démarre l'application en mode local interactif avec rechargement à chaud (hot reload) lors de modifications du code :
```bash
make dev
```
*Le backend écoute sur le port `8001` et le frontend sur le port `5173`.*

#### Mode Production
Construit et démarre les images Docker optimisées en arrière-plan (mode détaché) avec redémarrage automatique en cas de panne :
```bash
make prod
```
Avec les images publiées (`infra/docker-compose.images.yml`, joint à chaque release), `NUMERA_VERSION` est **obligatoire** (`${NUMERA_VERSION:?required}` : jamais `latest` par défaut ; le compose de la release la fixe déjà). Avant le `pull`, vérifier la signature de chaque image :
```bash
for image in numera-backend numera-mcp numera-frontend; do
  cosign verify "ghcr.io/hugo-galley/$image:$NUMERA_VERSION" \
    --certificate-identity-regexp '^https://github.com/Hugo-Galley/numera/\.github/workflows/release\.yml@' \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com
done
docker compose --env-file .env pull && docker compose --env-file .env up -d
```
*Le frontend de production écoute sur le port `8082` et communique avec le backend sur le port `8001`.*

Pour arrêter la production :
```bash
make prod-down
```

#### Durcissement des images et des conteneurs
- **Non-root** : backend et MCP (UID 1000, surchargeable pour le backend par `NUMERA_UID`/`NUMERA_GID` afin de suivre le propriétaire de `data/` et `backups/`), nginx via `nginx-unprivileged` (port 8080 dans le conteneur, publié sur 8082).
- **Migration depuis une version root** : les fichiers de `data/` et `backups/` créés par les anciens conteneurs appartiennent à root ; une seule fois, `sudo chown -R "$(id -u):$(id -g)" data backups` (ou `backend/data`) puis renseigner `NUMERA_UID`/`NUMERA_GID` dans `.env`. `make dev`, `make prod` (donc `make upgrade`) et `make demo` passent d'abord par `scripts/ops/check_volumes.sh` : il crée les dossiers montés manquants (sinon Docker les crée en root) et refuse de lancer, en donnant la commande `chown`, si un fichier n'appartient pas à `NUMERA_UID` (symptôme sinon : `Backup failed: unable to open database file`).
- **Compose** : `read_only`, `tmpfs: /tmp`, `cap_drop: ALL`, `no-new-privileges`, `pids_limit` sur tous les services ; seuls `data/` et `backups/` sont inscriptibles. Verrouillé par `tests/garde_fous/test_docker_hardening.py`.
- **Fuseau horaire** : `TZ` dans `.env` (nom IANA, `Europe/Paris` par défaut) est transmis au backend, au conteneur `backup` et au serveur MCP ; il décide de la date « d'aujourd'hui », de l'heure du résumé et de l'horodatage des noms de sauvegardes. L'image de base fournit `tzdata` ; un nom inconnu est ignoré sans erreur (UTC). Changement pris en compte après `docker compose --env-file .env up -d`.
- **Images** : multi-stage (ni compilateur ni `uv` ni `curl` à l'exécution), `HEALTHCHECK` intégré, bases épinglées par digest.
- **CI** (`ci.yml`) : hadolint sur les Dockerfile, Trivy sur le dépôt (dépendances, secrets, configuration) et sur chaque image (HIGH/CRITICAL corrigeables bloquent). Exceptions justifiées dans `.trivyignore.yaml`. `security.yml` rescanne chaque semaine le dépôt et les images publiées (résultats dans l'onglet Security).
- **Release** (`release.yml`) : scan Trivy avant publication, SBOM SPDX et provenance SLSA attachés à l'image, signature cosign sans clé. Vérifier une image :
  ```bash
  cosign verify ghcr.io/hugo-galley/numera-backend:<version> \
    --certificate-identity-regexp '^https://github.com/Hugo-Galley/numera/\.github/workflows/release\.yml@' \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com
  ```
- **Dependabot** (`.github/dependabot.yml`) met à jour les digests Docker, SHA d'actions, npm et uv.

#### Instance de démonstration publique
Une seconde instance, totalement séparée de la prod (projet Compose `numera-demo`, base `backend/data-demo/demo.db`), sert une démo avec des données fictives régénérées chaque jour :
```bash
make demo        # démarre sur 127.0.0.1:8090
make demo-down
```
Prérequis dans `.env` : `DEMO_SECRET_KEY` (distincte de `SECRET_KEY`, `openssl rand -hex 32`) et, si le domaine diffère, `DEMO_CORS_ORIGINS`. Publier ensuite le port 8090 sur le domaine voulu (tunnel / reverse proxy, ex. `demo-budget.galleyhugo.com` → `http://localhost:8090`). Identifiants publics : `demo` / `demo`, affichés sur la page de connexion. Changement d'identifiants, 2FA, passkeys, jetons MCP, sauvegardes et notifications y sont désactivés (403). Les IP et navigateurs des visiteurs ne sont pas journalisés ; imports plafonnés à 200 Ko (413), 120 écritures par minute et par IP (429), backend limité à 512 Mo / 1 CPU. Pour régénérer la démo en local : `make backend-seed-demo` (écrit dans `backend/data/demo.db`).

**Mettre la démo à jour**, à chaque release et avant tout déploiement de la landing qui montre un nouvel écran. Sur le serveur, dans le clone qui sert la démo :
```bash
git fetch --tags origin
git switch --detach vX.Y.Z      # la version publiée, ou origin/main
make demo                       # reconstruit les images et redémarre la démo seule
curl -s https://demo-budget.galleyhugo.com/api/health
```
La dernière commande doit renvoyer `"demo": true` et `"version": "vX.Y.Z"` (`git describe` du clone : `v0.9.0-3-gabc1234` = trois commits après `v0.9.0` ; suffixe `-dirty` = fichiers modifiés). Une instance privée renvoie `"version": null`. Si ce clone sert aussi la prod, revenir ensuite à sa version : `make demo` ne touche pas aux conteneurs de prod, mais un `make prod` ultérieur construirait ce qui est extrait.

Le jeu de données n'est régénéré qu'une fois par jour. Pour voir tout de suite une modification du générateur : `docker compose --env-file .env -p numera-demo -f infra/docker-compose.demo.yml exec -e PYTHONPATH=. backend python scripts/seed_demo.py`.

---

## 6. Sauvegardes & Restauration

### Le Service de Sauvegarde (Backup)

Dans la configuration de production ([infra/docker-compose.prod.yml](../infra/docker-compose.prod.yml)), un service nommé `backup` s'exécute de manière isolée. Il lance le planificateur de sauvegarde [backend/scripts/backup_scheduler.py](file:///Users/hugogalley/DEV/numera/backend/scripts/backup_scheduler.py).

- **Intervalle** : Par défaut, le script effectue une sauvegarde toutes les 24 heures (configurable via la variable `BACKUP_INTERVAL_SECONDS`).
- **Chiffrement** : `BACKUP_KEY` est **obligatoire** (sauf `APP_ENV=test`) : le fichier SQLite est chiffré avec Fernet (AES-128 en mode CBC avec signature HMAC) avant d'être écrit sur le disque, extension `.db.enc` ; sans clé, la sauvegarde échoue et l'échec s'affiche dans Paramètres → Données.
- **Secrets** : `BACKUP_KEY` et `GITHUB_BACKUP_TOKEN` ne sont transmis qu'au conteneur `backup`. Le bouton « Sauvegarder maintenant » passe par un fichier de signal (`BACKUP_DIR/requests`, détail dans [BACKUP_RESTORE.md](BACKUP_RESTORE.md)).
- **Rétention** : Le script purge automatiquement les sauvegardes de plus de 7 jours (configurable via `RETENTION_DAYS`, par défaut 7 jours).

### Commandes Utiles de Sauvegarde

#### Déclencher une sauvegarde immédiate
Vous pouvez forcer une sauvegarde à tout moment sans attendre le planificateur via la commande :
```bash
make backup-now
```
Cette commande exécute le script [backend/scripts/backup.py](file:///Users/hugogalley/DEV/numera/backend/scripts/backup.py) au sein du conteneur en cours d'exécution.

#### Restaurer une sauvegarde
Pour restaurer la base de données à partir d'un fichier de sauvegarde chiffré, utilisez la commande suivante :
```bash
make backup-restore FILE=backups/suivi_budget_YYYYMMDD_HHMMSS.db.enc
```
Le script de restauration [backend/scripts/restore.py](file:///Users/hugogalley/DEV/numera/backend/scripts/restore.py) effectue les étapes de sécurité suivantes :
1. Il recherche la clé `BACKUP_KEY` pour déchiffrer le fichier.
2. Il tente d'ouvrir une connexion de test SQLite sur la base déchiffrée pour valider son intégrité.
3. Si la base est valide, il remplace de manière atomique la base de données active `backend/data/suivi_budget.db`.

> [!CAUTION]
> Conservez impérativement la clé `BACKUP_KEY` présente dans votre fichier `.env`. Sans cette clé, les sauvegardes chiffrées existantes ne pourront plus jamais être déchiffrées ou restaurées.

---

## 7. Tests & Validation

La validation de la qualité et de la régularité du code backend s'effectue via des tests automatisés :
- Les tests unitaires et d'intégration sont exécutés en utilisant **Pytest**.
- La configuration de test utilise une base de données SQLite en mémoire ou un fichier de base temporaire jetable (configuré dans les fixtures Pytest).
- Pour exécuter les tests localement :
  ```bash
  make test
  ```
- Pour valider la conformité complète (tests backend et build frontend réussi) avant de pousser sur la production :
  ```bash
  make validate
  ```
