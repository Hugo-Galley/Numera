"""Taux de change datés et conversion de montants.

Ne commit jamais : le taux découvert est écrit (flush) dans la transaction de l'appelant, qui décide de la valider."""
from datetime import date as date_type
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.time import today_local
from app.domain.currency import MAX_RATE_AGE, FlowRates
from app.integrations.currency import CurrencyConversionError, fetch_historical_rate, fetch_rate_series, get_exchange_rates
from app.repositories.comptes import exchange_rates as repo


async def get_historical_rate(db: Session, date: date_type, currency: str, base: str = "EUR") -> float:
    """Taux à une date (1 `base` = X `currency`), mis en cache en base (taux exprimés en EUR uniquement)."""
    if currency == base:
        return 1.0

    if base == "EUR":
        cached = repo.find_rate(db, date, currency)
        if cached:
            return cached
        rate = await fetch_historical_rate(date, currency)
        if rate:
            repo.store_rate(db, date, currency, rate)
            db.flush()
            return rate

    # Repli sur le taux courant si l'historique est indisponible
    rate = (await get_exchange_rates(base)).get(currency)
    if not rate:
        raise CurrencyConversionError(currency, base)
    return rate


# Le dernier taux publié peut dater de quelques jours (week-end, fériés, publication en fin d'après-midi)
PUBLICATION_LAG = timedelta(days=4)


async def preload_historical_rates(
    db: Session, currency: str, start: date_type, end: date_type, persist: bool = True,
) -> dict[date_type, float]:
    """Taux (1 EUR = X `currency`) de `start` à `end`, lus en une requête ; seule la période absente de la base est
    demandée à Frankfurter (une requête de série) et écrite en une instruction groupée.

    Les jours sans publication (week-ends, fériés) reprennent le dernier taux connu, comme le fait Frankfurter pour
    une date isolée. Rien n'est écrit au-delà du dernier taux publié (dates futures). Réseau en échec : les taux déjà
    en base, sans erreur (l'échec est mémorisé par `fetch_rate_series`). `persist=False` : simple lecture, rien n'est
    écrit (une route de lecture ne prend pas le verrou de la base)."""
    if currency == "EUR":
        return {}
    cached = repo.rates_between(db, currency, start, end + timedelta(days=1))
    # Premier jour absent : des taux isolés (un par opération convertie) ne font pas une série complète
    fetch_from = start
    while fetch_from in cached:
        fetch_from += timedelta(days=1)
    if fetch_from > end - PUBLICATION_LAG and cached:
        return cached
    series = await fetch_rate_series(fetch_from - timedelta(days=7), end, currency)
    if not series:
        return cached
    fetched: dict[date_type, float] = {}
    rate = None
    day = min(series)
    while day <= min(end, max(series)):
        rate = series.get(day, rate)
        if day >= fetch_from and rate is not None:
            fetched[day] = rate
        day += timedelta(days=1)
    if persist:
        repo.store_rates(db, currency, {d: r for d, r in fetched.items() if d not in cached})
        db.flush()
    return fetched | cached


async def flow_rates(db: Session, start: datetime | None, end: datetime, account_id: int | None = None) -> FlowRates:
    """Taux des flux de [start, end[ (`start` None : depuis la première opération), source unique de toutes les vues.

    Vue d'un compte : ses montants restent dans sa devise. Vue globale : euros, au taux du jour de chaque flux. Lecture
    seule ; `refresh_flow_rates` (tâche de fond) garde les séries en base."""
    current = await get_exchange_rates("EUR")
    if account_id:
        return FlowRates(repo.account_currency(db, account_id), current)
    currencies = repo.foreign_currencies(db)
    first = start.date() if start else repo.first_flow_day(db)
    last = min((end - timedelta(days=1)).date(), today_local())
    if not currencies or first is None or first > last:
        return FlowRates("EUR", current)
    # Marge avant la période : un flux du premier jour lit le même dernier taux connu quelle que soit la fenêtre de la vue
    since = first - MAX_RATE_AGE
    return FlowRates("EUR", current, {c: await preload_historical_rates(db, c, since, last, persist=False) for c in currencies})


async def refresh_flow_rates(db: Session) -> None:
    """Enregistre les taux quotidiens des devises de mes comptes, de la première opération à aujourd'hui."""
    first = repo.first_flow_day(db)
    if first is None:
        return
    for currency in repo.foreign_currencies(db):
        await preload_historical_rates(db, currency, first - MAX_RATE_AGE, today_local())
        db.commit()  # une devise à la fois : le verrou n'est pas tenu pendant l'appel suivant


async def convert_amount(
    amount: float,
    from_currency: str,
    to_currency: str = "EUR",
    date: date_type | None = None,
    db: Session | None = None,
) -> float:
    """Convertit un montant. Avec `date` et `db`, taux historiques (taux croisé via l'EUR pour toute paire),
    sinon taux courants. Lève `CurrencyConversionError` si aucun taux n'est disponible."""
    if from_currency == to_currency:
        return amount

    if date and db:
        # 1 EUR = X from_currency ; 1 EUR = Y to_currency  =>  amount / X * Y
        from_per_eur = await get_historical_rate(db, date, from_currency, base="EUR")
        to_per_eur = await get_historical_rate(db, date, to_currency, base="EUR")
        return amount / from_per_eur * to_per_eur

    rates = await get_exchange_rates(to_currency)
    rate = rates.get(from_currency)
    if not rate:
        raise CurrencyConversionError(from_currency, to_currency)
    return amount / rate
