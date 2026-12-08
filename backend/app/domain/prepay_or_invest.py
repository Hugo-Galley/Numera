"""Rembourser un prêt par anticipation ou investir la même somme : comparaison du patrimoine net.

Fonctions pures. Les deux scénarios partent de la même trésorerie (capital remboursé + indemnités) et gardent
le même effort mensuel (mensualité + assurance du prêt d'origine) :
- « rembourser » : on verse `amount` + indemnités au prêt ; chaque mois, l'échéance baissée (ou absente) libère
  la différence avec l'échéancier d'origine, placée au rendement indiqué ;
- « investir » : on place `amount` + indemnités, le prêt suit son échéancier d'origine.
Horizon : de l'échéance qui reçoit le remboursement à la dernière échéance d'origine. Le placement est valorisé
net d'impôt (taux forfaitaire sur la plus-value, nul en cas de moins-value) ; patrimoine net = placement − capital
restant dû. Rendement composé mensuellement à `(1 + r)^(1/12) − 1`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.domain.loans import (
    LoanTerms,
    Prepayment,
    PrepaymentMode,
    ScheduleRow,
    build_schedule,
    remaining_principal,
    simulate_prepayment,
)

Winner = Literal["prepay", "invest", "tie"]
TIE_TOLERANCE = 0.01
BREAK_EVEN_MAX_PCT = 100.0


@dataclass(frozen=True)
class NetWorthPoint:
    date: date
    prepay: float  # patrimoine net si on rembourse
    invest: float  # patrimoine net si on investit


@dataclass(frozen=True)
class PrepayOrInvest:
    amount_applied: float
    penalty: float
    max_penalty: float  # plafond légal indicatif (crédit immobilier)
    interest_saved: float
    months_saved: int
    final_prepay: float
    final_invest: float
    difference: float  # investir − rembourser (positif : investir gagne)
    advantage: float  # |écart| en faveur du gagnant
    winner: Winner
    break_even_return_pct: float | None  # rendement brut à partir duquel investir l'emporte
    points: list[NetWorthPoint]


def _outflow(row: ScheduleRow | None) -> float:
    return 0.0 if row is None else row.payment + row.insurance + row.prepayment


def _net_of_tax(pot: float, contributed: float, tax_pct: float) -> float:
    return pot - max(pot - contributed, 0.0) * tax_pct / 100.0


def _series(
    base: list[ScheduleRow], after: list[ScheduleRow], start: int, lump: float, annual_return_pct: float, tax_pct: float
) -> list[NetWorthPoint]:
    monthly = (1 + annual_return_pct / 100.0) ** (1 / 12) - 1
    pot_prepay = contributed = 0.0
    pot_invest = lump
    points: list[NetWorthPoint] = []
    for i in range(start, len(base)):
        if i > start:
            pot_invest *= 1 + monthly
            freed = _outflow(base[i]) - _outflow(after[i] if i < len(after) else None)
            pot_prepay = pot_prepay * (1 + monthly) + freed
            contributed += freed
        debt_prepay = after[i].remaining if i < len(after) else 0.0
        points.append(NetWorthPoint(
            date=base[i].date,
            prepay=round(_net_of_tax(pot_prepay, contributed, tax_pct) - debt_prepay, 2),
            invest=round(_net_of_tax(pot_invest, lump, tax_pct) - base[i].remaining, 2),
        ))
    return points


def _break_even(base: list[ScheduleRow], after: list[ScheduleRow], start: int, lump: float, tax_pct: float) -> float | None:
    def diff(ret: float) -> float:
        last = _series(base, after, start, lump, ret, tax_pct)[-1]
        return last.invest - last.prepay

    if diff(0.0) >= 0:
        return 0.0
    if diff(BREAK_EVEN_MAX_PCT) < 0:
        return None
    low, high = 0.0, BREAK_EVEN_MAX_PCT
    for _ in range(50):
        mid = (low + high) / 2
        low, high = (mid, high) if diff(mid) < 0 else (low, mid)
    return round(high, 2)


def compare_prepay_or_invest(
    terms: LoanTerms,
    prepayments: list[Prepayment],
    *,
    amount: float,
    at: date,
    mode: PrepaymentMode,
    penalty_pct: float,
    annual_return_pct: float,
    tax_pct: float,
) -> PrepayOrInvest:
    """Lève `ValueError` s'il ne reste ni capital à rembourser ni échéance à comparer."""
    crd = remaining_principal(terms, prepayments, at)
    if crd <= 0 or amount <= 0:
        raise ValueError("no remaining principal to prepay")
    applied = round(min(amount, crd), 2)
    base = build_schedule(terms, prepayments)
    after = build_schedule(terms, [*prepayments, Prepayment(at, applied, mode)])
    start = next((i for i, row in enumerate(after) if row.prepayment > base[i].prepayment), None)
    if start is None:
        raise ValueError("prepayment falls outside the schedule")
    penalty = round(applied * penalty_pct / 100.0, 2)
    lump = applied + penalty

    points = _series(base, after, start, lump, annual_return_pct, tax_pct)
    final_prepay, final_invest = points[-1].prepay, points[-1].invest
    difference = round(final_invest - final_prepay, 2)
    sim = simulate_prepayment(terms, prepayments, applied, at, mode)
    return PrepayOrInvest(
        amount_applied=applied,
        penalty=penalty,
        max_penalty=sim["max_penalty"],
        interest_saved=sim["interest_saved"],
        months_saved=sim["months_saved"],
        final_prepay=final_prepay,
        final_invest=final_invest,
        difference=difference,
        advantage=abs(difference),
        winner="tie" if abs(difference) < TIE_TOLERANCE else ("invest" if difference > 0 else "prepay"),
        break_even_return_pct=_break_even(base, after, start, lump, tax_pct),
        points=points,
    )
