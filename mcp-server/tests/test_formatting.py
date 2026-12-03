"""Mise en forme des réponses (`formatting.py`), erreurs d'API (`handle_response`) et mois budgétaire par défaut."""
import os

os.environ.setdefault("MCP_API_TOKEN", "nmr_test")

from datetime import date

import httpx

# Imports de `numera_mcp` dans chaque test : `test_http` fixe le transport avant le premier import.


def test_format_table_aligns_columns_on_the_longest_value():
    from numera_mcp.formatting import format_table

    table = format_table([{"id": 1, "nom": "Courant"}, {"id": 12, "nom": "Livret A"}])

    assert table.splitlines() == [
        "id | nom     ",
        "---+---------",
        "1  | Courant ",
        "12 | Livret A",
    ]


def test_format_table_truncates_long_values_and_fills_missing_keys():
    from numera_mcp.formatting import format_table

    table = format_table([{"a": "x" * 60, "b": 1}, {"a": "court"}], max_col_width=10)
    lines = table.splitlines()

    assert lines[2].startswith("xxxxxxxxxx |")  # coupé à 10 caractères
    assert lines[3] == "court      |  "  # clé absente : cellule vide


def test_format_table_without_rows():
    from numera_mcp.formatting import format_table

    assert format_table([]) == "Aucun résultat."


def test_serialize_keeps_accents_and_stringifies_dates():
    from numera_mcp.formatting import serialize

    text = serialize({"libellé": "Épargne", "date": date(2026, 6, 15)})

    assert '"libellé": "Épargne"' in text
    assert '"date": "2026-06-15"' in text


def test_handle_response_is_empty_on_success():
    from numera_mcp.api_client import handle_response

    assert handle_response(httpx.Response(200, json=[])) == ""


def test_handle_response_returns_detail_of_json_error():
    from numera_mcp.api_client import handle_response

    assert handle_response(httpx.Response(422, json={"detail": "Mois invalide"})) == "❌ Erreur API (422) : Mois invalide"


def test_handle_response_falls_back_to_raw_body():
    from numera_mcp.api_client import handle_response

    assert handle_response(httpx.Response(502, text="Bad Gateway")) == "❌ Erreur API (502) : Bad Gateway"


def test_current_budget_month_reads_the_api(api_routes):
    from numera_mcp.budget_period import current_budget_month

    api_routes.routes["/analytics/budget-period"] = {"current": {"year": 2026, "month": 5}}

    assert current_budget_month() == (2026, 5)


def test_current_budget_month_falls_back_to_calendar_month(api_routes):
    from numera_mcp.budget_period import current_budget_month

    today = date.today()
    assert current_budget_month() == (today.year, today.month)  # /analytics/budget-period répond 404
