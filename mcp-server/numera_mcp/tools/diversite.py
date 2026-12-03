"""Outil MCP du scanner de diversification : expositions réelles, paris indépendants, écart au marché."""

from typing import Any

from numera_mcp.api_client import api, handle_response
from numera_mcp.formatting import as_data_tool


def _format_market(data: dict) -> list[str]:
    """Référence de marché, active share par dimension et principaux écarts de secteurs et de pays."""
    market = data.get("market")
    if market is None:
        return ["📏 Référence de marché indisponible : score neutre, pas d'écart au marché.", ""]
    ticker = f" ({market['ticker']})" if market.get("ticker") else ""
    lines = [f"📏 Référence de marché : {market['name']}{ticker} — score = 100 − active share moyenne"]
    for key, label in (("companies", "sociétés"), ("sectors", "secteurs"), ("countries", "pays")):
        dimension = market.get(key) or {}
        if dimension.get("comparable") is False:
            lines.append(f"  • {label.capitalize()} : rien de comparable (données absentes d'un côté)")
            continue
        lines.append(f"  • Active share {label} : {dimension.get('active_share_pct', 0)}% "
                     f"(part comparée {dimension.get('covered_pct', 0)}%)")
    for key in ("sectors", "countries"):
        for row in (market.get(key) or {}).get("rows", [])[:5]:
            bound = "≤ " if row.get("market_pct_is_upper_bound") else ""
            lines.append(f"    {row['name']} : {row['portfolio_pct']}% contre {bound}{row['market_pct']}% "
                         f"({row['gap_pts']:+} pts)")
    return [*lines, ""]


def _format_concentration(data: dict) -> list[str]:
    """Paris indépendants, blocs corrélés, expositions à plusieurs supports et stock picking."""
    lines: list[str] = []
    concentration = data.get("concentration")
    if concentration:
        lines.append(f"🧮 {concentration['effective_bets']} paris indépendants sur "
                     f"{concentration['exposures_count']} lignes")
        for block in concentration.get("blocks", []):
            lines.append(f"  • Bloc corrélé : {' + '.join(block['members'])} — {block['weight_pct']}% "
                         f"(ρ moyen {block['mean_rho']})")
    for exposure in data.get("exposures", []):
        supports = exposure.get("supports", [])
        if len(supports) > 1:
            where = ", ".join(f"{s.get('account_name') or s['ticker']} {s['value_eur']:,.2f} €" for s in supports)
            lines.append(f"  • {exposure['name']} : une seule exposition sur {len(supports)} supports ({where})")
    for pick in data.get("stock_picking", []):
        rho = pick.get("correlation_with_core")
        verdict = " — redondant" if pick.get("redundant") else ""
        lines.append(f"  • {pick['name']} en direct : {pick['indirect_value_eur']:,.2f} € déjà via tes fonds, "
                     f"ρ avec le cœur {rho if rho is not None else 'inconnu'} ({pick['source']}){verdict}")
    coverage = data.get("coverage")
    if coverage:
        lines.append(f"  Couverture : composition {coverage.get('composition_pct', 0)}%, "
                     f"historique de cours {coverage.get('with_prices_pct', 0)}% de la valeur")
    return [*lines, ""] if lines else []


def _format_diversity(data: dict) -> str:
    """Texte du scanner de diversification à partir de la réponse de l'API."""
    lines = [
        f"🎯 Score de diversité : {data.get('score', '—')}/100 — {data.get('score_label', '')}",
        "",
        *_format_market(data),
        *_format_concentration(data),
    ]

    totals = data.get("totals", {})
    lines.append(f"💼 Valeur totale actions/ETF : {totals.get('stocks_eur', 0):,.2f} €")
    lines.append(f"🏦 Épargne : {totals.get('epargne_eur', 0):,.2f} €")
    lines.append(f"💳 Liquidités (courant) : {totals.get('courant_eur', 0):,.2f} €")
    lines.append(f"🔐 Fonds euros : {totals.get('fonds_euros_eur', 0):,.2f} €")
    lines.append(f"🌍 Patrimoine total : {totals.get('wealth_eur', 0):,.2f} €")
    lines.append(f"   ({totals.get('holdings_count', 0)} positions dont {totals.get('etfs_count', 0)} ETF)")
    lines.append("")

    companies = data.get("top_underlying_companies", [])
    if companies:
        lines.append(f"🏢 Top entreprises sous-jacentes ({len(companies)}) :")
        for c in companies[:10]:
            overlap = " 🔁 doublon (plusieurs chemins)" if c.get("has_overlap") else ""
            lines.append(
                f"  • {c['name']} ({c.get('ticker') or '?'}) : "
                f"{c['pct_stocks']}% actions / {c['pct_total_wealth']}% patrimoine{overlap}"
            )
        lines.append("")

    countries = data.get("countries", [])
    if countries:
        lines.append("🌍 Répartition géographique (look-through ETF) :")
        for c in countries[:8]:
            lines.append(
                f"  • {c['name']} : {c['percentage_stocks']}% des actions "
                f"({c['percentage_total_wealth']}% du patrimoine)"
            )
        lines.append("")

    sectors = data.get("sectors", [])
    if sectors:
        lines.append("🏭 Répartition sectorielle (look-through ETF) :")
        for s in sectors[:8]:
            lines.append(
                f"  • {s['name']} : {s['percentage_stocks']}% des actions "
                f"({s['percentage_total_wealth']}% du patrimoine)"
            )
        lines.append("")

    alerts = data.get("alerts", [])
    if alerts:
        lines.append(f"⚠️ {len(alerts)} alerte(s) de diversification :")
        for a in alerts:
            icon = "🔴" if a.get("type") == "danger" else ("🟠" if a.get("type") == "warning" else "🔵")
            lines.append(f"  {icon} {a.get('title', '')}")
            lines.append(f"     {a.get('message', '')}")
    else:
        lines.append("✅ Aucune alerte de diversification.")
    return "\n".join(lines)


def get_diversity_scanner(account_id: int | None = None) -> str:
    """Analyse complète de diversification du portefeuille avec décomposition ETF (look-through).

    ⏱️ Cet outil peut prendre quelques secondes : il récupère les cours live
    et peut créer depuis Yahoo le profil des ETF non encore profilés. La part d'un ETF
    dont la composition n'est pas connue est comptée en « Non renseigné ».

    Retourne :
    - Score de diversité HHI (0-100) : 90+ = excellent, 60-90 = bon, <60 = à améliorer
    - Exposition réelle par entreprise sous-jacente (directe + via ETF look-through)
    - Répartition par pays et secteur (à travers tous les ETF)
    - Alertes : surconcentration, chevauchements (doublons ETF), biais géographique
    - Totaux : valeur actions/ETF, épargne, liquidités, fonds euros (contexte patrimoine complet)

    Args:
        account_id: Filtrer par compte d'investissement (optionnel, défaut = tous)
    """
    try:
        params: dict[str, Any] = {}
        if account_id is not None:
            params["account_id"] = account_id
        resp = api.get("/analytics/diversity-scanner", params=params)
        error = handle_response(resp)
        if error:
            return error
        data = resp.json()

        return _format_diversity(data)
    except Exception as e:
        return f"❌ Erreur : {e}"


TOOLS = [
    get_diversity_scanner,
]


def register(mcp) -> None:
    for tool in TOOLS:
        mcp.tool()(as_data_tool(tool))
