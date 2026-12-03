"""Calculs purs des répartitions d'investissement et du patrimoine."""
from typing import Any

from app.domain.holdings import BUY_TYPES, SELL_TYPES, normalize_ticker

UNCLASSIFIED = "Non classé"

Tags = tuple[str | None, str | None, str | None]  # (classe d'actifs, secteur, zone)


def _tags(op: Any) -> Tags:
    return op.asset_class, op.sector, op.geographic_zone


def ticker_tags(operations: list[Any]) -> dict[str, Tags]:
    """Classification de chaque titre : celle de son achat le plus récent portant une classe d'actifs."""
    buys = sorted((op for op in operations if op.ticker and op.type in BUY_TYPES), key=lambda op: (op.date, op.id or 0))
    return {normalize_ticker(op.ticker): _tags(op) for op in buys}


def net_purchase_weights(operations: list[Any]) -> list[tuple[Tags, float]]:
    """Poids par classification d'un compte sans positions : achats nets des ventes, par titre.

    Un titre entièrement revendu pèse 0 ; dividendes et frais ne sont pas de l'exposition. Les opérations
    sans titre sont regroupées par classification.
    """
    net: dict[Any, float] = {}
    tags: dict[Any, Tags] = {}
    for op in sorted(operations, key=lambda op: (op.date, op.id or 0)):
        if op.type in BUY_TYPES:
            sign = 1.0
        elif op.type in SELL_TYPES:
            sign = -1.0
        else:
            continue
        key = normalize_ticker(op.ticker) if op.ticker else _tags(op)
        net[key] = net.get(key, 0.0) + sign * abs(op.amount)
        if sign > 0 or key not in tags:
            tags[key] = _tags(op)
    return [(tags[key], weight) for key, weight in net.items() if weight > 0]


class AllocationGroups:
    """Valeur EUR cumulée par classe d'actifs, secteur et zone, avec le détail par compte."""

    def __init__(self) -> None:
        self.total = 0.0
        self.by_asset_class: dict[str, Any] = {}
        self.by_sector: dict[str, Any] = {}
        self.by_zone: dict[str, Any] = {}

    @staticmethod
    def _add_to(groups: dict[str, Any], name: str, value: float, account: Any) -> None:
        group = groups.setdefault(name, {"value": 0.0, "items": {}})
        group["value"] += value
        item = group["items"].setdefault(account.id, {"account_id": account.id, "account_name": account.name, "value": 0.0})
        item["value"] += value

    def add(self, asset_class: str | None, sector: str | None, zone: str | None, value: float, account: Any) -> None:
        self._add_to(self.by_asset_class, asset_class or UNCLASSIFIED, value, account)
        self._add_to(self.by_sector, sector or UNCLASSIFIED, value, account)
        self._add_to(self.by_zone, zone or UNCLASSIFIED, value, account)

    def _format(self, groups: dict[str, Any]) -> list[dict[str, Any]]:
        result = []
        for name, data in groups.items():
            val = data["value"]
            items = sorted(
                (
                    {
                        "account_id": item["account_id"],
                        "account_name": item["account_name"],
                        "value": round(item["value"], 2),
                        "percentage_of_group": round((item["value"] / val * 100.0) if val > 0 else 0.0, 2),
                    }
                    for item in data["items"].values()
                ),
                key=lambda x: x["value"], reverse=True,
            )
            result.append({
                "name": name,
                "value": round(val, 2),
                "percentage": round((val / self.total * 100.0) if self.total > 0 else 0.0, 2),
                "items": items,
            })
        return sorted(result, key=lambda x: x["value"], reverse=True)

    def result(self) -> dict[str, Any]:
        return {
            "total_value_eur": round(self.total, 2),
            "by_asset_class": self._format(self.by_asset_class),
            "by_sector": self._format(self.by_sector),
            "by_geographic_zone": self._format(self.by_zone),
        }


def _patrimoine_item(account: Any, name: str, type_: str, balance: float, balance_eur: float) -> dict[str, Any]:
    return {
        "account_id": account.id,
        "account_name": name,
        "type": type_,
        "currency": account.currency,
        "balance": round(balance, 2),
        "balance_eur": round(balance_eur, 2),
        "institution": account.institution,
        "logo": account.logo,
    }


def life_insurance_split(value: float, euros_pct: float | None, investis_pct: float | None) -> tuple[float, float]:
    """Part fonds euros et part unités de compte d'une assurance-vie ; sans répartition saisie, tout en fonds euros."""
    euros = euros_pct if euros_pct is not None else 100.0
    investis = investis_pct if investis_pct is not None else 0.0
    return value * euros / 100.0, value * investis / 100.0


KNOWN_PATRIMOINE_TYPES = ("courant", "epargne", "investissement")


def _share(value: float, total: float) -> float:
    return round(value / total * 100.0, 2) if total > 0 else 0.0


def _patrimoine_groups(items: list[dict[str, Any]], total: float) -> dict[str, list[dict[str, Any]]]:
    """Sous-totaux par type (types connus d'abord, dans l'ordre du camembert) et par établissement (nom nettoyé,
    `None` sans établissement), triés par montant décroissant pour les établissements."""
    by_type: dict[str, float] = {}
    by_institution: dict[str | None, float] = {}
    for item in items:
        by_type[item["type"]] = by_type.get(item["type"], 0.0) + item["balance_eur"]
        name = (item["institution"] or "").strip() or None
        by_institution[name] = by_institution.get(name, 0.0) + item["balance_eur"]
    type_order = [t for t in KNOWN_PATRIMOINE_TYPES if t in by_type] + sorted(t for t in by_type if t not in KNOWN_PATRIMOINE_TYPES)
    return {
        "by_type": [
            {"type": t, "total_eur": round(by_type[t], 2), "percentage": _share(by_type[t], total)} for t in type_order
        ],
        "by_institution": [
            {"institution": name, "total_eur": round(value, 2), "percentage": _share(value, total)}
            for name, value in sorted(by_institution.items(), key=lambda kv: kv[1], reverse=True)
        ],
    }


def patrimoine_items(accounts: list[Any], values: dict[int, Any]) -> dict[str, Any]:
    """Répartition du patrimoine : une assurance-vie se partage entre fonds euros et unités de compte ;
    sous-totaux par type et par établissement (source unique, le frontend ne les recalcule pas)."""
    total_patrimoine_eur = 0.0
    total_debts_eur = 0.0
    items = []
    for acc in accounts:
        val, val_eur = values[acc.id].value, values[acc.id].value_eur
        if acc.type == "credit":
            # Dette : hors camembert (valeur négative), déduite dans le patrimoine net
            total_debts_eur -= val_eur
            continue
        total_patrimoine_eur += val_eur
        if acc.type == "assurance_vie":
            euros, investis = life_insurance_split(val, acc.fonds_euros_pct, acc.fonds_investis_pct)
            euros_eur, investis_eur = life_insurance_split(val_eur, acc.fonds_euros_pct, acc.fonds_investis_pct)
            items.append(_patrimoine_item(acc, f"{acc.name} - Fonds Euro", "epargne", euros, euros_eur))
            items.append(_patrimoine_item(acc, f"{acc.name} - Investi", "investissement", investis, investis_eur))
        else:
            items.append(_patrimoine_item(acc, acc.name, acc.type, val, val_eur))
    for item in items:
        item["percentage"] = _share(item["balance_eur"], total_patrimoine_eur)
    items.sort(key=lambda i: i["balance_eur"], reverse=True)
    return {
        "total_patrimoine": round(total_patrimoine_eur, 2),
        "total_debts_eur": round(total_debts_eur, 2),
        "net_patrimoine_eur": round(total_patrimoine_eur - total_debts_eur, 2),
        "items": items,
        **_patrimoine_groups(items, total_patrimoine_eur),
    }
