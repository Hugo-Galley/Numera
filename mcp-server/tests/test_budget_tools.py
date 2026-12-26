"""Outils budget, revue de mois et comptes : paramètres transmis à l'API et tableau rendu au LLM."""
import os

os.environ.setdefault("MCP_API_TOKEN", "nmr_test")

import json

import pytest

TX = {"id": 7, "date": "2026-06-10T12:30:00", "type": "Sortie", "merchant": "Carrefour", "amount": 42.5,
      "currency": "EUR", "category": {"id": 3, "name": "Courses"}, "note": None, "running_balance": 957.5}


@pytest.fixture()
def budget():
    from numera_mcp.tools import budget as module
    return module


@pytest.fixture()
def revue():
    from numera_mcp.tools import budget_revue as module
    return module


@pytest.fixture()
def comptes():
    from numera_mcp.tools import comptes as module
    return module


def test_list_transactions_forwards_only_given_filters_and_caps_the_limit(api_routes, budget):
    api_routes.routes["/transactions"] = [TX]

    text = budget.list_transactions(account_id=2, merchant="carre", is_transfer=False, limit=500)

    assert api_routes.seen == [("/transactions", {"limit": "200", "account_id": "2", "merchant": "carre",
                                                   "is_transfer": "false"})]
    assert text.startswith("📊 1 transaction(s) :")
    row = text.splitlines()[4]
    for cell in ("2026-06-10", "Carrefour", "42.5", "Courses", "957.5"):
        assert cell in row
    assert "12:30" not in row  # date seule


def test_list_transactions_without_category_shows_a_dash(api_routes, budget):
    api_routes.routes["/transactions"] = [{**TX, "category": None}]

    assert "| —" in budget.list_transactions()


def test_get_transaction_finds_the_row_or_says_it_is_missing(api_routes, budget):
    api_routes.routes["/transactions"] = [TX]

    assert json.loads(budget.get_transaction(7))["merchant"] == "Carrefour"
    assert budget.get_transaction(8) == "❌ Transaction #8 introuvable."


def test_search_transactions_caps_limit_at_100(api_routes, budget):
    api_routes.routes["/transactions"] = [TX]

    text = budget.search_transactions("carre", limit=1000)

    assert api_routes.seen == [("/transactions", {"search": "carre", "limit": "100"})]
    assert text.startswith("🔍 1 résultat(s) pour 'carre' :")


def test_list_merchants_is_a_bullet_list(api_routes, budget):
    api_routes.routes["/transactions/merchants"] = ["Carrefour", "SNCF"]

    assert budget.list_merchants() == "🏪 2 marchand(s) :\n  • Carrefour\n  • SNCF"


def test_list_recurring_transactions(api_routes, budget):
    api_routes.routes["/recurring-transactions/"] = [
        {"id": 1, "name": "Netflix", "type": "Sortie", "amount": 13.49, "frequency": "monthly", "is_active": True,
         "category": None, "day_of_month": 5},
    ]

    text = budget.list_recurring_transactions()

    assert text.startswith("🔄 1 récurrence(s)")
    assert "Netflix" in text and "monthly" in text and "True" in text


def test_expected_recurrences_lists_the_three_groups(api_routes, budget):
    api_routes.routes["/recurring-transactions/expected"] = {
        "tracked_recurring_ids": [1], "questions": [{"recurring_name": "Matmut", "amount": 34.68}], "missing": [],
        "recognized": [{"recurring_name": "Netflix", "amount": 13.49}]}

    text = budget.get_expected_recurrences()

    assert "À confirmer (1)" in text and "Non reçues (0)" in text and "Reconnues (1)" in text
    assert "Matmut" in text and "Netflix" in text


def test_month_review_defaults_to_previous_budget_month_across_january(api_routes, revue):
    api_routes.routes["/analytics/budget-period"] = {"current": {"year": 2026, "month": 1}}
    api_routes.routes["/month-review"] = {"closed": False}

    revue.get_month_review()

    assert api_routes.seen[-1] == ("/month-review", {"month": "12", "year": "2025"})


def test_work_time_without_salary_is_explained(api_routes, revue):
    api_routes.routes["/salary/work-time"] = {"configured": False}

    assert revue.get_work_time().startswith("ℹ️ Aucun salaire configuré")


def test_work_time_table(api_routes, revue):
    api_routes.routes["/salary/work-time"] = {"configured": True, "net_salary": 2180.0, "work_days_per_year": 218,
                                              "work_hours_per_day": 7.0, "hours_per_month": 127.2,
                                              "hourly_rate": 17.14}

    text = revue.get_work_time()

    assert "taux_horaire_EUR" in text and "17.14" in text


def test_transfer_rules_name_the_accounts(api_routes, revue):
    api_routes.routes["/transfer-rules"] = [
        {"id": 1, "source_account_id": 1, "dest_account_id": 9, "pattern": None, "amount": None,
         "amount_tolerance_pct": 5, "day_tolerance": 3, "is_active": False},
    ]
    api_routes.routes["/accounts"] = [{"id": 1, "name": "Courant"}]

    row = revue.list_transfer_rules().splitlines()[4]

    assert "Courant" in row  # compte connu : son nom
    assert "| 9 " in row  # compte inconnu : son identifiant
    assert "non" in row


def test_reimbursement_claims_forward_filters_and_show_remaining_total(api_routes, revue):
    api_routes.routes["/reimbursements/claims"] = [
        {"id": 1, "expense": {"date": "2026-06-01T00:00:00", "label": "Resto"}, "debtor": "Léa",
         "expected_amount": 30.0, "received": 10.0, "remaining": 20.0, "currency": "EUR"},
        {"id": 2, "expense": {"date": "2026-06-03T00:00:00", "label": "Ciné"}, "debtor": "Léa",
         "expected_amount": 12.0, "received": 0.0, "remaining": 12.0, "currency": "USD"},
    ]
    api_routes.routes["/reimbursements/summary"] = {
        "total_due": [{"currency": "EUR", "amount": 90.0}, {"currency": "USD", "amount": 12.0}],
        "debtors": [
            {"debtor": "Paul", "claims": 1, "due": [{"currency": "EUR", "amount": 70.0}]},
            {"debtor": "Léa", "claims": 2, "due": [{"currency": "EUR", "amount": 20.0}, {"currency": "USD", "amount": 12.0}]},
        ],
    }

    text = revue.list_reimbursement_claims(debtor=" léa")

    assert api_routes.seen[0] == ("/reimbursements/claims", {"status": "open", "debtor": " léa"})
    # Totaux du backend, un par devise : 20 € et 12 $ ne font jamais 32
    assert text.startswith("💸 2 créance(s), 20.0 EUR + 12.0 USD restant dû")
    assert "USD" in text.splitlines()[-1]
    assert revue.list_reimbursement_claims().startswith("💸 2 créance(s), 90.0 EUR + 12.0 USD restant dû")


def test_settled_claims_have_no_remaining_total(api_routes, revue):
    api_routes.routes["/reimbursements/claims"] = [
        {"id": 1, "expense": {"date": "2026-06-01T00:00:00", "label": "Resto"}, "debtor": "Léa",
         "expected_amount": 30.0, "received": 30.0, "remaining": 0.0, "currency": "EUR"},
    ]

    text = revue.list_reimbursement_claims(status="settled")

    assert text.startswith("💸 1 créance(s) :")
    assert [path for path, _ in api_routes.seen] == ["/reimbursements/claims"]


def test_empty_lists_have_a_sentence(api_routes, revue, comptes):
    api_routes.routes.update({"/reimbursements/claims": [], "/reimbursements/summary": {"total_due": [], "debtors": []},
                              "/loans": [], "/financial-events": []})

    assert revue.list_reimbursement_claims().endswith("Aucune créance.")
    assert comptes.list_loans() == "Aucun crédit enregistré."
    assert comptes.list_financial_events() == "Aucune décision notée dans le journal."


def test_list_accounts_filters_by_type(api_routes, comptes):
    api_routes.routes["/accounts"] = [{"id": 1, "name": "Courant", "type": "courant"},
                                      {"id": 2, "name": "PEA", "type": "investissement"}]

    text = comptes.list_accounts(type="investissement")

    assert text.startswith("🏦 1 compte(s)")
    assert "PEA" in text and "Courant" not in text


def test_financial_events_forward_dates_and_fill_blanks(api_routes, comptes):
    api_routes.routes["/financial-events"] = [
        {"date": "2026-06-01", "title": "Résiliation salle", "note": None, "account_name": None},
    ]

    text = comptes.list_financial_events(start="2026-01-01")

    assert api_routes.seen == [("/financial-events", {"start": "2026-01-01"})]
    assert "Résiliation salle" in text and "| —" in text


def test_loans_table(api_routes, comptes):
    api_routes.routes["/loans"] = [{"id": 3, "name": "Prêt immo", "kind": "immobilier", "annual_rate_pct": 3.6,
                                    "monthly_payment": 1012.01, "remaining_principal": 190000.0, "repaid_pct": 5.0,
                                    "end_date": "2050-01-01", "total_cost": 110000.0}]

    text = comptes.list_loans()

    assert "3.6 %" in text and "5.0 %" in text and "1012.01" in text


def test_loan_schedule_filters_by_year(api_routes, comptes):
    api_routes.routes["/loans/3/schedule"] = [{"date": "2026-12-01", "interest": 10.0},
                                              {"date": "2027-01-01", "interest": 9.0}]
    api_routes.routes["/loans/3/schedule/years"] = [{"year": 2026, "interest": 10.0}, {"year": 2027, "interest": 9.0}]

    assert comptes.get_loan_schedule(3, year=2027).startswith("📅 1 échéance(s)")
    assert comptes.get_loan_schedule(3, year=2030) == "Aucune échéance pour cette période."


def test_compare_buy_or_rent_renders_assumptions_and_disclaimer(api_routes):
    from numera_mcp.tools import projections

    api_routes.routes["/analytics/buy-or-rent"] = {"assumptions": {"price": 250000}, "winner": "buy", "points": []}

    text = projections.compare_buy_or_rent(250000, 50000, 900)

    assert api_routes.seen[-1][0] == "/analytics/buy-or-rent" and api_routes.seen[-1][1]["monthly_rent"] == "900"
    assert "pas un conseil financier" in text and "250000" in text


def test_compare_prepay_or_invest_renders_assumptions_and_result(api_routes, comptes):
    api_routes.routes["/loans/3/prepay-or-invest"] = {
        "assumptions": {"amount": 10000, "annual_return_pct": 5, "tax_pct": 30}, "winner": "invest", "difference": 500.0,
        "points": [{"date": "2030-01-01", "prepay": 1, "invest": 2}],
    }

    text = comptes.compare_prepay_or_invest(3, 10000, annual_return_pct=5)

    assert api_routes.seen[-1][0] == "/loans/3/prepay-or-invest"
    assert api_routes.seen[-1][1]["amount"] == "10000"
    assert "tax_pct" not in api_routes.seen[-1][1]  # sans saisie, le backend applique le PFU de l'année
    assert "pas un conseil financier" in text and "annual_return_pct" in text and "invest" in text
    assert "2030-01-01" not in text
