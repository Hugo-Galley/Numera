"""Cours des titres : cotation actuelle (cache mémoire 1 h, enregistrée en base), historique et cours à une date."""
import copy
from datetime import date as date_type
from datetime import datetime, timedelta
from typing import Any

import anyio
import httpx
from sqlalchemy.orm import Session

from app.core.circuit_breaker import CircuitBreaker
from app.core.config import settings
from app.core.logging import get_logger
from app.core.time import now_local
from app.domain.currency import eur_or_none
from app.domain.market import guess_quote_currency, normalize_price
from app.integrations import yahoo_finance
from app.integrations.currency import get_exchange_rates
from app.repositories.investissement import security_prices

logger = get_logger(__name__)

# In-memory quote cache
# symbol -> {"price": float, "currency": str, "name": str, "type": str, "price_eur": float, "expires_at": datetime}
_QUOTES_CACHE: dict[str, dict[str, Any]] = {}
CACHE_TTL = timedelta(hours=1)
# Cache négatif : une cotation de repli (Yahoo en panne ou sans cours) est mémorisée aussi longtemps que son `expires_at`
FAILURE_TTL = timedelta(minutes=10)
# symbole -> fin du cache négatif. On ne mémorise que l'échec, pas la cotation de repli : elle est relue en base à
# chaque appel (un cours enregistré entre-temps doit être pris en compte).
_FAILED_SYMBOLS: dict[str, datetime] = {}
MAX_CONCURRENT_QUOTES = 4
# Disjoncteur Yahoo : 3 échecs réseau consécutifs coupent les appels pendant 10 min
_yahoo_breaker = CircuitBreaker(threshold=3, cooldown=FAILURE_TTL)


def _demo_stored_quote(db: Session | None, sym: str) -> dict[str, Any] | None:
    from app.db.session import SessionLocal

    session = db or SessionLocal()
    try:
        last = security_prices.latest_demo(session, sym)
    finally:
        if db is None:
            session.close()
    if last is None:
        return None
    return {
        "symbol": sym,
        "name": sym,
        "price": round(last.close, 4),
        "currency": last.currency,
        "price_eur": round(last.close, 4),
        "type": "ETF",
        "price_date": last.date.isoformat(),
        "stale": False,
        "expires_at": now_local() + timedelta(minutes=5),
    }


def _cached_or_demo(symbols: list[str], db: Session | None, now: datetime) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Cotations déjà connues (démo, cache valide) et symboles à interroger."""
    output: dict[str, dict[str, Any]] = {}
    missing_symbols: list[str] = []
    for s in symbols:
        sym = s.strip().upper()
        if not sym:
            continue
        # Démo : les titres du jeu fictif gardent leurs cours générés (un cours réel casserait la courbe)
        demo_price = _demo_stored_quote(db, sym) if settings.DEMO_MODE else None
        if demo_price is not None:
            output[sym] = demo_price
            continue
        cached = _QUOTES_CACHE.get(sym)
        if cached and cached.get("expires_at", now) > now:
            output[sym] = copy.deepcopy(cached)  # l'appelant peut modifier ce qu'il reçoit
        else:
            missing_symbols.append(sym)
    return output, missing_symbols


async def _fetch_quote(client: httpx.AsyncClient, sym: str, rates: dict[str, float], now: datetime) -> tuple[dict[str, Any], date_type, float] | None:
    """Cotation Yahoo du jour : (cotation, jour du cours, cours) ou None si Yahoo n'a pas de cours."""
    result = await yahoo_finance.fetch_chart(client, sym, {"interval": "1d", "range": "1d"})
    if not result:
        return None
    meta = result.get("meta", {})
    raw_price = meta.get("regularMarketPrice") or meta.get("previousClose") or 0.0
    if not raw_price:
        return None
    price, currency = normalize_price(raw_price, meta.get("currency") or "EUR")
    market_time = meta.get("regularMarketTime")
    price_day = datetime.fromtimestamp(market_time).date() if market_time else now.date()
    price_eur = eur_or_none(price, currency, rates)
    quote_data = {
        "symbol": sym,
        "name": meta.get("shortName") or meta.get("symbol") or sym,
        "price": round(price, 4),
        "currency": currency,
        "price_eur": round(price_eur, 4) if price_eur is not None else 0.0,
        "type": meta.get("instrumentType") or "EQUITY",
        "price_date": price_day.isoformat(),
        "stale": False,
        "expires_at": now + CACHE_TTL,
    }
    return quote_data, price_day, price


def _fallback_quote(db: Session | None, sym: str, rates: dict[str, float], now: datetime) -> dict[str, Any]:
    """Échec : dernier cours enregistré si on en a un, sinon cotation vide."""
    last = security_prices.latest(db, sym) if db is not None else None
    if last is not None:
        price_eur = eur_or_none(last.close, last.currency, rates)
        return {
            "symbol": sym,
            "name": sym,
            "price": round(last.close, 4),
            "currency": last.currency,
            "price_eur": round(price_eur, 4) if price_eur is not None else 0.0,
            "type": "UNKNOWN",
            "price_date": last.date.isoformat(),
            "stale": True,
            "expires_at": now + FAILURE_TTL,
        }
    return {
        "symbol": sym,
        "name": sym,
        "price": 0.0,
        "currency": guess_quote_currency(sym),
        "price_eur": 0.0,
        "type": "UNKNOWN",
        "price_date": None,
        "stale": True,
        "expires_at": now + FAILURE_TTL,
    }


_UNCOMMITTED_PRICES = "uncommitted_security_prices"


def persist_fetched_prices(db: Session) -> None:
    """Valide les cours écrits par `get_market_quotes` / `fetch_price_history` dans cette session (sans effet sinon :
    un commit inutile viderait le cache de valorisation)."""
    if db.info.pop(_UNCOMMITTED_PRICES, False):
        db.commit()


async def _fetch_all(symbols: list[str], rates: dict[str, float], now: datetime) -> dict[str, Any]:
    """Cotations Yahoo en parallèle (concurrence bornée) : `{symbole: (cotation, jour, cours) | None}`.
    Aucune requête quand le disjoncteur est ouvert ; une erreur réseau compte comme un échec du service."""
    limiter = anyio.CapacityLimiter(MAX_CONCURRENT_QUOTES)
    results: dict[str, Any] = {}

    async def one(client: httpx.AsyncClient, sym: str) -> None:
        results[sym] = None
        if not _yahoo_breaker.allow():
            return
        async with limiter:
            try:
                results[sym] = await _fetch_quote(client, sym, rates, now)
            except Exception as e:
                _yahoo_breaker.failure()
                logger.warning(f"Error fetching quote for '{sym}': {e}")
                return
        _yahoo_breaker.success()

    async with yahoo_finance.client(8.0) as client, anyio.create_task_group() as tasks:
        for sym in symbols:
            tasks.start_soon(one, client, sym)
    return {sym: results[sym] for sym in symbols}


async def get_market_quotes(symbols: list[str], db: Session | None = None) -> dict[str, dict[str, Any]]:
    """
    Cours actuels d'une liste de tickers, avec conversion en EUR (cache mémoire 1 h).

    Avec `db`, chaque cours obtenu est enregistré dans `security_prices` ; si Yahoo ne répond pas,
    on renvoie le dernier cours enregistré avec `stale=True` plutôt qu'un prix nul.
    Les cours sont seulement écrits (flush) dans la transaction de l'appelant ; un service de lecture (GET)
    les valide ensuite avec `persist_fetched_prices(db)`.
    Chaque cotation porte `price_date` et `stale`. `price == 0` signifie « aucun cours connu ».
    """
    now = now_local()
    output, missing_symbols = _cached_or_demo(symbols, db, now)
    if not missing_symbols:
        return output

    rates = await get_exchange_rates("EUR")
    to_fetch = [sym for sym in missing_symbols if _FAILED_SYMBOLS.get(sym, now) <= now]
    fetched_quotes = await _fetch_all(to_fetch, rates, now)

    stored_any = False
    for sym, fetched in fetched_quotes.items():
        if fetched:
            _FAILED_SYMBOLS.pop(sym, None)
            quote_data, price_day, price = fetched
            _QUOTES_CACHE[sym] = copy.deepcopy(quote_data)
            output[sym] = quote_data
            if db is not None:
                security_prices.store_price(db, sym, price_day, round(price, 6), quote_data["currency"])
                stored_any = True
        else:
            _FAILED_SYMBOLS[sym] = now + FAILURE_TTL  # cache négatif : pas de nouvel appel avant ce délai
    for sym in missing_symbols:
        if sym not in output:
            output[sym] = _fallback_quote(db, sym, rates, now)

    if stored_any and db is not None:
        db.flush()  # le commit revient à l'appelant
        db.info[_UNCOMMITTED_PRICES] = True
    return output


async def fetch_price_history(db: Session, ticker: str, start: date_type) -> int:
    """Télécharge les clôtures journalières de `ticker` depuis `start` et les enregistre. Renvoie le nombre de jours."""
    sym = ticker.upper().strip()
    period1 = int(datetime.combine(start, datetime.min.time()).timestamp())
    period2 = int(now_local().timestamp())
    async with yahoo_finance.client(15.0) as client:
        result = await yahoo_finance.fetch_chart(client, sym, {"interval": "1d", "period1": str(period1), "period2": str(period2)})
    if not result:
        return 0
    raw_currency = result.get("meta", {}).get("currency") or guess_quote_currency(sym)
    timestamps = result.get("timestamp") or []
    closes = ((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    count = 0
    for ts, close in zip(timestamps, closes, strict=False):
        if close is None:
            continue
        price, currency = normalize_price(close, raw_currency)
        security_prices.store_price(db, sym, datetime.fromtimestamp(ts).date(), round(price, 6), currency)
        count += 1
    db.flush()
    db.info[_UNCOMMITTED_PRICES] = True
    return count


async def get_price_on(db: Session, ticker: str, day: date_type, max_gap_days: int = 7) -> dict[str, Any] | None:
    """
    Cours de clôture de `ticker` au jour `day` (ou au dernier jour de cotation précédent).
    Si la base n'a rien de suffisamment proche, on télécharge l'historique depuis `day`.
    Renvoie {"price", "currency", "date"} ou None.
    """
    row = security_prices.latest(db, ticker, on_or_before=day)
    if row is None or (day - row.date).days > max_gap_days:
        try:
            await fetch_price_history(db, ticker, day - timedelta(days=max_gap_days))
        except Exception as e:
            logger.warning(f"Could not fetch price history for '{ticker}': {e}")
        row = security_prices.latest(db, ticker, on_or_before=day)
    if row is None or (day - row.date).days > max_gap_days:
        return None
    return {"price": row.close, "currency": row.currency, "date": row.date.isoformat()}


async def refresh_held_prices(db: Session) -> int:
    """Rafraîchit et enregistre le cours de tous les titres détenus (tâche de fond)."""
    tickers = security_prices.held_tickers(db)
    if tickers:
        await get_market_quotes(tickers, db=db)
        persist_fetched_prices(db)
    return len(tickers)
