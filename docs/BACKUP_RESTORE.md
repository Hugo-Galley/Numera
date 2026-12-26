# Procédure de Sauvegarde et Restauration

Ce document décrit comment sauvegarder et restaurer la base de données SQLite de l'application.

## Sauvegarde

Le système utilise un script Python `backend/scripts/backup.py` qui peut être exécuté manuellement ou via Docker.

### Variables d'environnement
- `DB_PATH` : Chemin vers la base de données (défaut: `/app/data/suivi_budget.db`)
- `BACKUP_DIR` : Dossier où stocker les sauvegardes (défaut: `/app/backups`)
- `BACKUP_KEY` : clé Fernet de chiffrement, **obligatoire** : sans elle, `backup.py` refuse de sauvegarder (en clair, une sauvegarde finit souvent hors de la machine) ; seuls les tests (`APP_ENV=test`) écrivent en clair. L'échec s'affiche dans Paramètres → Données et le Centre d'actions.
- `RETENTION_DAYS` : Nombre de jours de rétention des sauvegardes (défaut: 7).
- `BACKUP_INTERVAL_SECONDS` : délai entre deux sauvegardes automatiques du conteneur `backup` (défaut: 86400).
- `GITHUB_BACKUP_KEEP_DAYS` : jours conservés sur GitHub (défaut: 30).

Ces réglages se placent dans `.env` ; les fichiers compose ne les transmettent **qu'au conteneur `backup`**. Le backend n'a ni `BACKUP_KEY` ni `GITHUB_BACKUP_TOKEN` (un backend compromis ne livre ni la clé des sauvegardes ni l'accès au dépôt) : il reçoit seulement `BACKUP_TRIGGER_MODE=signal` (voir « Sauvegarde manuelle »).

### Sauvegarde avant migration

Au démarrage, `run_migrations()` (`backend/app/core/migrations.py`) compare la révision Alembic de la base à la tête des migrations. Si le schéma doit changer (mise à jour de version), la base est copiée sous `pre_migration_<révision>_<date>.db` avant tout `alembic upgrade` : dans `BACKUP_DIR` en `.db.enc` si le backend a `BACKUP_KEY` (lancement hors Docker), sinon (compose : la clé n'est que dans le conteneur `backup`) en clair **à côté de la base**, dans `data/pre_migration/`, jamais dans `BACKUP_DIR`. Les 5 plus récentes sont conservées ; elles ne sont ni envoyées sur GitHub ni touchées par la rotation `RETENTION_DAYS`. Si la copie échoue, l'application refuse de démarrer plutôt que de migrer sans filet. Base vierge ou déjà à jour : aucune copie. Restauration : voir plus bas, comme pour une sauvegarde normale.

### Mise à jour Docker

`install.sh --upgrade` sauvegarde (conteneur `backup`), retélécharge le compose de la release, vérifie `SHA256SUMS`, tire les images et redémarre. Voir le README, section « Mettre à jour ».

### Exécution manuelle
```bash
PYTHONPATH=backend python3 backend/scripts/backup.py
```

## Envoi automatique vers GitHub

### Sauvegarde manuelle

Le bouton « Sauvegarder maintenant » (Paramètres → Données) lance la même chaîne à la demande (`POST /admin/backup/run`, `BACKUP_TRIGGER=manual`) et affiche une popin à la fin. Avec les compose (`BACKUP_TRIGGER_MODE=signal`), le backend ne lance rien lui-même : il dépose `BACKUP_DIR/requests/<id>.request` (volume partagé), le conteneur `backup` (`backend/scripts/backup_scheduler.py`, qui regarde ce dossier toutes les 2 s) lance `backup.py` puis écrit `<id>.done` (`ok`, `error`, `github`), que le backend lit et efface. Sans réponse en 180 s (conteneur `backup` arrêté), l'API répond 424 et retire la demande. Hors Docker (mode `local`, par défaut), le backend lance `backup.py` dans un sous-processus. `backup.py` écrit aussi `github_configured` dans `status.json` : le backend, qui n'a plus `GITHUB_BACKUP_REPO`, sait ainsi si l'envoi GitHub est configuré.

Chaque exécution de `backup.py` met à jour `BACKUP_DIR/status.json` (dernière tentative, dernière réussite, dernière réussite automatique, dernière erreur, dernier envoi GitHub ou son erreur). L'API le lit avec les fichiers `suivi_budget_*` (`GET /admin/backup/status`) : la carte Sauvegarde l'affiche et le Centre d'actions lève « Sauvegarde en retard » (aucune sauvegarde depuis 2 jours) ou « Dernière sauvegarde en échec ». Sans aucune sauvegarde ni `status.json` (dev local), rien n'est signalé.

Après chaque sauvegarde (toutes les 24 h via le conteneur `backup`), `backend/scripts/git_sync.py` (le token passe à `git` par l'environnement `GIT_CONFIG_*`, jamais dans `argv`) pousse les fichiers `.enc` vers un dépôt GitHub **privé et dédié** (jamais le dépôt du code, qui est public). Seules les sauvegardes chiffrées sont envoyées : sans `BACKUP_KEY`, rien ne part.

1. Créer un dépôt privé vide (ex. `numera-backups`).
2. Créer un token fine-grained limité à ce dépôt, permission *Contents : Read and write*.
3. Renseigner dans `.env` : `GITHUB_BACKUP_REPO=Hugo-Galley/numera-backups` et `GITHUB_BACKUP_TOKEN=...`, puis `docker compose up -d --build backup`.

Le dépôt garde **une sauvegarde par jour** (la dernière du jour), rangée par mois (`2026-10/…`), sur `GITHUB_BACKUP_KEEP_DAYS` jours (30 par défaut), indépendamment du dossier local (purgé à `RETENTION_DAYS`) : chaque envoi fusionne les sauvegardes locales avec celles du dépôt, une réinstallation n'efface donc pas les précédentes. L'historique git conserve les anciennes versions. Un échec d'envoi sort en code 2 sans annuler la sauvegarde locale. **Conservez `BACKUP_KEY` ailleurs** (gestionnaire de mots de passe) : sans elle, les sauvegardes GitHub sont illisibles.

## Restauration

Pour restaurer une sauvegarde, utilisez le script `backend/scripts/restore.py`.

### Syntaxe
```bash
PYTHONPATH=backend python3 backend/scripts/restore.py <fichier_sauvegarde> --dest <destination> --key <cle_si_chiffre>
```

### Exemple de restauration (non chiffrée)
```bash
PYTHONPATH=backend python3 backend/scripts/restore.py backups/suivi_budget_20260605_120000.db --dest backend/data/suivi_budget.db
```

### Exemple de restauration (chiffrée)
```bash
export BACKUP_KEY=votre_cle_secrete
PYTHONPATH=backend python3 backend/scripts/restore.py backups/suivi_budget_20260605_120000.db.enc --dest backend/data/suivi_budget.db
```

## Validation de la procédure

La procédure a été validée le 5 juin 2026 :
1. Création d'une base factice.
2. Exécution de `backup.py`.
3. Suppression de la base factice.
4. Exécution de `restore.py`.
5. Vérification de l'intégrité des données restaurées.


## Garanties de `restore.py`

- La sauvegarde est déchiffrée et vérifiée (`PRAGMA integrity_check`) dans un fichier temporaire **avant** toute écriture : une mauvaise clé ou un fichier corrompu laisse la base actuelle intacte.
- La base remplacée est conservée à côté (`<destination>.pre-restore-<horodatage>`), y compris ses écritures encore dans le `-wal` après un arrêt brutal ; illisible, elle est copiée telle quelle avec son `-wal`. Puis le remplacement est atomique.
- Le script sort avec un code non nul en cas d'échec.
- Arrêtez le backend avant de restaurer (`docker compose stop backend`). Les logos (`backend/data/logos`) ne sont pas inclus dans les sauvegardes.

## Vérification automatique

`backend/tests/systeme/test_backup_roundtrip.py` (suite pytest, donc CI) fait un aller-retour réel : base migrée par Alembic en mode WAL avec une écriture encore dans le `-wal`, `backup.py` (en clair et chiffré), `restore.py`, puis comparaison table par table, schéma identique aux modèles et `PRAGMA integrity_check`. Une sauvegarde qui ne se restaure plus fait échouer la CI.
