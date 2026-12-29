"""Outils MCP du domaine analytics (budget, KPI, projections, flux, patrimoine)."""

from datetime import datetime
from typing import Any

from numera_mcp.api_client import api, handle_response
from numera_mcp.budget_period import current_budget_month, month_params
from numera_mcp.formatting import as_data_tool, serialize


def get_budget_summary(month: int | None = None, year: int | None = None, account_id: int | None = None) -> str:
    """Résumé budget complet : revenus, dépenses par catégorie, soldes des comptes.

    Args:
        month: Mois (1-12, optionnel, défaut: mois budgétaire en cours)
        year: Année (optionnel, défaut: année du mois en cours)
        account_id: Filtrer par compte (optionnel)
    """
    try:
        # Sans mois ni année, l'API renvoie le cumul depuis le début : on demande le mois en cours
        if month is None and year is None:
            year, month = current_budget_month()
        params: dict[str, Any] = {}
        if month is not None:
            params["month"] = month
        if year is not None:
            params["year"] = year
        if account_id is not None:
            params["account_id"] = account_id

        resp = api.get("/analytics/budget", params=params)
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"📊 Résumé budget :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_expenses_by_category(
    month: int | None = None,
    year: int | None = None,
    account_id: int | None = None,
) -> str:
    """Répartition des dépenses par catégorie.

    Args:
        month: Mois (1-12, défaut : mois budgétaire en cours)
        year: Année (défaut : année du mois en cours)
        account_id: Filtrer par compte (optionnel)
    """
    try:
        resp = api.get("/analytics/expenses-by-category", params=month_params(month, year, account_id))
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"💸 Dépenses par catégorie :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_top_merchants(
    month: int | None = None,
    year: int | None = None,
    account_id: int | None = None,
    limit: int = 10,
) -> str:
    """Top marchands par montant dépensé.

    Args:
        month: Mois (1-12, défaut : mois budgétaire en cours)
        year: Année (défaut : année du mois en cours)
        account_id: Filtrer par compte (optionnel)
        limit: Nombre de marchands (défaut 10)
    """
    try:
        resp = api.get("/analytics/top-merchants", params={"limit": min(limit, 50), **month_params(month, year, account_id)})
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"🏪 Top marchands :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_subscriptions() -> str:
    """Abonnements et charges récurrentes : confirmés (comptés dans les totaux) et repérés mais pas encore confirmés.

    `status = potential` : dépense récurrente repérée, jamais dans les totaux ; `detected` donne son rythme, son nombre
    de paiements et son compte. Seul l'utilisateur la confirme, dans l'application.

    Chaque ligne indique si la charge est essentielle (`is_essential`, `is_essential_source` : auto = déduit
    de la catégorie, manual = choix de l'utilisateur) ; `totals_by_essential` donne les totaux essentiels / non essentiels.
    """
    try:
        resp = api.get("/analytics/subscriptions")
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"📋 Analyse des abonnements :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_reste_a_vivre() -> str:
    """Reste à vivre mensuel : revenus récurrents − charges récurrentes (hors épargne, investissement et virements internes).

    Deux variantes : `reste_a_vivre_essentiel` (déduit seulement les charges essentielles) et
    `reste_a_vivre_total` (déduit toutes les charges) ; `charges_non_essentielles` = ce qui pourrait être coupé.
    """
    try:
        resp = api.get("/analytics/reste-a-vivre")
        error = handle_response(resp)
        if error:
            return error
        return f"💶 Reste à vivre (par mois) :\n\n{serialize(resp.json())}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_budget_alerts(month: int | None = None, year: int | None = None) -> str:
    """Alertes budgétaires : catégories proches ou dépassant les limites.

    Args:
        month: Mois (1-12, défaut : mois budgétaire en cours)
        year: Année (défaut : année du mois en cours)
    """
    try:
        current_year, current_month = current_budget_month()
        params = {"month": month or current_month, "year": year or current_year}
        resp = api.get("/analytics/budget-alerts", params=params)
        error = handle_response(resp)
        if error:
            return error
        alerts = resp.json()
        if not alerts:
            return "✅ Aucune alerte budgétaire ! Tout est sous contrôle."

        lines = ["⚠️ Alertes budgétaires :\n"]
        for alert in alerts:
            name = alert.get("category_name", "?")
            monthly_ratio = alert.get("monthly_ratio")
            monthly_spent = alert.get("monthly_spent", 0)
            monthly_limit = alert.get("monthly_limit")

            if monthly_ratio and monthly_ratio >= 1.0:
                lines.append(f"  🔴 {name} : {monthly_spent:.2f}€ / {monthly_limit:.2f}€ ({monthly_ratio*100:.0f}%)")
            elif monthly_ratio and monthly_ratio >= 0.8:
                lines.append(f"  🟠 {name} : {monthly_spent:.2f}€ / {monthly_limit:.2f}€ ({monthly_ratio*100:.0f}%)")
            else:
                lines.append(f"  🟢 {name} : {monthly_spent:.2f}€ / {monthly_limit:.2f}€")

        return "\n".join(lines)
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_insights(month: int | None = None, year: int | None = None) -> str:
    """Insights intelligents : score de santé financière, tendances, recommandations.

    Args:
        month: Mois (1-12, défaut : mois budgétaire en cours)
        year: Année (défaut : année du mois en cours)
    """
    try:
        current_year, current_month = current_budget_month()
        params = {"month": month or current_month, "year": year or current_year}
        resp = api.get("/analytics/insights", params=params)
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"🧠 Insights financiers :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_monthly_report(month: int | None = None, year: int | None = None) -> str:
    """Rapport mensuel complet avec comparaison au mois précédent.

    Args:
        month: Mois (1-12, optionnel, défaut: mois budgétaire en cours)
        year: Année (optionnel, défaut: année du mois en cours)
    """
    try:
        # L'API exige mois et année
        current_year, current_month = current_budget_month()
        params: dict[str, Any] = {"month": month or current_month, "year": year or current_year}

        resp = api.get("/analytics/monthly-report", params=params)
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"📊 Rapport mensuel :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_category_spending(year: int | None = None) -> str:
    """Dépenses réelles de chaque catégorie : montant de chaque mois d'une année, total et moyenne mensuelle
    (mois terminés), plus le total de chaque année suivie. Hors épargne et investissements.

    Args:
        year: Année détaillée mois par mois (par défaut, l'année en cours, ou la précédente en janvier)
    """
    try:
        resp = api.get("/analytics/category-spending", params={"year": year} if year is not None else {})
        error = handle_response(resp)
        if error:
            return error
        return f"🗂️ Dépenses par catégorie :\n\n{serialize(resp.json())}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_merchant_spending(search: str = "", year: int | None = None, include_subscriptions: bool = True) -> str:
    """Dépenses réelles par marchand, du plus dépensier au moins dépensier : montant de chaque mois d'une année,
    total de chaque année et cumul. Avec une recherche : nombre d'achats, panier moyen, premier et dernier achat.

    Args:
        search: Marchand cherché (« mcdo »), sans tenir compte des accents, espaces ni majuscules ; vide = tous
        year: Année détaillée mois par mois (par défaut, l'année en cours, ou la précédente en janvier)
        include_subscriptions: False pour écarter les paiements d'abonnement et de charges fixes
    """
    try:
        params: dict = {"subscriptions": include_subscriptions}
        if search:
            params["search"] = search
        if year is not None:
            params["year"] = year
        resp = api.get("/analytics/merchant-spending", params=params)
        error = handle_response(resp)
        if error:
            return error
        return f"🏪 Dépenses par marchand :\n\n{serialize(resp.json())}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_month_comparison(month_a: int, year_a: int, month_b: int, year_b: int) -> str:
    """Compare deux mois choisis librement (A face à B) : revenus, dépenses réelles, épargne réalisée,
    écart A − B et variation en % de B (null sans montant en B), puis dépenses par catégorie triées
    par écart décroissant. Mêmes chiffres que la page Comparaison.

    Args:
        month_a: Mois de la période A (1-12)
        year_a: Année de la période A
        month_b: Mois de la période B, la référence (1-12)
        year_b: Année de la période B
    """
    try:
        params = {"month_a": month_a, "year_a": year_a, "month_b": month_b, "year_b": year_b}
        resp = api.get("/analytics/month-comparison", params=params)
        error = handle_response(resp)
        if error:
            return error
        return f"⚖️ Comparaison {month_a}/{year_a} face à {month_b}/{year_b} :\n\n{serialize(resp.json())}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_budget_period(month: int | None = None, year: int | None = None) -> str:
    """Découpage des mois : mode (mois de paie ou mois civil), mois en cours et fenêtre de dates.

    En mode « salary », chaque salaire reçu ouvre un mois qui porte le nom du mois qu'il finance
    (salaire du 25 août = septembre) ; tous les outils mensuels lisent ce découpage.

    Args:
        month: Mois (1-12, défaut : mois en cours)
        year: Année (défaut : année du mois en cours)
    """
    try:
        params = {k: v for k, v in {"month": month, "year": year}.items() if v is not None}
        resp = api.get("/analytics/budget-period", params=params)
        error = handle_response(resp)
        if error:
            return error
        return f"🗓️ Découpage des mois :\n\n{serialize(resp.json())}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_resilience(month: int | None = None, year: int | None = None) -> str:
    """Mois d'autonomie : épargne liquide ÷ dépenses réelles moyennes des 6 derniers mois complets.

    Args:
        month: Mois de référence (1-12, défaut : mois en cours)
        year: Année de référence (défaut : année en cours)
    """
    try:
        current_year, current_month = current_budget_month()
        params = {"month": month or current_month, "year": year or current_year}
        resp = api.get("/analytics/resilience", params=params)
        error = handle_response(resp)
        if error:
            return error
        return f"🛟 Résilience :\n\n{serialize(resp.json())}"
    except Exception as e:
        return f"❌ Erreur : {e}"


def get_wrapped(year: int | None = None) -> str:
    """Bilan annuel : revenus, dépenses réelles, taux d'épargne, plus gros postes et marchands,
    plus grosse dépense, évolution du patrimoine, abonnements nouveaux/arrêtés, comparaison à N-1.

    L'année en cours est arrêtée au mois courant et comparée à la même période de N-1.

    Args:
        year: Année (optionnel, défaut: année en cours)
    """
    try:
        resp = api.get("/analytics/wrapped", params={"year": year if year is not None else datetime.now().year})
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()
        return f"🎁 Bilan annuel :\n\n{serialize(data)}"
    except Exception as e:
        return f"❌ Erreur : {e}"


TOOLS = [
    get_budget_summary,
    get_expenses_by_category,
    get_top_merchants,
    get_subscriptions,
    get_reste_a_vivre,
    get_budget_alerts,
    get_insights,
    get_monthly_report,
    get_category_spending,
    get_merchant_spending,
    get_month_comparison,
    get_budget_period,
    get_resilience,
    get_wrapped,
]


def register(mcp) -> None:
    for tool in TOOLS:
        mcp.tool()(as_data_tool(tool))
