"""Reconnaissance d'une échéance attendue dans les opérations de la banque (calcul pur)."""
from datetime import date, timedelta

import pytest

from app.domain.expected import Decision, Expected, Operation, label_key, propose, same_label, within

DUE = date(2026, 12, 15)


def _exp(rule_id=1, name="Matmut", amount=35.0, type_="Sortie", due=DUE, tolerance=0.10, strict=False):
    return Expected(rule_id=rule_id, name=name, type=type_, due=due, amount=amount, tolerance=tolerance, strict=strict)


def _op(op_id=10, label="MATMUT ROUEN 3056551 Prélèvement SEPA", amount=35.0, days=0, type_="Sortie"):
    return Operation(id=op_id, day=DUE + timedelta(days=days), type=type_, amount=amount, labels=(label,))


def _known(label="MATMUT ROUEN 3056551 Prélèvement SEPA", rule_id=1, amount=35.0, accepted=True):
    return Decision(rule_id=rule_id, label_key=label_key(label), amount=amount, accepted=accepted)


def _propose(expected, ops, decisions=(), today=DUE + timedelta(days=5)):
    return [(m.rule_id, m.operation_id, m.sure) for m in propose(expected, ops, list(decisions), today)]


def test_label_key_ignores_numbers_dates_and_months():
    assert (label_key("AXA FRANCE 3048891 PAIE DU MOIS DE NOVEMBRE 2026 I0000163145971")
            == label_key("AXA FRANCE 3099999 PAIE DU MOIS DE DÉCEMBRE 2026 I0000199999999"))
    assert label_key("Virement 66f354a émis 28/11/2026 16:58 CET") == label_key("Virement 01ac77 émis 12/07/2027 09:01 CEST")


def test_same_label_accepts_a_label_cut_shorter():
    assert same_label(label_key("AXA FRANCE IARD PAIE DU MOIS BNPAFRPP"), label_key("AXA FRANCE IARD PAIE DU"))
    assert not same_label("carte", "carte carrefour")  # trop court pour conclure


def test_within_tolerance():
    assert within(38.4, 35.0, 0.10)
    assert not within(39.0, 35.0, 0.10)


def test_known_label_and_close_amount_is_sure():
    assert _propose([_exp()], [_op(amount=36.0)], [_known()]) == [(1, 10, True)]


def test_first_time_is_a_question():
    assert _propose([_exp()], [_op()]) == [(1, 10, False)]


def test_known_label_with_a_new_amount_is_a_question():
    assert _propose([_exp(amount=57.96)], [_op(amount=34.68)], [_known()]) == [(1, 10, False)]


def test_label_confirmed_at_several_amounts_covers_the_range_between_them():
    known = [_known(amount=60.0), _known(amount=72.0)]
    assert _propose([_exp(amount=60.0)], [_op(amount=71.0)], known) == [(1, 10, True)]
    assert _propose([_exp(amount=60.0)], [_op(amount=95.0)], known) == [(1, 10, False)]
    assert _propose([_exp(amount=60.0, strict=True)], [_op(amount=95.0)], known) == []


def test_exact_amount_without_any_common_word_is_a_question():
    assert _propose([_exp(name="Banque", amount=3.9)], [_op(label="COTISATION Accès Jeunes", amount=3.9)]) == [(1, 10, False)]


@pytest.mark.parametrize("op", [
    _op(days=-6), _op(days=8), _op(type_="Entree"),
    _op(label="CARTE CINEMA", amount=36.0, days=5),  # montant voisin, rien en commun, loin de la date
    _op(label="MATMUT", amount=400.0),  # sans rapport avec le montant attendu
])
def test_unrelated_operations_are_ignored(op):
    assert _propose([_exp()], [op]) == []


def test_unknown_label_waits_for_the_due_date():
    assert _propose([_exp()], [_op(days=-3)], today=DUE - timedelta(days=2)) == []
    assert _propose([_exp()], [_op(days=-3)], [_known()], today=DUE - timedelta(days=2)) == [(1, 10, True)]


def test_refusal_only_blocks_close_amounts():
    """Le 13e mois porte le même libellé que la paie : le refuser n'empêche pas de reconnaître le salaire."""
    label = "AXA FRANCE PAIE DU MOIS"
    salary = _exp(name="Salaire", amount=1420.0, type_="Entree", tolerance=0.20, strict=True)
    refused = _known(label, amount=90.25, accepted=False)
    ops = [_op(10, label, 90.25, type_="Entree"), _op(11, label, 1424.23, type_="Entree")]
    assert _propose([salary], ops, [refused]) == [(1, 11, False)]
    assert _propose([salary], ops, [refused, _known(label, amount=1424.23)]) == [(1, 11, True)]


def test_strict_expectation_never_asks_about_a_distant_amount():
    label = "AXA FRANCE PAIE DU MOIS"
    salary = _exp(name="Salaire", amount=1420.0, type_="Entree", tolerance=0.20, strict=True)
    assert _propose([salary], [_op(10, label, 900.0, type_="Entree")], [_known(label)]) == []


def test_two_transfers_of_the_same_amount_are_not_swapped():
    expected = [_exp(1, "Alimentation CTO", 50.0), _exp(2, "Alimentation CoinBase", 50.0)]
    ops = [_op(10, "Virement automatique 11 Coinbase Ireland Limited", 50.0),
           _op(11, "Virement automatique 12 Hugo ECH Alimentation CTO", 50.0)]
    assert sorted(_propose(expected, ops)) == [(1, 11, False), (2, 10, False)]


def test_two_equally_good_operations_are_a_question():
    assert _propose([_exp()], [_op(10), _op(11, days=1)], [_known()]) == [(1, 10, False)]


def test_an_operation_serves_only_one_expectation():
    assert len(_propose([_exp(1), _exp(2)], [_op()])) == 1
