"""Règles de catégorisation suggérées.

Une règle ne s'applique qu'à l'import (et via « appliquer à tout ») : elle n'apporte quelque chose
que si le marchand a encore des transactions sans catégorie. Virements et récurrences (qui portent
leur propre catégorie) ne comptent pas, ni les opérations d'un sens déjà couvert par une règle.
"""
from datetime import timedelta
from typing import Any

from app.core.i18n import tr, trn
from app.repositories.analytics import audit as repo
from app.schemas.insight import ActionItem
from app.services.audit.context import AuditContext


def _stats_by_merchant(rows: list[Any], covered: dict[str, set[str]]) -> dict[str, dict[str, Any]]:
    by_merchant: dict[str, dict[str, Any]] = {}
    for merchant, tx_type, category_id, count in rows:
        if tx_type in covered.get(merchant.lower(), ()):
            continue
        stats = by_merchant.setdefault(merchant, {"total": 0, "uncategorized": 0, "categories": {}})
        stats["total"] += count
        if category_id is None:
            stats["uncategorized"] += count
        else:
            stats["categories"][category_id] = stats["categories"].get(category_id, 0) + count
    return by_merchant


def detect(ctx: AuditContext) -> list[ActionItem]:
    covered = repo.rule_directions(ctx.db)
    by_merchant = _stats_by_merchant(repo.merchant_category_counts(ctx.db, ctx.now - timedelta(days=180)), covered)
    actions = []
    for merchant, stats in sorted(by_merchant.items(), key=lambda kv: -kv[1]["uncategorized"]):
        if stats["total"] < 5 or stats["uncategorized"] == 0:
            continue
        suggested_cat_id = max(stats["categories"], key=stats["categories"].get) if stats["categories"] else None
        metadata = {"merchant": merchant, "suggested_category_id": suggested_cat_id}
        if done := covered.get(merchant.lower()):  # une règle existe pour l'autre sens seulement
            metadata["suggested_direction"] = "Sortie" if "Entree" in done else "Entree"
        actions.append(ActionItem(
            id=f"suggest-rule-{merchant}",
            type="rule",
            severity="low",
            title=tr("audit.rule_suggestions.title", merchant=merchant),
            description=trn("audit.rule_suggestions.description", stats["uncategorized"], merchant=merchant, total=stats["total"]),
            action_label=tr("audit.rule_suggestions.action"),
            action_url="/classement?tab=rules",
            action_type="modal_rule",
            metadata=metadata,
        ))
    return actions
