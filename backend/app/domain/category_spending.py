"""Tableau des dépenses par catégorie (ou par marchand) : mois d'une année et total de chaque année (calcul pur)."""
from collections.abc import Iterable, Mapping
from typing import Any

MONTHS = range(1, 13)


def _finished_months(first: str, year: int, current: tuple[int, int]) -> list[str]:
    """Mois terminés de l'année, à partir du premier mois suivi : la base d'une moyenne mensuelle juste."""
    current_key = f"{current[0]:04d}-{current[1]:02d}"
    return [key for key in (f"{year:04d}-{m:02d}" for m in MONTHS) if first <= key < current_key]


def default_year(amounts: Iterable[tuple[Any, str]], current: tuple[int, int]) -> int:
    """Année ouverte par défaut : l'année en cours, ou la précédente tant qu'aucun mois n'est terminé (s'il y a des dépenses avant)."""
    year, month = current
    return year - 1 if month == 1 and any(key < f"{year:04d}" for _, key in amounts) else year


def spending_table(amounts: Mapping[tuple[Any, str], float], categories: Iterable[Any], uncategorized: Any,
                   year: int, current: tuple[int, int], since: str | None = None) -> dict[str, Any]:
    """`amounts` : dépense par (id de catégorie, « AAAA-MM »). Une ligne par catégorie, la plus dépensière d'abord,
    y compris celles sans dépense ; « Sans catégorie » seulement s'il y en a. Un mois à venir vaut `None`, jamais 0.

    `since` : premier mois suivi, quand `amounts` n'est qu'un extrait (recherche) ; sinon le premier mois de dépense."""
    first = since or min((key for _, key in amounts), default=f"{current[0]:04d}-{current[1]:02d}")
    years = list(range(int(first[:4]), current[0] + 1))
    finished = _finished_months(first, year, current)

    by_category: dict[Any, dict[str, float]] = {}
    overall: dict[str, float] = {}
    for (category_id, key), amount in amounts.items():
        months = by_category.setdefault(category_id, {})
        months[key] = months.get(key, 0.0) + amount
        overall[key] = overall.get(key, 0.0) + amount

    def figures(by_month: dict[str, float]) -> dict[str, Any]:
        def year_total(y: int) -> float:
            return sum(amount for key, amount in by_month.items() if key.startswith(f"{y:04d}-"))

        return {
            "months": [round(by_month.get(f"{year:04d}-{m:02d}", 0.0), 2) if (year, m) <= current else None for m in MONTHS],
            "years": [round(year_total(y), 2) for y in years],
            "total": round(year_total(year), 2),
            "overall": round(sum(by_month.values()), 2),
            "monthly_average": round(sum(by_month.get(key, 0.0) for key in finished) / len(finished), 2) if finished else None,
        }

    totals = figures(overall)
    listed = [*categories, *([uncategorized] if None in by_category else [])]
    items = []
    for category in listed:
        row = figures(by_category.get(category.id, {}))
        share = row["total"] / totals["total"] * 100.0 if totals["total"] > 0 else 0.0
        items.append({"category": category, **row, "percentage": round(share, 2)})
    return {
        "year": year,
        "current": {"year": current[0], "month": current[1]},
        "years": years,
        "average_months": len(finished),
        "items": sorted(items, key=lambda r: (-r["total"], r["category"].name)),
        "month_totals": totals["months"],
        "year_totals": totals["years"],
        "total": totals["total"],
        "overall_total": totals["overall"],
        "monthly_average": totals["monthly_average"],
    }
