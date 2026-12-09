# Connexion bancaire (Enable Banking)

Numera lit les transactions et le solde des comptes bancaires de l'utilisateur via **Enable Banking**, agrégateur
DSP2 agréé. Le palier gratuit « Restricted Production » suffit pour ses propres comptes. Aucun identifiant bancaire
ne passe par Numera : l'utilisateur donne son consentement sur le site de sa banque, Numera ne reçoit qu'une
session valable jusqu'à 180 jours.

Code : `integrations/enable_banking.py` (client), `services/comptes/banking/` (`config`, `sessions`, `links`, `sync`,
`background`), `domain/banking.py` (calculs purs), `controllers/comptes/banking.py` (routes `/banking`). Routes et
tables : `ARCHITECTURE.md` (§ `/banking`, § `bank_sessions` / `bank_links`).

## Mise en place (vrai compte)

1. Créer une application sur [enablebanking.com](https://enablebanking.com) (environnement *Production*, accès
   restreint à ses propres comptes). Enable Banking fournit un **identifiant d'application** et une **clé privée RSA**
   (fichier `.pem`).
2. Dans l'application Enable Banking, déclarer l'adresse de retour `https://<adresse publique de Numera>/banking/callback`.
   Numera la calcule à partir de l'adresse publique saisie dans Paramètres → Notifications (`notify.public_url`) :
   `GET /banking/settings` la renvoie dans `redirect_url`.
3. Dans Numera (Paramètres → Données → « Connexion bancaire ») : coller l'identifiant et la clé privée (mot de passe demandé). La clé est
   chiffrée au repos (`core/secret_box.py`) et n'est jamais renvoyée par l'API.
4. Choisir la banque, se connecter chez elle, puis relier chaque compte bancaire partagé à un compte Numera
   `courant` ou `epargne`.

## Synchronisation

- Tâche de fond : chaque lien au plus toutes les **8 h** (≤ 3 lectures par jour ; une banque tolère environ 4 lectures
  « en arrière-plan » par jour). Le bouton « Synchroniser » transmet l'adresse IP et le navigateur de l'utilisateur
  (`Psu-Ip-Address`, `Psu-User-Agent`) : la lecture compte alors comme lancée par l'utilisateur, hors quota.
- Premier passage : compte avec historique (import CSV) → seulement ce qui suit sa dernière transaction ; compte vide
  → 90 jours d'historique et un `Solde Initial` calé pour que le solde final égale celui de la banque. Ensuite :
  depuis la dernière synchro réussie − 5 jours.
- Idempotence : `transactions.external_ref` (référence de la banque, unique par compte) et la clé de doublon de
  l'import CSV `(compte, date, montant, marchand, type)`.
- Même pipeline que l'import CSV (règles de catégorisation, marchand canonique), un seul commit après
  `recalculate_running_balances`.
- Après chaque synchro, le solde bancaire est comparé au solde courant Numera : égal à 0,01 près → compte marqué
  vérifié, sinon `balance_gap` (banque − Numera).
- Erreur (session expirée ou révoquée, banque en panne, quota atteint) : rien n'est écrit, `last_error` explique.
- Expiration : une notification (ntfy / Telegram, si activés) quand l'accès expire dans moins de 7 jours, une autre
  quand il a expiré. Renouveler = `POST /banking/authorize` avec `renew_session_id` : les liens passent sur la
  nouvelle session (même compte reconnu par son empreinte, sinon son IBAN).

## Développer sans compte : le faux serveur

`backend/scripts/dev/fake_enable_banking.py` sert la même API avec des données fictives (« Banque Démo »,
« Crédit Fictif », « Néobanque Test » ; deux comptes avec IBAN ; une trentaine de transactions sur 90 jours,
paginées par 10, cohérentes avec le solde). Il vérifie le JWT RS256 de chaque requête.

```bash
make fake-banking
```

Au premier lancement, il crée la paire de clés de développement `backend/scripts/dev/fake_enable_banking_key.pem`
(ignorée par git). Lancer ensuite le backend en visant ce serveur :

```bash
cd backend && ENABLE_BANKING_API_URL=http://localhost:8099 uvicorn app.main:app --reload --port 8001
```

Puis, dans Numera : adresse publique (Paramètres → Notifications) = l'adresse du frontend (ex.
`http://localhost:5173`), identifiant d'application = n'importe quelle valeur, clé privée = contenu du fichier
`fake_enable_banking_key.pem`. Le consentement redirige aussitôt vers `/banking/callback?code=…&state=…`
(`/consent?…&deny=true` simule un refus : `?error=access_denied`).

Simuler une panne des lectures de comptes :

```bash
FAKE_ENABLE_BANKING_ERROR=EXPIRED_SESSION make fake-banking   # ou ASPSP_RATE_LIMIT_EXCEEDED, ASPSP_ERROR, REVOKED_SESSION
```

En test, rien ne sort sur le réseau : `tests/comptes/banking_fakes.py` (faux en mémoire, `httpx.MockTransport`,
fixture `fake_bank`) et `tests/comptes/test_fake_enable_banking.py` (parcours complet contre le faux serveur, par
`httpx.ASGITransport`).
