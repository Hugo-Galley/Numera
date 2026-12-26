"""Échéances attendues sur un compte relié à une banque : quelle opération reçue réalise quelle récurrence ?

Sûr (rattachée sans question) = libellé déjà confirmé pour cette récurrence, montant proche, une seule candidate.
Tout autre rapprochement plausible est une question. Un refus ne vaut que pour un montant voisin : le 13e mois et la
paie portent le même libellé."""
import re
from dataclasses import dataclass
from datetime import date

from app.domain.audit import merchant_key

DAYS_BEFORE = 5
DAYS_AFTER = 7
TOLERANCE = 0.10
SALARY_TOLERANCE = 0.20  # primes, absences, tickets : la paie varie d'un mois à l'autre
NEAR_DAYS = 3  # montant voisin sans aucun mot commun : seulement tout près de l'échéance
MAX_RATIO = 2.5  # au-delà, le montant n'a plus de rapport avec celui attendu
MIN_WORDS = 3  # libellé tronqué : assez de mots communs pour conclure

_NOISE = frozenset(["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre", "cet", "cest"])
_GENERIC = frozenset(["alimentation", "virement", "versement", "paiement", "prelevement", "abonnement", "carte", "compte", "pour", "vers"])


@dataclass(frozen=True)
class Expected:
    rule_id: int
    name: str
    type: str
    due: date
    amount: float
    tolerance: float = TOLERANCE
    strict: bool = False  # montant trop différent : ignoré, jamais demandé (salaire)


@dataclass(frozen=True)
class Operation:
    id: int
    day: date
    type: str
    amount: float
    labels: tuple[str, ...]


@dataclass(frozen=True)
class Decision:
    rule_id: int
    label_key: str
    amount: float
    accepted: bool


@dataclass(frozen=True)
class Match:
    rule_id: int
    due: date
    operation_id: int
    sure: bool


def label_key(label: str) -> str:
    """Partie stable d'un libellé bancaire : sans références, dates, heures ni noms de mois."""
    words = merchant_key(" ".join(w for w in label.split() if not re.search(r"\d", w))).split()
    return " ".join(w for w in words if len(w) > 1 and w not in _NOISE)


def same_label(a: str, b: str) -> bool:
    """Même clé, ou l'une est le début de l'autre (la banque et Numera coupent les longs libellés)."""
    if a == b:
        return bool(a)
    short, long = sorted((a, b), key=len)
    return len(short.split()) >= MIN_WORDS and long.startswith(short)


def within(amount: float, expected: float, tolerance: float) -> bool:
    return abs(amount - expected) <= tolerance * expected + 0.005


def in_window(day: date, due: date) -> bool:
    return -DAYS_BEFORE <= (day - due).days <= DAYS_AFTER


def words_found(name: str, labels: tuple[str, ...]) -> list[bool]:
    """Pour chaque mot parlant du nom d'une récurrence : est-il dans les libellés ?"""
    text = " ".join(merchant_key(label) for label in labels)
    words = [w for w in merchant_key(name).split() if len(w) >= MIN_WORDS and w not in _GENERIC]
    return [f" {w} " in f" {text} " or (len(w) > MIN_WORDS and w in text) for w in words]


def _in_usual_range(amount: float, confirmed: set[float]) -> bool:
    """Facture qui varie : libellé confirmé à plusieurs montants, tout montant entre eux est attendu."""
    return len(confirmed) > 1 and min(confirmed) * (1 - TOLERANCE) <= amount <= max(confirmed) * (1 + TOLERANCE)


def _rank(exp: Expected, op: Operation, decisions: list[Decision], today: date) -> int | None:
    """0 : sûr ; 1 à 3 : question, de la plus à la moins probable ; None : sans rapport."""
    if op.type != exp.type or not in_window(op.day, exp.due) or exp.amount <= 0:
        return None
    keys = [label_key(label) for label in op.labels]
    mine = [d for d in decisions if d.rule_id == exp.rule_id and any(same_label(d.label_key, k) for k in keys)]
    if any(not d.accepted and within(op.amount, d.amount, TOLERANCE) for d in mine):
        return None
    confirmed = {d.amount for d in mine if d.accepted}
    known = bool(confirmed)
    near = within(op.amount, exp.amount, exp.tolerance) or (not exp.strict and _in_usual_range(op.amount, confirmed))
    plausible = near or (not exp.strict and exp.amount / MAX_RATIO <= op.amount <= exp.amount * MAX_RATIO)
    if known:
        return 0 if near else (1 if plausible else None)
    # Libellé inconnu : avant l'échéance, la bonne opération peut encore arriver
    return _unknown_rank(exp, op, near) if plausible and today >= exp.due else None


def _unknown_rank(exp: Expected, op: Operation, near: bool) -> int | None:
    if any(words_found(exp.name, op.labels)):
        return 2
    exact = within(op.amount, exp.amount, 0.0)
    close = near and (exp.strict or abs((op.day - exp.due).days) <= NEAR_DAYS)
    return 3 if exact or close else None


def propose(expected: list[Expected], operations: list[Operation], decisions: list[Decision],
            today: date) -> list[Match]:
    """Appariement 1 pour 1, du plus probable au moins probable, puis au plus proche en date et en montant."""
    edges = [(rank, abs((op.day - exp.due).days), round(abs(op.amount - exp.amount), 2), exp, op)
             for exp in expected for op in operations
             if (rank := _rank(exp, op, decisions, today)) is not None]
    edges.sort(key=lambda e: (e[0], e[1], e[2], e[3].due, e[3].rule_id, e[4].id))
    certain = [(exp, op) for rank, _, _, exp, op in edges if rank == 0]
    used_exp: set[tuple[int, date]] = set()
    used_op: set[int] = set()
    matches: list[Match] = []
    for rank, _, _, exp, op in edges:
        if (exp.rule_id, exp.due) in used_exp or op.id in used_op:
            continue
        used_exp.add((exp.rule_id, exp.due))
        used_op.add(op.id)
        rivals = sum(1 for e, o in certain if (e == exp) != (o == op))
        matches.append(Match(exp.rule_id, exp.due, op.id, sure=rank == 0 and rivals == 0))
    return matches
