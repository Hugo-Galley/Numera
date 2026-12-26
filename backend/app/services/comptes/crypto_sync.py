"""Synchronisation automatique des comptes crypto : un relevé de valeur par jour, écrit sans intervention.

Fournisseurs : `bitcoin_xpub` (clé publique étendue, ex. Ledger) et `coinbase` (clé d'API en lecture seule).
Les identifiants sont chiffrés au repos ; ils ne sont jamais renvoyés par l'API.
"""
import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from threading import Lock
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.core.secret_box import decrypt_secret, encrypt_secret
from app.core.time import utcnow_naive
from app.domain.currency import convert
from app.integrations import bitcoin_chain, coinbase
from app.integrations.currency import get_exchange_rates
from app.models.account import Account
from app.models.account_connection import AccountConnection
from app.models.balance_snapshot import BalanceSnapshot
from app.repositories.comptes import balance_snapshots as snapshot_repo
from app.repositories.comptes import connections as repo
from app.services.comptes import alpha_connections
from app.services.comptes.activity import mark_verified
from app.services.comptes.balance_snapshots import VALUED_ACCOUNT_TYPES
from app.services.investissement.market.quotes import get_market_quotes, persist_fetched_prices

logger = get_logger(__name__)

SYNC_NOTE = "Synchro auto"
SYNC_INTERVAL = timedelta(hours=6)
SATOSHIS_PER_BTC = 100_000_000
# Après le premier parcours : adresses déjà utilisées + 5 vides ; parcours complet (20 vides, tous types) chaque semaine
INCREMENTAL_GAP = 5
FULL_SCAN_EVERY = timedelta(days=7)


# Stablecoins : valorisés au pair avec leur monnaie (Yahoo n'a pas de paire EURC-EUR, USDC-EUR…)
STABLECOINS = {"EURC": "EUR", "EUROC": "EUR", "USDC": "USD", "USDT": "USD", "DAI": "USD", "PYUSD": "USD",
               "USDP": "USD", "GUSD": "USD", "FDUSD": "USD", "TUSD": "USD"}


class UnpricedCurrencyError(Exception):
    """Une devise détenue n'a pas de cours : mieux vaut ne rien écrire qu'une valeur sous-estimée."""


class UnreadableCredentialsError(Exception):
    """Identifiants enregistrés indéchiffrables (`SECRET_KEY` changée) : le compte est à reconnecter."""


_running: set[int] = set()
_running_lock = Lock()


@contextmanager
def _exclusive(account_id: int) -> Iterator[None]:
    """Une seule synchro à la fois par compte (tâche de fond et bouton) : deux passages écriraient deux relevés."""
    with _running_lock:
        if account_id in _running:
            raise BusinessRuleError(tr("errors.connection_sync_running"))
        _running.add(account_id)
    try:
        yield
    finally:
        with _running_lock:
            _running.discard(account_id)


def _hint(value: str) -> str:
    value = value.strip()
    return f"{value[:4]}…{value[-4:]}" if len(value) > 12 else "…"


def _validated(provider: str, credentials: dict[str, str]) -> tuple[dict[str, str], str]:
    """Identifiants nettoyés et leur indice d'affichage ; `BusinessRuleError` si inutilisables."""
    if provider == "bitcoin_xpub":
        xpub = str(credentials.get("xpub", "")).strip()
        try:
            bitcoin_chain.validate(xpub)
        except ValueError as exc:
            raise BusinessRuleError(tr("errors.connection_invalid_xpub")) from exc
        return {"xpub": xpub}, _hint(xpub)
    key_name = str(credentials.get("key_name", "")).strip()
    private_key = str(credentials.get("private_key", "")).strip()
    try:
        if not key_name:
            raise ValueError(key_name)
        coinbase.build_jwt(key_name, private_key, "GET", coinbase.ACCOUNTS_PATH)  # format de la clé
    except ValueError as exc:
        raise BusinessRuleError(tr("errors.connection_invalid_coinbase_key")) from exc
    return {"key_name": key_name, "private_key": private_key}, _hint(key_name)


def list_connections(db: Session) -> list[AccountConnection]:
    return repo.list_all(db)


def connect(db: Session, account_id: int, provider: str, credentials: dict[str, str]) -> AccountConnection:
    account = snapshot_repo.get_account(db, account_id)
    if account is None:
        raise NotFoundError(tr("errors.account_not_found"))
    if account.type not in VALUED_ACCOUNT_TYPES:
        raise BusinessRuleError(tr("errors.connection_account_type"))
    clean, hint = _validated(provider, credentials)
    connection = repo.get(db, account_id) or AccountConnection(account_id=account_id)
    connection.provider, connection.secret, connection.hint = provider, encrypt_secret(json.dumps(clean)), hint
    connection.last_sync_at, connection.last_error, connection.scan_state = None, None, None
    db.add(connection)
    db.commit()
    db.refresh(connection)
    return connection


def disconnect(db: Session, account_id: int) -> None:
    connection = repo.get(db, account_id)
    if connection is None:
        raise NotFoundError(tr("errors.connection_not_found"))
    db.delete(connection)
    db.commit()


async def crypto_price(db: Session, symbol: str) -> float | None:
    quote = (await get_market_quotes([symbol], db)).get(symbol) or {}
    persist_fetched_prices(db)  # ne pas garder le verrou d'écriture pendant l'appel réseau suivant
    price = float(quote.get("price") or 0.0)
    return price if price > 0 else None


def _stored_scan(connection: AccountConnection) -> tuple[bitcoin_chain.ScanState | None, str | None]:
    """État du dernier parcours, ou None s'il faut un parcours complet (aucun, illisible, vide ou d'il y a une semaine)."""
    try:
        data = json.loads(connection.scan_state or "")
        full_scan_at = datetime.fromisoformat(data["full_scan_at"])
        state = bitcoin_chain.ScanState(list(data["kinds"]), {k: list(v) for k, v in data["last_used"].items()})
    except (ValueError, KeyError, TypeError, AttributeError):
        return None, None
    if not state.kinds or utcnow_naive() - full_scan_at >= FULL_SCAN_EVERY:  # xpub encore vide : tout revoir
        return None, None
    return state, data["full_scan_at"]


async def _bitcoin_holdings(connection: AccountConnection, xpub: str) -> dict[str, float]:
    state, full_scan_at = _stored_scan(connection)
    gap = bitcoin_chain.DEFAULT_GAP_LIMIT if state is None else INCREMENTAL_GAP
    async with bitcoin_chain.client() as http_client:
        result = await bitcoin_chain.scan_xpub(xpub, bitcoin_chain.explorer_fetcher(http_client), state=state, gap_limit=gap)
    connection.scan_state = json.dumps({"kinds": result.state.kinds, "last_used": result.state.last_used,
                                        "full_scan_at": full_scan_at or utcnow_naive().isoformat()})
    return {"BTC": result.satoshis / SATOSHIS_PER_BTC}


async def _holdings(connection: AccountConnection) -> dict[str, float]:
    secret = decrypt_secret(connection.secret)
    if not secret:
        raise UnreadableCredentialsError
    credentials: dict[str, Any] = json.loads(secret)
    if connection.provider == "bitcoin_xpub":
        return await _bitcoin_holdings(connection, credentials["xpub"])
    return await coinbase.fetch_balances(credentials["key_name"], credentials["private_key"])


def _converted(amount: float, currency: str, target: str, rates: dict[str, float]) -> float:
    """Conversion aux taux courants ; devise du compte sans taux : erreur, jamais 0."""
    if not rates.get(target):
        raise UnpricedCurrencyError(tr("errors.connection_unpriced", currency=target))
    return convert(amount, currency, target, rates)


async def _value(db: Session, holdings: dict[str, float], target: str) -> float:
    rates = await get_exchange_rates("EUR")
    total = 0.0
    for held, amount in holdings.items():
        if amount == 0:
            continue
        currency = STABLECOINS.get(held, held)
        if currency == target:
            total += amount
        elif currency in rates:  # monnaie fiat (ou stablecoin au pair)
            total += _converted(amount, currency, target, rates)
        else:
            total += await _crypto_value(db, currency, amount, target, rates)
    return round(total, 2)


async def _crypto_value(db: Session, currency: str, amount: float, target: str, rates: dict[str, float]) -> float:
    """Cours direct (`SOL-EUR`), sinon cours en dollars (`SOL-USD`) converti : Yahoo n'a pas toutes les paires."""
    price = await crypto_price(db, f"{currency}-{target}")
    if price is not None:
        return amount * price
    if target != "USD" and "USD" in rates:
        usd_price = await crypto_price(db, f"{currency}-USD")
        if usd_price is not None:
            return _converted(amount * usd_price, "USD", target, rates)
    raise UnpricedCurrencyError(tr("errors.connection_unpriced", currency=currency))


def _write_snapshot(db: Session, account: Account, value: float) -> None:
    now = utcnow_naive()
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    snapshot = repo.synced_snapshot_since(db, account.id, start_of_day, SYNC_NOTE)
    if snapshot is None:
        snapshot_repo.add(db, BalanceSnapshot(account_id=account.id, date=now, current_value=value, note=SYNC_NOTE))
    else:
        snapshot.date, snapshot.current_value = now, value
    mark_verified(account, now)


def _failure_message(provider: str, exc: Exception) -> str:
    """Raison lisible d'un échec ; le détail technique (URL, adresse Bitcoin) reste dans les logs du serveur."""
    if isinstance(exc, UnpricedCurrencyError):
        return str(exc)
    if isinstance(exc, UnreadableCredentialsError):
        return tr("errors.connection_credentials_unreadable")
    if isinstance(exc, httpx.HTTPStatusError) and provider == "coinbase" and exc.response.status_code in (401, 403):
        return tr("errors.connection_key_rejected")
    if isinstance(exc, httpx.HTTPError):
        return tr("errors.connection_unreachable")
    return tr("errors.connection_sync_failed")


async def sync_account(db: Session, account_id: int) -> AccountConnection:
    """Lit le solde chez le fournisseur et écrit le relevé du jour. Un échec est enregistré, jamais levé ; un passage
    déjà en cours sur ce compte lève `BusinessRuleError`.

    `last_sync_at` date la dernière synchro réussie : après un échec, le compte reste dû et repart au cycle suivant."""
    with _exclusive(account_id):
        connection = repo.get(db, account_id)
        account = snapshot_repo.get_account(db, account_id)
        if connection is None or account is None:
            raise NotFoundError(tr("errors.connection_not_found"))
        try:
            value = await _value(db, await _holdings(connection), account.currency)
        except Exception as exc:  # réseau, clé révoquée, cours manquant : on garde la dernière valeur connue
            logger.warning("Synchro du compte %s en échec : %s", account_id, exc, exc_info=True)
            db.rollback()
            connection.last_error = _failure_message(connection.provider, exc)
        else:
            _write_snapshot(db, account, value)
            connection.last_sync_at, connection.last_error = utcnow_naive(), None
        db.commit()
        db.refresh(connection)
        return connection


async def sync_due_connections(db: Session) -> None:
    """Étape de la tâche de fond : chaque connexion toutes les 6 h, ou au cycle suivant après un échec ; rien tant que
    l'alpha est désactivée."""
    if not alpha_connections.is_enabled(db):
        return
    for connection in repo.due(db, utcnow_naive() - SYNC_INTERVAL):
        try:
            await sync_account(db, connection.account_id)
        except BusinessRuleError:  # synchro manuelle en cours sur ce compte
            continue


async def ensure_read_only(provider: str, credentials: dict[str, str]) -> None:
    """Coinbase : refuse une clé qui peut trader ou transférer (Numera n'a besoin que de lire)."""
    if provider != "coinbase":
        return
    try:
        permissions = await coinbase.fetch_permissions(credentials.get("key_name", ""), credentials.get("private_key", ""))
    except ValueError as exc:
        raise BusinessRuleError(tr("errors.connection_invalid_coinbase_key")) from exc
    except Exception as exc:
        raise BusinessRuleError(tr("errors.connection_key_rejected")) from exc
    if not permissions.get("can_view") or permissions.get("can_trade") or permissions.get("can_transfer"):
        raise BusinessRuleError(tr("errors.connection_key_not_read_only"))
