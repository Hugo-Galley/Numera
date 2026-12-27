"""Jeux de données saisis par l'API, et lectures d'un même mois sur les différentes routes (tests de cohérence)."""
from typing import Any

from app.domain.category_roles import suggested_role
from app.models.category import Category


def ok(response: Any) -> Any:
    assert response.status_code in (200, 201, 204), f"{response.status_code} {response.text}"
    return response.json() if response.content else None


def get(client, path: str, **params: Any) -> Any:
    return ok(client.get(path, params=params))


def account(client, name: str = "Courant", type_: str = "courant", currency: str = "EUR", **extra: Any) -> int:
    return ok(client.post("/accounts", json={"name": name, "type": type_, "currency": currency, **extra}))["id"]


def category(db, name: str, type_: str = "depense") -> int:
    found = db.query(Category).filter(Category.name == name).first()
    if found is None:
        found = Category(name=name, type=type_, role=suggested_role(name))
        db.add(found)
        db.commit()
    return found.id


def transaction(client, account_id: int, day: str, type_: str, amount: float, merchant: str = "X", **extra: Any) -> int:
    return ok(client.post("/transactions", json={
        "account_id": account_id, "date": day if "T" in day else f"{day}T00:00:00", "type": type_, "amount": amount,
        "merchant": merchant, **extra}))["id"]


def operation(client, account_id: int, day: str, type_: str, amount: float, **extra: Any) -> int:
    return ok(client.post("/investment-transactions", json={
        "account_id": account_id, "date": f"{day}T00:00:00", "type": type_, "amount": amount, **extra}))["id"]


def recurring(client, account_id: int, name: str, amount: float, start: str, **extra: Any) -> int:
    return ok(client.post("/recurring-transactions/", json={
        "account_id": account_id, "name": name, "type": "Sortie", "amount": amount, "frequency": "monthly",
        "day_of_month": int(start[-2:]), "start_date": f"{start}T00:00:00", "auto_generate": False, **extra}))["id"]


def budget(client, month: int = 11, year: int = 2026, **params: Any) -> Any:
    return get(client, "/analytics/budget", month=month, year=year, **params)


def kpi(client, month: int = 11, year: int = 2026, **params: Any) -> Any:
    rows = get(client, "/analytics/kpi-history", months_count=24, **params)
    return next((r for r in rows if (r["month"], r["year"]) == (month, year)), None)


def series(client, month: int = 11, year: int = 2026, **params: Any) -> Any:
    rows = get(client, "/analytics/timeseries", year=year, **params)["monthly_flows"]
    return next((r for r in rows if r["month"] == month), None)


def sankey_sides(client, month: int = 11, year: int = 2026, **params: Any) -> tuple[dict[str, float], dict[str, float]]:
    """(entrées, sorties) du nœud « Budget », par nom de nœud."""
    graph = get(client, "/analytics/sankey", month=month, year=year, **params)
    names = [node["name"] for node in graph["nodes"]]
    hub = names.index("Budget")
    incoming: dict[str, float] = {}
    outgoing: dict[str, float] = {}
    for link in graph["links"]:
        side, node = (incoming, link["source"]) if link["target"] == hub else (outgoing, link["target"])
        side[names[node]] = side.get(names[node], 0) + link["value"]
    return incoming, outgoing
