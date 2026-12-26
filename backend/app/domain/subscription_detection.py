"""Repérage des dépenses récurrentes jamais confirmées : même libellé, vrai rythme, montant stable ou presque (calcul pur).

Une série est cherchée sur tout le libellé (le prix peut varier un peu), sinon montant par montant : un même libellé
(« PayPal », « Apple ») porte souvent des achats et plusieurs abonnements."""
from calendar import monthrange
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from hashlib import sha256

from app.domain.audit import merchant_key
from app.domain.expected import MAX_RATIO, NEAR_DAYS, TOLERANCE, label_key, same_label, within, words_found
from app.domain.finance import is_lapsed
from app.domain.subscription_prices import CADENCES, cadence
from app.domain.subscriptions import PAYMENTS_PER_YEAR

SHIFT_DAYS = 5  # week-end, jour férié, mois court
PRICE_STEP = 0.25  # hausse de tarif ou facture qui varie un peu, d'un paiement à l'autre
MIN_PAYMENTS = 3
BANK_WORDS = frozenset(["prlv", "prelevement", "sepa", "carte", "cb", "paiement"])


@dataclass(frozen=True)
class Payment:
    """Prélèvement ; `amount` et `currency` : prix d'origine, `debit` : montant dans la devise du compte."""
    id: int
    account_id: int
    day: date
    label: str
    amount: float
    currency: str
    debit: float
    ignored: bool = False


@dataclass(frozen=True)
class Series:
    key: str  # identifiant stable d'un prélèvement à l'autre
    account_id: int
    frequency: str
    payments: tuple[Payment, ...]  # du plus ancien au plus récent

    @property
    def last(self) -> Payment:
        return self.payments[-1]


@dataclass(frozen=True)
class KnownRule:
    account_id: int
    name: str
    amount: float
    currency: str
    frequency: str
    day: int
    is_active: bool = True
    labels: tuple[str, ...] = ()  # libellés bancaires déjà confirmés


@dataclass(frozen=True)
class Refusal:
    account_id: int
    label: str
    amount: float


def series_label(label: str) -> str:
    """Partie stable du libellé ; à défaut de tout mot stable (« 1337 »), le libellé lui-même."""
    return label_key(label) or label.strip().lower()


def display_name(label: str) -> str:
    """Nom lisible : sans référence (elle change à chaque prélèvement) ni mot de la banque."""
    kept = [w for w in label.split() if not any(c.isdigit() for c in w) and merchant_key(w) not in BANK_WORDS]
    return " ".join(kept) or label


def _by_label(payments: Sequence[Payment]) -> list[tuple[str, list[Payment]]]:
    """Paiements d'un même libellé, coupé ou non par la banque. Dans l'ordre alphabétique, un libellé coupé précède
    immédiatement ceux qu'il commence : un seul passage suffit."""
    by_key: dict[str, list[Payment]] = defaultdict(list)
    for payment in payments:
        by_key[series_label(payment.label)].append(payment)
    groups: list[tuple[str, list[Payment]]] = []
    for key in sorted(by_key):
        if groups and same_label(groups[-1][0], key):
            groups[-1][1].extend(by_key[key])
        else:
            groups.append((key, by_key[key]))
    return groups


def _months_before(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def _rhythmic_tail(payments: list[Payment], step: int) -> list[Payment]:
    """Derniers paiements espacés de `step` mois, à quelques jours près et sans saut de prix ; une échéance peut manquer."""
    tail = [payments[-1]]
    periods = 0
    for payment in reversed(payments[:-1]):
        found = next((n for n in (periods + 1, periods + 2)
                      if abs((payment.day - _months_before(payments[-1].day, n * step)).days) <= SHIFT_DAYS), None)
        if found is None or not within(payment.amount, tail[-1].amount, PRICE_STEP):
            break
        periods = found
        tail.append(payment)
    return tail[::-1]


def _enough(tail: list[Payment], frequency: str, alone: bool) -> bool:
    """Trois paiements ; deux suffisent si rien d'autre ne porte ce libellé et si le prix n'a pas bougé (un peu, à l'année)."""
    if len(tail) != 2:
        return len(tail) >= MIN_PAYMENTS
    return alone and within(tail[0].amount, tail[1].amount, TOLERANCE if frequency == "yearly" else 0.0)


def _rhythm(payments: list[Payment], today: date, alone: bool) -> tuple[str, list[Payment]] | None:
    ordered = sorted(payments, key=lambda p: (p.day, p.id))
    for _low, _high, per_year, frequency in CADENCES:
        tail = _rhythmic_tail(ordered, 12 // per_year)
        if (cadence([p.day for p in tail]) == (per_year, frequency)
                and _enough(tail, frequency, alone and len(tail) == len(ordered))
                and not is_lapsed(frequency, tail[-1].day, today)):
            return frequency, tail
    return None


def _key(account_id: int, *parts: str) -> str:
    return f"{account_id}-{sha256('|'.join(parts).encode()).hexdigest()[:12]}"


def find_series(payments: Sequence[Payment], today: date) -> list[Series]:
    """Séries encore prélevées, une par abonnement probable."""
    accounts: dict[tuple[int, str], list[Payment]] = defaultdict(list)
    for payment in payments:
        accounts[(payment.account_id, payment.currency)].append(payment)
    result: list[Series] = []
    for (account_id, currency), mine in accounts.items():
        for label, group in _by_label(mine):
            whole = _rhythm(group, today, alone=True)
            if whole is not None:
                result.append(Series(_key(account_id, currency, label), account_id, whole[0], tuple(whole[1])))
                continue
            by_amount: dict[str, list[Payment]] = defaultdict(list)
            for payment in group:
                by_amount[f"{payment.amount:.2f}"].append(payment)
            for amount, same in by_amount.items():
                # Achat unique à l'année près, au centime : trop fréquent par hasard sous un libellé déjà chargé
                found = _rhythm(same, today, alone=False) if len(same) >= MIN_PAYMENTS else None
                if found is not None:
                    result.append(Series(_key(account_id, currency, label, amount), account_id, found[0], tuple(found[1])))
    return result


def _day_distance(a: int, b: int) -> int:
    gap = abs(a - b)
    return min(gap, 31 - gap)


def is_covered(series: Series, rule: KnownRule) -> bool:
    """Une récurrence existante (même en pause) porte-t-elle déjà cette série ?

    Son libellé confirmé ou son nom la désigne et le montant suit ; sinon, sur le même compte, montant, rythme et jour
    identiques (un loyer versé au nom du propriétaire)."""
    last = series.last
    amount = last.amount if rule.currency == last.currency else last.debit
    close = within(amount, rule.amount, PRICE_STEP)
    labels = {series_label(p.label) for p in series.payments}
    if any(same_label(a, b) for a in rule.labels for b in labels):
        return close
    named = words_found(rule.name, tuple({p.label for p in series.payments}))
    if any(named):
        loose = all(named) and not rule.labels
        return close or (loose and rule.amount / MAX_RATIO <= amount <= rule.amount * MAX_RATIO)
    return (not rule.labels and rule.is_active and rule.account_id == series.account_id
            and rule.frequency == series.frequency and within(amount, rule.amount, 0.0)
            and _day_distance(last.day.day, rule.day) <= NEAR_DAYS)


def is_refused(series: Series, refusals: Sequence[Refusal]) -> bool:
    """Déjà écartée : elle prolonge des paiements refusés, ou en reprend le libellé à un montant voisin."""
    if any(p.ignored for p in series.payments):
        return True
    return any(
        refusal.account_id == series.account_id and within(p.amount, refusal.amount, TOLERANCE)
        and same_label(series_label(refusal.label), series_label(p.label))
        for refusal in refusals for p in series.payments)


def is_mirrored(series: Series, has_credit: Callable[[Payment], bool]) -> bool:
    """Virement interne pas encore relié : les deux derniers paiements ont chacun leur crédit sur un autre compte."""
    return all(has_credit(p) for p in series.payments[-2:])


def schedule(series: Series, today: date) -> tuple[date, int]:
    """(première échéance, jour du mois) de la récurrence : l'échéance déjà réglée par le dernier paiement, au jour
    habituel ; la suivante si celle-ci est encore à venir (payée en avance)."""
    last = series.last.day
    if series.frequency == "yearly":
        return last, last.day
    seen = Counter(p.day.day for p in series.payments)
    day = max(reversed([p.day.day for p in series.payments]), key=lambda d: seen[d])
    months = [_months_before(last.replace(day=1), n) for n in (1, 0, -1)]
    dues = [m.replace(day=min(day, monthrange(m.year, m.month)[1])) for m in months]
    due = min(dues, key=lambda d: abs((d - last).days))
    if due > today:
        step = 12 // PAYMENTS_PER_YEAR[series.frequency]
        month = _months_before(due.replace(day=1), -step)
        due = month.replace(day=min(day, monthrange(month.year, month.month)[1]))
    return due, day
