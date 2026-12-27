"""Outils MCP analytics : projections, historique des KPI, flux d'argent et patrimoine."""

from numera_mcp.api_client import api, handle_response
from numera_mcp.budget_period import month_params
from numera_mcp.formatting import as_data_tool, serialize


def get_kpi_history(months: int = 6) -> str:
    """Historique des KPIs financiers sur N mois (revenus, dépenses, épargne, etc.).

    Args:
        months: Nombre de mois d'historique (défaut 6)
    """
    try:
        resp = api.get("/analytics/kpi-history", params={"months_count": max(1, min(months, 24))})
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"📈 Historique KPI ({months} mois) :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_cashflow_projection(months: int = 3) -> str:
    """Projection de trésorerie sur les prochains mois.

    Args:
        months: Nombre de mois de projection (1 à 12, défaut 3)
    """
    try:
        resp = api.get("/analytics/cashflow-projection", params={"days": round(max(1, min(months, 12)) * 365 / 12)})
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"🔮 Projection trésorerie :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_wealth_forecast(
    years: int = 10,
    extra_monthly: float = 0.0,
    monthly_savings: float | None = None,
    investment_return_pct: float | None = None,
    savings_return_pct: float | None = None,
) -> str:
    """Prévision simple du patrimoine : patrimoine actuel + épargne mensuelle moyenne des 12 derniers mois,
    rendement des investissements = XIRR constaté. Compare le rythme actuel à un effort d'épargne supplémentaire.

    Args:
        years: Horizon en années (défaut 10)
        extra_monthly: Épargne mensuelle supplémentaire hypothétique en € (défaut 0)
        monthly_savings: Remplace l'épargne mensuelle moyenne calculée (optionnel)
        investment_return_pct: Remplace le rendement constaté (XIRR) des comptes d'investissement (optionnel)
        savings_return_pct: Rendement annuel des autres comptes, 0 par défaut (optionnel)
    """
    try:
        params: dict = {"years": years, "extra_monthly": extra_monthly}
        if monthly_savings is not None:
            params["monthly_savings"] = monthly_savings
        if investment_return_pct is not None:
            params["investment_return_pct"] = investment_return_pct
        if savings_return_pct is not None:
            params["savings_return_pct"] = savings_return_pct
        resp = api.get("/analytics/wealth-forecast", params=params)
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"🔭 Prévision de patrimoine ({years} ans) :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_fire_projection(
    withdrawal_rate_pct: float = 4.0,
    inflation_pct: float = 2.0,
    return_pct: float | None = None,
    monthly_savings: float | None = None,
    annual_expenses: float | None = None,
) -> str:
    """Indépendance financière : patrimoine cible = dépenses annuelles ÷ taux de retrait, années pour l'atteindre
    au rythme d'épargne réel (en euros d'aujourd'hui), et scénarios (+100/+250/+500 €/mois, dépenses −10 %).

    Args:
        withdrawal_rate_pct: Taux de retrait annuel (défaut 4, règle des 4 %)
        inflation_pct: Inflation annuelle retranchée du rendement (défaut 2)
        return_pct: Remplace le rendement nominal constaté (optionnel)
        monthly_savings: Remplace l'épargne mensuelle moyenne (optionnel)
        annual_expenses: Remplace les dépenses annuelles réelles (optionnel)
    """
    try:
        params: dict = {"withdrawal_rate_pct": withdrawal_rate_pct, "inflation_pct": inflation_pct}
        if return_pct is not None:
            params["return_pct"] = return_pct
        if monthly_savings is not None:
            params["monthly_savings"] = monthly_savings
        if annual_expenses is not None:
            params["annual_expenses"] = annual_expenses
        resp = api.get("/analytics/fire", params=params)
        error = handle_response(resp)
        if error:
            return error
        return f"🔥 Indépendance financière :\n\n{serialize(resp.json())}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_money_flow(
    month: int | None = None,
    year: int | None = None,
    account_id: int | None = None,
) -> str:
    """Flux d'argent détaillé : d'où vient l'argent et où il va.

    `savings` = mis de côté sur les livrets, `investments` = investi (comptes titres, assurance-vie), `remainder` = resté sur le
    compte courant ; négatif, l'argent en est revenu ou manque. `other_accounts` (vue d'un compte courant) : virements nets vers
    d'autres comptes. `investments` peut différer de `investissements_du_mois` de get_budget_summary.

    Args:
        month: Mois (1-12, défaut : mois budgétaire en cours)
        year: Année (défaut : année du mois en cours)
        account_id: Filtrer par compte (optionnel)
    """
    try:
        resp = api.get("/analytics/money-flow", params=month_params(month, year, account_id))
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"💸 Flux d'argent :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_patrimoine_allocation() -> str:
    """Répartition complète du patrimoine global : courant, épargne, investissements, assurance-vie.

    Vue macro de tous les comptes actifs avec leur valeur actuelle, type et part du patrimoine,
    plus les sous-totaux calculés par type (`by_type`) et par établissement (`by_institution`).
    Complément idéal à get_diversity_scanner pour avoir une vue d'ensemble.
    """
    try:
        resp = api.get("/analytics/patrimoine-allocation")
        error = handle_response(resp)
        if error:
            return error
        return f"🏛️ Allocation du patrimoine :\n\n{serialize(resp.json())}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def compare_buy_or_rent(
    price: float,
    down_payment: float,
    monthly_rent: float,
    loan_rate_pct: float = 3.5,
    loan_years: int = 20,
    horizon_years: int = 20,
    notary_pct: float = 7.5,
    property_tax_yearly: float = 1000.0,
    charges_monthly: float = 100.0,
    maintenance_pct: float = 1.0,
    price_growth_pct: float = 2.0,
    rent_growth_pct: float = 2.0,
    return_pct: float = 4.0,
    tax_pct: float | None = None,
    selling_cost_pct: float = 5.0,
) -> str:
    """Simulation : acheter ou louer. Compare le patrimoine net après N années (bien moins dette, frais de vente
    déduits, contre capital placé par le locataire, net d'impôt) et donne l'année de bascule. Simulation, pas un
    conseil financier : rien n'est enregistré, toujours restituer les hypothèses avec le résultat.

    Args:
        price: Prix du bien (€)
        down_payment: Apport (€)
        monthly_rent: Loyer actuel du logement comparable (€/mois)
        loan_rate_pct: Taux du prêt (%, défaut 3.5)
        loan_years: Durée du prêt (années, défaut 20)
        horizon_years: Horizon de comparaison (années, défaut 20)
        notary_pct: Frais de notaire (% du prix, défaut 7.5)
        property_tax_yearly: Taxe foncière (€/an, défaut 1000)
        charges_monthly: Charges de copropriété (€/mois, défaut 100)
        maintenance_pct: Entretien (% du prix par an, défaut 1)
        price_growth_pct: Hausse annuelle du prix du bien (%, défaut 2)
        rent_growth_pct: Hausse annuelle du loyer (%, défaut 2)
        return_pct: Rendement brut annuel du capital placé par le locataire (%, défaut 4)
        tax_pct: Impôt sur la plus-value du placement (%, défaut : PFU de l'année en cours)
        selling_cost_pct: Frais de vente du bien (%, défaut 5)
    """
    try:
        params = {
            "price": price, "down_payment": down_payment, "monthly_rent": monthly_rent,
            "loan_rate_pct": loan_rate_pct, "loan_years": loan_years, "horizon_years": horizon_years,
            "notary_pct": notary_pct, "property_tax_yearly": property_tax_yearly, "charges_monthly": charges_monthly,
            "maintenance_pct": maintenance_pct, "price_growth_pct": price_growth_pct,
            "rent_growth_pct": rent_growth_pct, "return_pct": return_pct,
            "selling_cost_pct": selling_cost_pct,
        }
        if tax_pct is not None:
            params["tax_pct"] = tax_pct
        resp = api.get("/analytics/buy-or-rent", params=params)
        error = handle_response(resp)
        if error:
            return error
        return f"🏠 Acheter ou louer (simulation, pas un conseil financier) :\n\n{serialize(resp.json())}"
    except Exception as e:
        return f"❌ Erreur : {e}"


TOOLS = [
    get_kpi_history,
    get_cashflow_projection,
    get_wealth_forecast,
    get_fire_projection,
    compare_buy_or_rent,
    get_money_flow,
    get_patrimoine_allocation,
]


def register(mcp) -> None:
    for tool in TOOLS:
        mcp.tool()(as_data_tool(tool))
