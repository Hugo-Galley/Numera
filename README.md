<div align="center">

<img src="frontend/public/logo.svg" alt="" width="88" height="88">

<h1>Numera</h1>

<p><strong>Votre budget, votre épargne et vos investissements, au même endroit. Chez vous.</strong></p>

<p>
  <a href="https://demo-budget.galleyhugo.com"><img alt="Essayer la démo" src="https://img.shields.io/badge/▶_Essayer_la_démo-demo%20%2F%20demo-2563eb?style=for-the-badge"></a>
</p>

<p>
  <img alt="Self-hosted" src="https://img.shields.io/badge/self--hosted-SQLite-0f172a?style=flat-square">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/React_18-20232a?style=flat-square&logo=react&logoColor=61DAFB">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white">
  <a href="LICENSE"><img alt="Licence MIT" src="https://img.shields.io/badge/licence-MIT-22c55e?style=flat-square"></a>
</p>

<p>
  <a href="#-la-démo">Démo</a> ·
  <a href="#-installation">Installation</a> ·
  <a href="#-ce-que-numera-fait-pour-vous">Fonctionnalités</a> ·
  <a href="#-demander-à-claude">Claude</a> ·
  <a href="#-développer">Développer</a>
</p>

<br>

<img src="docs/screenshots/dashboard.png" alt="Tableau de bord de Numera : revenus, dépenses, épargne du mois et flux financiers" width="100%">

</div>

<br>

Pendant longtemps, j'ai suivi mon budget et mes placements dans un tableur. Ça marchait, jusqu'au jour où il y a eu trop d'onglets, trop de formules fragiles et plus aucune envie de l'ouvrir. **Numera** est l'application que j'ai conçue pour le remplacer, et développée avec Claude.

- 🏠 **Vos données restent chez vous** : un simple fichier SQLite sur votre machine, pas de compte à créer, pas de cloud.
- 🔌 **Votre banque, si vous voulez** : import CSV, ou connexion automatique en option (alpha, désactivée par défaut).
- 🌍 **Des appels vers l'extérieur limités** : taux de change, cours de bourse, composition des ETF et logos. Banque, crypto, notifications et sauvegarde GitHub seulement si vous les activez.
- 👤 **Pensé pour une personne** : pas d'usine à gaz multi-utilisateurs.

<br>

## 🎮 La démo

Le plus simple pour se faire une idée, c'est de cliquer partout :

<p align="center">
  <a href="https://demo-budget.galleyhugo.com"><strong>👉 demo-budget.galleyhugo.com</strong></a><br>
  <sub>identifiant <code>demo</code> · mot de passe <code>demo</code> (déjà remplis)</sub>
</p>

Les données sont fictives et remises à zéro chaque jour : modifiez, supprimez, importez, rien ne peut casser.

<br>

## 🚀 Installation

Il vous faut **Docker** (avec Compose), `openssl` et `curl`. Une seule commande :

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/Hugo-Galley/numera/main/install.sh)"
```

Le script propose deux modes. Choisissez **1) Docker** :

| Mode | Pour qui | Ce qui se passe |
|---|---|---|
| **1) Docker** (recommandé) | tout le monde | télécharge les **images prêtes à l'emploi** de la dernière [release](https://github.com/Hugo-Galley/numera/releases) (`amd64` et `arm64`, donc aussi Raspberry Pi et NAS ARM) : **rien à cloner, rien à construire**, installé en une minute ; tout vit dans `./numera` |
| 2) Depuis les sources | pour modifier le code | clone le dépôt et construit les conteneurs sur votre machine (quelques minutes) |

Le script vous demande un identifiant et un mot de passe, s'occupe de tout le reste, et Numera tourne sur **http://localhost:8082**. Vous pouvez le relancer sans crainte : il garde votre configuration. Pour ne pas être interrogé : `NUMERA_MODE=docker` (ou `source`), et `NUMERA_VERSION=0.1.0` pour une version précise.

> [!IMPORTANT]
> Vos sauvegardes sont chiffrées avec la `BACKUP_KEY` du fichier `.env`. **Gardez-la précieusement** (dans un gestionnaire de mots de passe, par exemple) : sans elle, une sauvegarde est illisible.

> [!TIP]
> Envie d'essayer en local avec des données fictives ? Depuis un clone, `make backend-seed-demo`.

### Installer à la main avec Docker

Rien n'oblige à lancer un script téléchargé : [install.sh](install.sh) se lit avant, et ces étapes le remplacent. Dans un dossier vide :

1. Récupérez le compose de la dernière release :

   ```bash
   curl -fsSLO https://github.com/Hugo-Galley/numera/releases/latest/download/docker-compose.yml
   ```

2. Calculez le hash de votre mot de passe (8 caractères minimum), avec l'image de Numera :

   ```bash
   docker run --rm -it ghcr.io/hugo-galley/numera-backend:latest python -c "import bcrypt, getpass; print(bcrypt.hashpw(getpass.getpass('Mot de passe : ').encode(), bcrypt.gensalt()).decode())"
   ```

3. Créez les dossiers de données et le fichier `.env`, puis collez-y le hash à la place de `COLLEZ_LE_HASH_ICI`, **entre les guillemets simples** :

   ```bash
   mkdir -p data backups
   cat > .env <<EOF
   ADMIN_USERNAME=admin
   ADMIN_PASSWORD_HASH='COLLEZ_LE_HASH_ICI'
   SECRET_KEY=$(openssl rand -hex 32)
   BACKUP_KEY=$(openssl rand -base64 32 | tr '+/' '-_')
   CORS_ORIGINS=http://localhost:8082
   NUMERA_UID=$(id -u)
   NUMERA_GID=$(id -g)
   EOF
   chmod 600 .env
   ```

4. Démarrez, puis ouvrez **http://localhost:8082** :

   ```bash
   docker compose --env-file .env up -d
   ```

### Autres façons d'installer

<details>
<summary><strong>Installer depuis les sources</strong></summary>

<br>

```bash
git clone https://github.com/Hugo-Galley/numera.git
cd numera
./install.sh        # choisit automatiquement le mode « sources » depuis un clone
```

</details>

<details>
<summary><strong>Tout configurer à la main</strong></summary>

<br>

```bash
make setup                                        # crée .env, génère SECRET_KEY et BACKUP_KEY
python3 scripts/ops/change_password.py 'mot-de-passe' # nécessite bcrypt (pip install bcrypt)
```

Collez le hash obtenu dans `.env` **entre guillemets simples**, sinon Docker Compose prend les `$` pour des variables et la connexion échoue :

```env
ADMIN_PASSWORD_HASH='$2b$12$...'
```

Puis lancez `make prod`.

</details>

<details>
<summary><strong>Y accéder depuis son téléphone</strong></summary>

<br>

Par défaut, l'appli n'écoute que sur `127.0.0.1:8082`. Pour l'ouvrir depuis l'extérieur, mettez un reverse proxy HTTPS devant : Caddy, Traefik, Nginx ou un tunnel Cloudflare. L'API (`/api`) et le serveur MCP (`/mcp`) passent par ce même port, il n'y a rien d'autre à exposer.

</details>

### Mettre à jour

**Mode Docker** : dans `./numera` (ou en relançant le script d'installation, qui garde votre configuration) :

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/Hugo-Galley/numera/main/install.sh)" _ --upgrade
```

(depuis un clone du dépôt : `./install.sh --upgrade`)

Le `docker-compose.yml` publié avec chaque release fixe la version des images : un simple `docker compose pull && up -d` retélécharge la **même** version et ne met donc rien à jour. `--upgrade` retélécharge le compose de la dernière release (somme de contrôle `SHA256SUMS` vérifiée), sauvegarde la base, tire les images puis redémarre. Pour une version précise ou pour revenir en arrière : `NUMERA_VERSION=0.1.0 NUMERA_UPGRADE=1 bash -c "$(curl -fsSL …/install.sh)"`. Les migrations de la base ne se défont pas toutes seules : au retour arrière, restaurez la sauvegarde `pre_migration_*` faite avant la mise à jour.

**Depuis les sources** :

```bash
make upgrade
```

La dernière version est récupérée et les conteneurs reconstruits. Dans les deux cas, la base se met à jour toute seule au démarrage, après une copie de sécurité dans `backups/` (`pre_migration_<révision>_<date>.db[.enc]`, les 5 dernières sont conservées) quand le schéma doit changer.

### Sauvegardes

Toutes les 24 heures, une copie chiffrée de la base est déposée dans `backups/`, et les 7 derniers jours sont conservés (réglables via `BACKUP_INTERVAL_SECONDS`, `RETENTION_DAYS` et, pour GitHub, `GITHUB_BACKUP_KEEP_DAYS` dans `.env` ; relancer `docker compose up -d` après modification). Le fuseau horaire des conteneurs se règle au même endroit avec `TZ` (`Europe/Paris` par défaut).

<details>
<summary><strong>Sauvegarder ou restaurer à la main</strong></summary>

<br>

```bash
# Sauvegarder tout de suite
docker exec numera-backup-prod python scripts/backup.py

# Restaurer, mode sources (après make prod-down)
export BACKUP_KEY=...
PYTHONPATH=backend python3 backend/scripts/restore.py \
  backups/suivi_budget_AAAAMMJJ_HHMMSS.db.enc --dest backend/data/suivi_budget.db

# Restaurer, mode Docker (dans ./numera ; la BACKUP_KEY vient du .env)
docker compose --env-file .env stop backend backup
docker compose --env-file .env run --rm --no-deps backend python scripts/restore.py \
  /app/backups/suivi_budget_AAAAMMJJ_HHMMSS.db.enc --dest /app/data/suivi_budget.db
docker compose --env-file .env up -d
```

Plus de détails dans [docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md).

</details>

<br>

## ✨ Ce que Numera fait pour vous

### Comprendre où part l'argent

Chaque mois, un bilan clair : ce qui est entré, ce qui est sorti, ce qui a été mis de côté, et les catégories qui ont bougé par rapport au mois d'avant. Une revue de fin de mois vous guide pour tout vérifier, et une vue comparaison met deux mois côte à côte.

<p align="center"><img src="docs/screenshots/bilan-mois.png" alt="Bilan du mois : revenus, dépenses, épargne et principales catégories" width="85%"></p>

### Ne plus rien laisser filer

Le **Centre d'actions** fait le ménage à votre place : budgets dépassés, transactions sans catégorie, soldes pas à jour, règles de classement à créer. Vous traitez la liste, c'est tout.

<p align="center"><img src="docs/screenshots/centre-actions.png" alt="Centre d'actions : budgets dépassés et soldes à mettre à jour" width="85%"></p>

### Suivre ses abonnements et ses échéances

Loyer, forfait, streaming, salaire : Numera repère ce qui revient chaque mois, vous dit ce que ça coûte sur l'année et affiche tout dans un calendrier.

<p align="center"><img src="docs/screenshots/echeances.png" alt="Échéances : abonnements confirmés, coût mensuel et annuel" width="85%"></p>

### Faire grossir son épargne

Patrimoine net, épargne disponible, taux d'épargne, nombre de mois que vous tiendriez sans revenus, objectifs d'épargne avec leur avancement.

<p align="center"><img src="docs/screenshots/epargne.png" alt="Suivi de l'épargne : patrimoine net, taux d'épargne, indice de résilience" width="85%"></p>

### Piloter ses investissements

Saisissez vos versements, achats, ventes et dividendes : Numera en déduit vos positions, votre prix de revient et votre performance au cours du jour. Il décortique aussi vos ETF pour montrer votre exposition réelle par pays et par secteur.

<p align="center"><img src="docs/screenshots/investissements.png" alt="Investissements : valeur totale, performance, répartition par enveloppe" width="85%"></p>

### Et aussi

| | |
|---|---|
| 📥 **Import CSV** | depuis n'importe quelle banque, sans doublons même si vous réimportez le même fichier |
| 🏷️ **Classement automatique** | catégories, tags et règles ; « CB CARREFOUR 1234 PARIS » devient simplement « Carrefour » |
| 🔁 **Virements internes** | détectés, ils ne gonflent ni vos revenus ni vos dépenses |
| 🧾 **Fiscalité** | PEA, PER, assurance-vie, livrets : plafonds et avantages de chaque enveloppe |
| 💼 **Salaire** | télétravail et tickets restaurant pris en compte |
| 💸 **Remboursements** | les sommes avancées qu'on doit vous rendre |
| 💱 **Multi-devises** | comptes en dollars, francs suisses ou livres, convertis automatiquement |
| 🎁 **Bilan annuel** | votre année en un coup d'œil, façon *Wrapped* |
| 🙈 **Mode discret** | un bouton masque tous les montants quand quelqu'un regarde l'écran |
| 🌗 **Thème clair ou sombre** | et une interface qui fonctionne aussi sur téléphone |

<br>

## 🤖 Demander à Claude

Numera embarque un serveur [MCP](https://modelcontextprotocol.io) : branchez-le à Claude et posez vos questions en langage naturel.

> *« Combien j'ai dépensé en restaurants ce trimestre ? »*<br>
> *« Fais-moi le bilan de septembre. »*<br>
> *« Mon portefeuille est-il trop concentré sur les États-Unis ? »*

Claude répond avec exactement les mêmes chiffres que l'appli. Pour le connecter, allez dans **Paramètres → Sécurité → Claude (MCP)**, générez un token et lancez la commande affichée :

```bash
claude mcp add --transport http --scope user numera https://votre-domaine/mcp \
  --header "Authorization: Bearer nmr_..."
```

Pour Claude Desktop, la même page fournit le bloc à coller dans `claude_desktop_config.json`.

🔒 L'accès est **en lecture seule par défaut**, et c'est l'API elle-même qui l'impose. En option, un token peut autoriser Claude à **corriger et ranger** (transactions, catégories, tags, marchands, règles), sans jamais créer ni supprimer de transaction : chaque modification est inscrite dans un journal avant/après et s'annule depuis Numera. Les réglages du compte restent toujours hors de portée. Chaque token se révoque depuis l'interface, et un interrupteur coupe tout d'un coup. La liste des outils est dans [mcp-server/README.md](mcp-server/README.md).

<br>

## 🛠️ Développer

```bash
make dev
```

Frontend sur http://localhost:5173, API sur http://localhost:8001, avec rechargement à chaud des deux côtés. Avant de pousser : `make validate` (lint, tests backend et build du frontend).

<details>
<summary><strong>Sans Docker</strong></summary>

<br>

Il faut [uv](https://docs.astral.sh/uv/) (il installe lui-même Python 3.12 si besoin ; `pydantic-core` ne s'installe pas sous 3.14) et Node 20 ou plus.

```bash
cd backend
uv sync                       # crée backend/.venv depuis uv.lock
uv run uvicorn app.main:app --reload --port 8001

# dans un autre terminal
cd frontend && npm install && npm run dev
```

Pour un seul fichier de tests : `cd backend && PYTHONPATH=. uv run pytest tests/budget/test_tags.py -v`.

</details>

### Comment c'est développé

Numera est développé avec Claude, l'IA d'Anthropic : la plupart des commits sont cosignés par lui, et l'historique le montre. Comme l'appli manipule des comptes, rien n'arrive sur `main` sans passer par une pull request et ces contrôles automatiques :

- **tests** du backend et du frontend, avec un seuil de couverture qui ne peut pas baisser, et des parcours complets dans un navigateur ;
- **typage strict** en Python (mypy) et TypeScript, lint et plafonds de taille des fichiers ;
- **sécurité** : dépendances, secrets et images Docker analysés par Trivy, à chaque changement qui les touche et chaque semaine.

Les consignes données à l'IA sont publiques, dans [CLAUDE.md](CLAUDE.md).

### Comment c'est construit

```
 Navigateur ──▶ Nginx ──┬── /       appli React (Vite, Tailwind, shadcn/ui, Recharts)
                        ├── /api ──▶ FastAPI ──▶ SQLite
 Claude ──────▶         └── /mcp ──▶ serveur MCP ──▶ FastAPI (lecture, corrections en option)
```

Le backend utilise FastAPI, SQLAlchemy 2, Alembic et Pydantic v2. Une règle tient l'ensemble : **tous les calculs sont faits par le backend** (`backend/app/services/`, exposés par `backend/app/controllers/`), le frontend se contente d'afficher. C'est ce qui garantit que l'appli et Claude voient les mêmes chiffres.

| Pour aller plus loin | |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | modèle de données, routes de l'API, règles de calcul |
| [docs/BACKEND.md](docs/BACKEND.md) | logs, déploiement, sécurité |
| [docs/ACTION_CENTER.md](docs/ACTION_CENTER.md) | le centre d'actions |
| [CLAUDE.md](CLAUDE.md) | consignes pour les agents IA qui travaillent sur le code |

<br>

## 🤝 Contribuer

C'est d'abord un projet personnel, mais les issues et les pull requests sont les bienvenues. Si vous touchez au schéma, ajoutez une migration Alembic ; si vous changez une route ou un calcul, mettez à jour `ARCHITECTURE.md`. Les commits suivent les [Conventional Commits](https://www.conventionalcommits.org/).

<br>

<div align="center">
<sub>Gratuit et open source, sous licence MIT · fait par <a href="https://github.com/Hugo-Galley">@Hugo-Galley</a></sub>
</div>
