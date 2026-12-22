"""Rapprochement d'une opération bancaire et d'une saisie (manuelle, générée par une récurrence ou importée en CSV) :
même compte, même type, même montant au centime, à `WINDOW_DAYS` jours près.

Sûr = une seule candidate, et soit à `SURE_DAYS` jours au plus, soit libellé correspondant (même marchand canonique
ou libellé saisi contenu dans celui de la banque). Sinon doute, sur la candidate la plus proche en date.

Saisie en devise : la banque débite à son taux, frais compris, donc un montant un peu différent. À `FX_TOLERANCE` près,
toujours un doute (`match_foreign`) : jamais fusionnée d'office."""
from dataclasses import dataclass
from datetime import datetime

from app.domain.audit import merchant_key

WINDOW_DAYS = 5
SURE_DAYS = 2
FX_TOLERANCE = 0.05  # écart de taux du jour + commission de change d'une carte


@dataclass(frozen=True)
class MatchLine:
    id: int
    date: datetime
    type: str
    amount: float
    merchant: str
    merchant_id: int | None = None


@dataclass(frozen=True)
class BankMatch:
    candidate_id: int
    sure: bool


def labels_match(user: str, bank: str) -> bool:
    """Le libellé saisi (sans accents, casse, chiffres ni ponctuation) figure, en mots entiers, dans celui de la banque."""
    key = merchant_key(user)
    return bool(key) and f" {key} " in f" {merchant_key(bank)} "


def _gap(a: MatchLine, b: MatchLine) -> int:
    return abs((a.date.date() - b.date.date()).days)


def _same_label(a: MatchLine, b: MatchLine) -> bool:
    if a.merchant_id is not None and a.merchant_id == b.merchant_id:
        return True
    return labels_match(a.merchant, b.merchant) or labels_match(b.merchant, a.merchant)


def match(target: MatchLine, candidates: list[MatchLine]) -> BankMatch | None:
    found = sorted(
        (c for c in candidates
         if c.type == target.type and round(c.amount, 2) == round(target.amount, 2) and _gap(c, target) <= WINDOW_DAYS),
        key=lambda c: (_gap(c, target), c.id),
    )
    if not found:
        return None
    best = found[0]
    sure = len(found) == 1 and (_gap(best, target) <= SURE_DAYS or _same_label(best, target))
    return BankMatch(candidate_id=best.id, sure=sure)


def match_foreign(target: MatchLine, candidates: list[MatchLine]) -> BankMatch | None:
    """Saisie en devise (montant converti) que le débit réel `target` recouvre peut-être : la plus proche en montant,
    puis en date."""
    found = sorted(
        (c for c in candidates
         if c.type == target.type and _gap(c, target) <= WINDOW_DAYS
         and abs(c.amount - target.amount) <= FX_TOLERANCE * target.amount),
        key=lambda c: (round(abs(c.amount - target.amount), 2), _gap(c, target), c.id),
    )
    return BankMatch(candidate_id=found[0].id, sure=False) if found else None
