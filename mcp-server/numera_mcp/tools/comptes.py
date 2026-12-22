"""Outils MCP du domaine comptes (comptes, prêts, événements financiers)."""


from numera_mcp.api_client import api, handle_response
from numera_mcp.formatting import as_data_tool, format_table


def list_accounts(type: str | None = None) -> str:
    """Liste tous les comptes bancaires avec leur type, devise et statut.
    Pour connaître les soldes, utilise get_budget_summary ou get_analytics_budget.
    
    Args:
        type: Filtrer par type (ex: courant, epargne, investissement) (optionnel)
    """
    try:
        resp = api.get("/accounts")
        error = handle_response(resp)
        if error:
            return error
        accounts = resp.json()
        if type:
            accounts = [a for a in accounts if a.get("type") == type]
        return f"🏦 {len(accounts)} compte(s) :\n\n" + format_table(accounts)
    except ConnectionError as e:
        return str(e)
    except Exception as e:
        return f"❌ Erreur : {e}"


def list_financial_events(start: str | None = None, end: str | None = None) -> str:
    """Journal des décisions financières (résiliation, hausse d'épargne, changement d'allocation…),
    du plus récent au plus ancien. Sert à expliquer un changement visible sur les courbes.

    Args:
        start: Date de début incluse (AAAA-MM-JJ, optionnel)
        end: Date de fin incluse (AAAA-MM-JJ, optionnel)
    """
    try:
        params = {k: v for k, v in {"start": start, "end": end}.items() if v}
        resp = api.get("/financial-events", params=params)
        error = handle_response(resp)
        if error:
            return error
        events = resp.json()
        if not events:
            return "Aucune décision notée dans le journal."
        simplified = [
            {
                "date": e["date"],
                "decision": e["title"],
                "note": e["note"] or "—",
                "compte": e["account_name"] or "—",
            }
            for e in events
        ]
        return f"📓 {len(simplified)} décision(s) :\n\n" + format_table(simplified)
    except Exception as e:
        return f"❌ Erreur : {e}"


def list_loans() -> str:
    """Crédits en cours : mensualité (hors assurance), capital restant dû (déduit du patrimoine net),
    part remboursée, date de fin, coût total des intérêts et de l'assurance."""
    try:
        resp = api.get("/loans")
        error = handle_response(resp)
        if error:
            return error
        loans = resp.json()
        if not loans:
            return "Aucun crédit enregistré."
        simplified = [
            {
                "id": loan["id"],
                "crédit": loan["name"],
                "type": loan["kind"],
                "taux": f"{loan['annual_rate_pct']} %",
                "mensualité": loan["monthly_payment"],
                "restant_dû": loan["remaining_principal"],
                "remboursé": f"{loan['repaid_pct']} %",
                "fin": loan["end_date"],
                "coût_total": loan["total_cost"],
            }
            for loan in loans
        ]
        return f"🏦 {len(simplified)} crédit(s) :\n\n" + format_table(simplified)
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_loan_schedule(loan_id: int, year: int | None = None) -> str:
    """Tableau d'amortissement d'un crédit (échéance, intérêts, capital, assurance, capital restant dû),
    suivi des sous-totaux par année calculés par le backend.

    Args:
        loan_id: Identifiant du crédit (voir list_loans)
        year: Ne garder que les échéances et le sous-total de cette année (optionnel)
    """
    try:
        resp = api.get(f"/loans/{loan_id}/schedule")
        error = handle_response(resp)
        if error:
            return error
        rows = [r for r in resp.json() if year is None or r["date"].startswith(str(year))]
        if not rows:
            return "Aucune échéance pour cette période."
        years_resp = api.get(f"/loans/{loan_id}/schedule/years")
        error = handle_response(years_resp)
        if error:
            return error
        years = [y for y in years_resp.json() if year is None or y["year"] == year]
        return (
            f"📅 {len(rows)} échéance(s) :\n\n" + format_table(rows)
            + "\n\n🧮 Sous-totaux par année :\n\n" + format_table(years)
        )
    except Exception as e:
        return f"❌ Erreur : {e}"


def compare_prepay_or_invest(
    loan_id: int,
    amount: float,
    annual_return_pct: float = 5.0,
    tax_pct: float | None = None,
    penalty_pct: float = 0.0,
    date: str | None = None,
    mode: str = "reduce_duration",
) -> str:
    """Simulation : rembourser un crédit par anticipation ou investir la même somme. Compare le patrimoine net
    à la fin du crédit dans les deux cas (intérêts économisés, mensualités libérées puis placées, impôt sur la
    plus-value) et donne le rendement d'équilibre. Simulation, pas un conseil financier : rien n'est enregistré,
    toujours restituer les hypothèses avec le résultat.

    Args:
        loan_id: Identifiant du crédit (voir list_loans)
        amount: Capital remboursé par anticipation (€)
        annual_return_pct: Rendement brut annuel du placement (%, défaut 5)
        tax_pct: Impôt sur la plus-value du placement (%, défaut : PFU de l'année en cours)
        penalty_pct: Indemnités de remboursement anticipé (% du capital, défaut 0)
        date: Date du remboursement AAAA-MM-JJ (défaut : aujourd'hui)
        mode: reduce_duration (mensualité conservée) ou reduce_payment (mensualité réduite)
    """
    try:
        params = {
            "amount": amount, "annual_return_pct": annual_return_pct,
            "penalty_pct": penalty_pct, "mode": mode,
        }
        if tax_pct is not None:
            params["tax_pct"] = tax_pct
        if date:
            params["date"] = date
        resp = api.get(f"/loans/{loan_id}/prepay-or-invest", params=params)
        error = handle_response(resp)
        if error:
            return error
        result = resp.json()
        result.pop("points", None)
        return "⚖️ Rembourser ou investir (simulation, pas un conseil financier) :\n\n" + format_table([result.pop("assumptions")]) + "\n\n" + format_table([result])
    except Exception as e:
        return f"❌ Erreur : {e}"


TOOLS = [
    list_accounts,
    list_financial_events,
    list_loans,
    get_loan_schedule,
    compare_prepay_or_invest,
]


def register(mcp) -> None:
    for tool in TOOLS:
        mcp.tool()(as_data_tool(tool))
