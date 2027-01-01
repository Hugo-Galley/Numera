"""Liste des règles de classement : plusieurs textes et remboursement lisibles."""


def test_rules_show_every_text_and_the_reimbursement_flag(api_routes):
    from numera_mcp.tools import classement

    base = {"category_id": None, "direction": None, "transaction_type": None, "priority": 0}
    api_routes.routes["/categorization-rules/"] = [
        {"id": 1, "patterns": ["MARIE DUPONT", "Dupont Marie"], "is_reimbursement": True, "merchant_name": "Maman", **base},
        {"id": 2, "patterns": ["KFC"], "is_reimbursement": False, "merchant_name": None, **base, "category_id": 3}]
    rows = classement.list_categorization_rules().splitlines()
    assert [c.strip() for c in rows[-2].split("|")][:5] == ["1", "MARIE DUPONT · Dupont Marie", "oui", "—", "Maman"]
    assert [c.strip() for c in rows[-1].split("|")][:5] == ["2", "KFC", "—", "3", "—"]
