---
name: numera-testing
description: Comment lancer, écrire et déboguer les tests de Numera (pytest backend, Vitest frontend) et ce qu'il faut vérifier avant de considérer une tâche terminée. À charger avant toute validation ou pour corriger un test en échec.
---

# Numera — tests et validation

## Lancer les tests backend

Depuis `backend/` (le `PYTHONPATH` est obligatoire, sinon `ModuleNotFoundError: app`) :

```bash
PYTHONPATH=. python3.11 -m pytest tests -q                       # tout : ~1950 tests ; ajouter -n auto (pytest-xdist) : ~2 min 45 en CI
PYTHONPATH=. python3.11 -m pytest tests/budget/test_merchants.py -v     # un fichier
PYTHONPATH=. python3.11 -m pytest tests/budget/test_tags.py::test_x -v  # un test
```

- `make test` / `make validate` choisissent l'interpréteur automatiquement : `backend/.venv/bin/python` (créé par `make backend-install`, i.e. `uv sync`), puis l'ancien `backend/venv`, sinon `python3.12`, sinon `python3.11` (surchargeable : `make test PYTHON=...`). `backend/venv_new` est en Python 3.14 sans pytest, et pydantic-core ne supporte pas 3.14.
- Dépendances : `backend/pyproject.toml` + `backend/uv.lock` (groupe `dev` pour pytest/ruff/mypy). Ajouter une dépendance : `cd backend && uv add <pkg>` (ou `uv add --dev`), commiter `uv.lock`.

## Rangement (`backend/tests/`)

Un dossier par domaine, comme `app/services/` : `budget/`, `comptes/`, `investissement/`, `analytics/`, `audit/`, `systeme/`, plus `garde_fous/` (architecture, tailles, migrations, routes, épinglage, réseau) et `non_regression/` (instantanés, lots d'audit transverses). `conftest.py` et `snapshots/` à la racine. Lancer un domaine : `PYTHONPATH=. python3.11 -m pytest tests/budget -q`. Noms de fichiers uniques (pas de `__init__.py`).

## Infrastructure de test (`tests/conftest.py`)

- `APP_ENV=test` : pas de migrations ni de seed au démarrage ; tables créées par `Base.metadata.create_all` sur une SQLite temporaire (`tmp_path`) propre à chaque test.
- `ADMIN_PASSWORD_HASH` fixé sur le mot de passe `admin`.
- Fixtures : `db_session` (Session) et `client` (TestClient avec `get_db` — deux chemins d'import — et `get_current_user` surchargés ; le rate limiter de login est réinitialisé).
- Un `401` en test signifie presque toujours que `client` n'est pas utilisé ou que l'override n'est pas actif.
- `database is locked` : un autre process garde la base ouverte.

## Écrire un test

Le test s'écrit **avant** le code et doit être vu rouge (skill `numera-tdd`, qui dit aussi quel niveau choisir : `domain`, service, route). Fichier `tests/<domaine>/test_<sujet>.py`. Créer les données via `db_session` ou l'API (`client.post`), appeler l'endpoint, vérifier le code HTTP **et** l'état en base (soldes, flags, liens). Un test par bug corrigé.

## Points de vérification selon le changement

- Transactions : `running_balance` cohérent après create/update/delete/bulk/import (`test_import_and_analytics.py`, `test_transfers.py`).
- Devises : `original_amount` + `currency` conservés, `amount` converti dans la devise du compte.
- Marchands / règles / tags : `test_merchants.py`, `test_categorization_rules.py`, `test_tags.py`.
- Salaire : transaction unique « Salaire », `is_generated` posé, pas de doublon (`test_salary_generation.py`, `test_salary_service.py`).
- Centre d'Actions / audit : l'issue résolue disparaît de `/analytics/actions` (`test_data_audit.py`, `test_anomaly_detection.py`).
- Analytics, filet de non-régression : `tests/non_regression/test_analytics_snapshots.py` compare la sortie JSON de toutes les routes analytics (budget, Centre d'Actions, métriques, rapports, insights, abonnements, bilan annuel, investissements, projections, fiscalité, revue de mois) aux instantanés de `tests/snapshots/analytics/`, sur les données de démo à date figée (`freezegun`, 2026-06-15 10:00) complétées pour déclencher chaque règle du Centre d'Actions. Un écart est un bug : **ne jamais régénérer les instantanés pour faire passer le test**. Régénération volontaire seulement pour un changement de chiffre voulu et justifié dans le commit : `UPDATE_SNAPSHOTS=1 PYTHONPATH=. python3.11 -m pytest tests/non_regression/test_analytics_snapshots.py`.
- Portefeuille, même principe : `tests/non_regression/test_portfolio_snapshots.py` (réutilise la fixture ci-dessus et ajoute un compte titres « CTO Instantané » avec Point Zéro, achat, vente en USD, frais, dividende avec retenue et relevés du courtier) fige `/analytics/portfolio[/{id}]`, `/analytics/dividends`, `/holdings`, `/holdings/estimate-costs`, `/investment-transactions`, `/analytics/diversity-scanner`, `/etf-profiles` et le rapprochement courtier (`/analytics/actions`) dans `tests/snapshots/portfolio/`. Les appels Yahoo sont neutralisés par patch de `integrations/yahoo_finance.py` (`fetch_chart`, `fetch_composition`), jamais en désactivant `block_network`.
- Analytics : `test_money_flow.py`, `test_sankey.py`, `test_cashflow_projection.py`, `test_asset_allocation.py`, `test_diversity_scanner.py`, `test_simulation.py`, `test_subscriptions.py`, `test_savings_goals.py`, `test_calendar.py`, `test_excluded_months.py`, `test_filtering.py`.
- Auth / config : `test_auth.py`, `test_config.py`.

## Frontend

```bash
cd frontend && npm test                                   # tout (vitest run, ~1500 tests) ; make test-front depuis la racine
cd frontend && npx vitest run src/test/lib/utils.test.ts       # un fichier
cd frontend && npx vitest run -t "formatCurrency"         # par nom de test
cd frontend && npm run test:watch                         # en continu
cd frontend && npm run build                              # tsc app + tests (0 erreur), puis vite build
```

Les deux sont obligatoires : `npm test` ne vérifie pas les types, le build ne lance pas les tests. Conventions (emplacement `src/test/<chemin miroir de src/>/X.test.tsx`, `renderWithProviders`, handlers MSW par domaine, fabriques, horloge figée) : `frontend/src/CLAUDE.md` § Vérification.

Débogage : « Requête(s) sans handler MSW : GET … » = ajouter un handler (`server.use(...)` dans le test, ou `src/test/support/handlers/<domaine>.ts`) ; `localStorage` indéfini sous Node ≥ 25 = lancer via `npm test` / `vitest.config.ts` (option `--no-experimental-webstorage`) ; un élément introuvable : `screen.debug()`, et `findBy…` pour ce qui s'affiche après une requête. E2E (Playwright, `make test-e2e`, ~5 min) : parcours utilisateur sur base de démo jetable, plus le projet `security` (`e2e/security/`, backend NON démo sur `e2e-security.db`, identifiants `e2e` / `e2e-security-pass`, faux ntfy et proxy HTTPS refusant tout sortant sur le port 8103) pour ce que la démo bloque : 2FA (TOTP calculé par `totpCode` de `security/support.ts`, pas +1 pour éviter le rejeu), passkeys (authentificateur virtuel CDP), jetons MCP (un POST doit rendre 403), sauvegarde, notifications ; voir `frontend/e2e/README.md`. Règles : importer `test`/`expect` depuis `e2e/fixtures.ts` (garde automatique : exception JS, erreur console, HTTP 5xx font échouer le scénario), sélecteurs par rôle/libellé, aucune attente par `sleep`, données créées via `unique()`, jamais d'assertion sur un montant de la démo (datée du jour). Un E2E rouge révèle souvent un vrai bug (HTML invalide, `NaN` d'un graphique) : le corriger, ne pas l'accepter. Route ou parcours ajouté = scénario E2E ajouté (et la route dans `ROUTES` de `navigation.spec.ts`).md`. Contrôles manuels en plus : mode confidentialité, toasts, thème sombre, mobile.

## Définition de « terminé »

Checklist complète (validation selon le changement, docs, commit) : skill `numera-finishing`.
