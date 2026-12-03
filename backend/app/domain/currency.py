"""Conversion en EUR : source unique de tout montant converti avec les taux courants.

`rates` vient de `integrations/currency.py::get_exchange_rates("EUR")` : unités de devise pour 1 EUR. Pour une
conversion datée (historique), passer par `services/comptes/exchange_rates.py::convert_amount` ou `FxBook`.

Politique pour une devise sans taux (ou à taux nul) : **jamais au pair** (1:1, qui comptait 100 SEK pour 100 EUR).
`eur_or_none` renvoie None (l'appelant décide, ex. cours inconnu) ; `to_eur` exclut le montant des totaux (0.0)
et le journalise. Écrire `montant / rates.get(devise, 1.0)` à la main est interdit (garde-fou
`tests/garde_fous/test_currency_guard.py`)."""
from collections.abc import Iterable, Mapping
from datetime import date

from app.core.logging import get_logger

logger = get_logger(__name__)


def _code(currency: str | None) -> str:
    return (currency or "EUR").upper()


def eur_or_none(amount: float, currency: str | None, rates: Mapping[str, float]) -> float | None:
    """`amount` (dans `currency`) en EUR ; None si la devise n'a pas de taux exploitable."""
    code = _code(currency)
    if code == "EUR":
        return float(amount)
    rate = rates.get(code)
    if not rate:
        return None
    return float(amount) / rate


def rate_on(series: Mapping[date, float], day: date) -> float | None:
    """Taux d'une série datée (1 EUR = X devise) à `day` : celui du jour, sinon le dernier connu avant ; None sinon."""
    if day in series:
        return series[day]
    earlier = [d for d in series if d <= day]
    return series[max(earlier)] if earlier else None


def to_eur(amount: float, currency: str | None, rates: Mapping[str, float]) -> float:
    """`amount` en EUR ; devise sans taux : 0.0 (exclu des totaux, journalisé), jamais au pair."""
    value = eur_or_none(amount, currency, rates)
    if value is None:
        logger.warning("Pas de taux EUR pour %s : montant exclu des totaux en EUR", _code(currency))
        return 0.0
    return value


def sum_eur(rows_by_currency: Mapping[str, float] | Iterable[tuple[str, float]], rates: Mapping[str, float]) -> float:
    """Somme en EUR de montants par devise (`{devise: total}` ou paires `(devise, total)`)."""
    pairs = rows_by_currency.items() if isinstance(rows_by_currency, Mapping) else rows_by_currency
    return sum(to_eur(total, currency, rates) for currency, total in pairs)


def convert(amount: float, source: str | None, target: str | None, rates: Mapping[str, float]) -> float:
    """`amount` de `source` vers `target` par l'EUR (taux courants) ; même politique que `to_eur`."""
    if _code(source) == _code(target):
        return float(amount)
    eur = to_eur(amount, source, rates)
    target_rate = 1.0 if _code(target) == "EUR" else rates.get(_code(target))
    if not target_rate:
        logger.warning("Pas de taux EUR pour %s : montant exclu", _code(target))
        return 0.0
    return eur * target_rate
