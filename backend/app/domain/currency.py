"""Conversion en EUR : source unique de tout montant converti avec les taux courants.

`rates` vient de `integrations/currency.py::get_exchange_rates("EUR")` : unités de devise pour 1 EUR. Pour une
conversion datée (historique), passer par `services/comptes/exchange_rates.py::convert_amount` ou `FxBook`.
Flux (revenus, dépenses, dividendes) : `FlowRates`, obtenu par `services/comptes/exchange_rates.py::flow_rates`.

Politique pour une devise sans taux (ou à taux nul) : **jamais au pair** (1:1, qui comptait 100 SEK pour 100 EUR).
`eur_or_none` renvoie None (l'appelant décide, ex. cours inconnu) ; `to_eur` exclut le montant des totaux (0.0)
et le journalise. Écrire `montant / rates.get(devise, 1.0)` à la main est interdit (garde-fou
`tests/garde_fous/test_currency_guard.py`)."""
from bisect import bisect_right
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from typing import Any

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


# Un taux plus ancien que cela ne vaut pas mieux que le taux courant (série incomplète, hors ligne)
MAX_RATE_AGE = timedelta(days=31)


class FlowRates:
    """Conversion des flux d'une vue dans **une seule** devise, chaque montant au taux de son jour.

    Vue globale : euros. Vue d'un compte : la devise du compte, où ses montants sont déjà exprimés (aucune conversion).
    Sans taux daté connu, le taux courant ; devise sans aucun taux : exclue des totaux, jamais au pair (`to_eur`)."""

    def __init__(self, currency: str = "EUR", current: Mapping[str, float] | None = None,
                 series: Mapping[str, Mapping[date, float]] | None = None) -> None:
        self.currency = _code(currency)
        self._current = current or {}
        self._series = {code: (sorted(rates), rates) for code, rates in (series or {}).items()}

    def _rates_on(self, code: str, day: date | None) -> dict[str, float]:
        days, rates = self._series.get(code, ([], {}))
        index = bisect_right(days, day) if day else 0
        if day and index and day - days[index - 1] <= MAX_RATE_AGE:
            return {code: rates[days[index - 1]]}
        return {code: self._current[code]} if code in self._current else {}

    def convert(self, amount: float, currency: str | None, day: date | str | None) -> float:
        """`amount` dans la devise de la vue ; `day` : date du flux (ISO accepté, None pour un compte en euros)."""
        source = _code(currency)
        if source == self.currency:
            return float(amount)
        when = date.fromisoformat(day[:10]) if isinstance(day, str) else day
        return convert(amount, source, self.currency, self._rates_on(source, when) | self._rates_on(self.currency, when))

    def total(self, rows: Iterable[Any]) -> float:
        """Somme de lignes (`currency`, `day`, `total`) agrégées par devise et par jour."""
        return sum(self.convert(row.total, row.currency, row.day) for row in rows)
