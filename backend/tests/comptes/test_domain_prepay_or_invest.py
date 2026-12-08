"""Rembourser un prêt par anticipation ou investir : cas chiffrés vérifiés à la main.

Prêt de référence : 12 000 € à 0 %, 24 mois, première échéance le 2025-01-01 (500 €/mois).
Remboursement de 6 000 € le 2025-06-15 : appliqué après l'échéance n°6 (capital restant 9 000 → 3 000),
mensualité conservée → 6 échéances de moins (le prêt s'arrête à l'échéance 12 au lieu de 24).
Horizon de comparaison : échéances 6 → 24 = 18 mois. Les 12 mensualités libérées (n°13 à 24) sont placées.
"""
from datetime import date

import pytest

from app.domain.loans import LoanTerms, simulate_prepayment
from app.domain.prepay_or_invest import compare_prepay_or_invest

TERMS = LoanTerms(principal=12_000, annual_rate_pct=0, duration_months=24, start_date=date(2025, 1, 1))
AT = date(2025, 6, 15)


def run(**kwargs):
    params = {"amount": 6_000, "at": AT, "mode": "reduce_duration", "penalty_pct": 0, "annual_return_pct": 0, "tax_pct": 0}
    params.update(kwargs)
    return compare_prepay_or_invest(TERMS, [], **params)


def test_zero_rate_zero_return_is_a_tie():
    res = run()
    assert res.amount_applied == 6_000
    assert res.months_saved == 12
    assert res.interest_saved == 0
    assert res.final_prepay == 6_000  # 12 × 500 € libérés, sans rendement
    assert res.final_invest == 6_000
    assert res.difference == 0
    assert res.winner == "tie"


def test_penalty_is_paid_only_when_prepaying():
    res = run(penalty_pct=1)  # 60 € d'indemnités : investis dans l'autre scénario
    assert res.penalty == 60
    assert res.final_prepay == 6_000
    assert res.final_invest == 6_060
    assert res.winner == "invest"
    assert res.difference == 60
    assert res.advantage == 60


def test_return_and_tax_compound_monthly():
    # 21 % par an : 1,21^(18/12) = 1,1³ = 1,331 exactement.
    res = run(annual_return_pct=21, tax_pct=30)
    # Investir : 6 000 × 1,331 = 7 986, gain 1 986, impôt 595,80 → 7 390,20
    assert res.final_invest == pytest.approx(7_390.20, abs=0.01)
    # Prêt remboursé : 500 € versés fin des mois 13..24, q = 1,21^(1/12) = 1,1^(1/6)
    q = 1.1 ** (1 / 6)
    fv = 500 * (q**12 - 1) / (q - 1)  # ≈ 6 558,1
    expected = fv - 0.3 * (fv - 6_000)
    assert res.final_prepay == pytest.approx(expected, abs=0.01)
    assert res.final_prepay == pytest.approx(6_390.4, abs=0.1)
    assert res.winner == "invest"
    assert res.difference == pytest.approx(res.final_invest - res.final_prepay, abs=0.01)


def test_tax_is_zero_on_a_loss():
    res = run(annual_return_pct=-10, tax_pct=30)
    assert res.final_invest < 6_000
    assert res.final_invest == pytest.approx(6_000 * 0.9 ** 1.5, abs=0.01)  # pas d'impôt négatif


def test_interest_saved_matches_loan_simulation():
    terms = LoanTerms(principal=200_000, annual_rate_pct=3.6, duration_months=300, start_date=date(2025, 1, 5))
    at = date(2030, 1, 10)
    res = compare_prepay_or_invest(
        terms, [], amount=20_000, at=at, mode="reduce_duration", penalty_pct=0, annual_return_pct=5, tax_pct=30,
    )
    sim = simulate_prepayment(terms, [], 20_000, at, "reduce_duration")
    assert res.interest_saved == sim["interest_saved"]
    assert res.months_saved == sim["months_saved"]
    assert res.max_penalty == sim["max_penalty"]


def test_amount_is_capped_to_remaining_principal():
    res = run(amount=50_000)
    assert res.amount_applied == 9_000


def test_net_worth_series_covers_horizon_and_ends_on_final_values():
    res = run()
    assert len(res.points) == 19  # échéances 6 à 24
    assert res.points[0].date == date(2025, 6, 1)
    assert res.points[-1].date == date(2026, 12, 1)
    # Au début : prêt −9 000 dans les deux cas ; rembourser → dette 3 000, rien placé ; investir → 6 000 placés
    assert res.points[0].prepay == -3_000
    assert res.points[0].invest == -3_000  # 6 000 placés − 9 000 de dette
    assert res.points[-1].prepay == res.final_prepay
    assert res.points[-1].invest == res.final_invest


def test_break_even_return_cancels_the_difference():
    terms = LoanTerms(principal=200_000, annual_rate_pct=3.6, duration_months=300, start_date=date(2025, 1, 5))
    kwargs = {"amount": 20_000, "at": date(2030, 1, 10), "mode": "reduce_duration", "penalty_pct": 0, "tax_pct": 30}
    res = compare_prepay_or_invest(terms, [], annual_return_pct=5, **kwargs)
    assert res.break_even_return_pct is not None
    at_break_even = compare_prepay_or_invest(terms, [], annual_return_pct=res.break_even_return_pct, **kwargs)
    assert abs(at_break_even.difference) < 20  # rendement arrondi à 0,01 %
    # 3,6 % de taux brut, 30 % d'impôt sur le gain : il faut un rendement brut supérieur à 3,6 %
    assert 3.6 < res.break_even_return_pct < 6


def test_reduce_payment_mode_frees_cash_every_month():
    res = run(mode="reduce_payment", annual_return_pct=0)
    # Capital restant 3 000 sur 18 mois → mensualité 166,67 € au lieu de 500 € : 333,33 € libérés ×18 ≈ 6 000 €
    assert res.months_saved == 0
    assert res.final_prepay == pytest.approx(6_000, abs=0.1)
    assert res.final_invest == 6_000


def test_no_remaining_debt_is_rejected():
    with pytest.raises(ValueError, match="no remaining principal"):
        run(at=date(2030, 1, 1))


def test_prepayment_leaving_a_single_month_still_compares():
    res = run(amount=500, at=date(2026, 11, 15))  # reste 500 € après l'échéance n°23
    assert len(res.points) == 2
    assert res.final_prepay == 500  # l'échéance n°24 de 500 € est libérée
