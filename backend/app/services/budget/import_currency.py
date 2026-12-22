"""Lignes d'un relevé dans une autre devise que le compte : conversion au taux de leur jour.

Les taux sont tous lus avant la première ligne importée, et validés au fur et à mesure (simple cache, valable seul) :
le verrou d'écriture de la base n'est jamais tenu pendant un appel réseau."""
import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import date

from sqlalchemy.orm import Session

from app.core.i18n import tr
from app.domain.csv_import import ImportRowError, ParsedRow
from app.integrations.currency import CurrencyConversionError
from app.models.account import Account
from app.services.comptes.exchange_rates import convert_amount, preload_historical_rates

Converted = dict[tuple[date, str, float], float]
CURRENCY_CODE = re.compile(r"^[A-Z]{3}$")


def _is_foreign(row: ParsedRow, account: Account) -> bool:
    return bool(row.currency) and row.currency != account.currency.upper()


async def convert_rows(db: Session, account: Account, rows: Iterable[ParsedRow]) -> Converted:
    """(jour, devise, montant) → montant dans la devise du compte ; une devise sans taux est absente."""
    target = account.currency
    wanted: dict[str, set[tuple[date, float]]] = defaultdict(set)
    for row in rows:
        if _is_foreign(row, account) and CURRENCY_CODE.match(row.currency):
            wanted[row.currency].add((row.date.date(), row.amount))
    if not wanted:
        return {}
    days = {currency: {day for day, _ in lines} for currency, lines in wanted.items()}
    days[target] = {day for of_currency in days.values() for day in of_currency}
    for currency, needed in days.items():
        await preload_historical_rates(db, currency, min(needed), max(needed))  # une requête réseau par devise
        db.commit()
    converted: Converted = {}
    for currency, lines in wanted.items():
        for day, amount in sorted(lines):
            try:
                value = await convert_amount(amount, currency, target, date=day, db=db)
            except CurrencyConversionError:
                break  # aucun taux, même courant : les autres jours n'en auront pas non plus
            finally:
                db.commit()
            converted[day, currency, amount] = round(value, 2)
    return converted


def account_amount(row: ParsedRow, account: Account, converted: Converted) -> float:
    """Montant de la ligne dans la devise du compte ; `ImportRowError` si sa devise n'a pas de taux."""
    if not _is_foreign(row, account):
        return row.amount
    amount = converted.get((row.date.date(), row.currency, row.amount))
    if amount is None:
        raise ImportRowError(tr("import.row_no_rate", currency=row.currency, account_currency=account.currency))
    if amount == 0:
        raise ImportRowError(tr("import.row_zero_amount"))
    return amount
