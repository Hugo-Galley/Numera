"""categorization_rules : plusieurs textes par règle, règle de remboursement ; reprise des variantes de marchands

Revision ID: a9d4e7c1b3f6
Revises: e7a2c9d4f1b8
Create Date: 2027-01-01 18:00:00

Aucune opération n'est modifiée : seules les règles (et le journal des agents qui les cite) changent de forme.
"""
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa

from alembic import op

revision: str = "a9d4e7c1b3f6"
down_revision: str | Sequence[str] | None = "e7a2c9d4f1b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_rules = sa.table(
    "categorization_rules", sa.column("id", sa.Integer), sa.column("pattern", sa.String), sa.column("patterns", sa.JSON),
    sa.column("is_reimbursement", sa.Boolean), sa.column("category_id", sa.Integer), sa.column("direction", sa.String),
    sa.column("transaction_type", sa.String), sa.column("merchant_name", sa.String), sa.column("priority", sa.Integer))
_categories = sa.table("categories", sa.column("id", sa.Integer), sa.column("type", sa.String), sa.column("role", sa.String),
                       sa.column("archived", sa.Boolean))
_merchants = sa.table("merchants", sa.column("id", sa.Integer), sa.column("name", sa.String))
_aliases = sa.table("merchant_aliases", sa.column("id", sa.Integer), sa.column("merchant_id", sa.Integer), sa.column("label", sa.String))
_journal = sa.table("agent_edit_changes", sa.column("id", sa.Integer), sa.column("entity", sa.String),
                    sa.column("before", sa.JSON(none_as_null=True)), sa.column("after", sa.JSON))

Rule = dict[str, Any]


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _reimbursement_ids() -> dict[str, int]:
    """Type de catégorie → la catégorie que la nouvelle règle choisirait (rôle `remboursement`, la plus ancienne active)."""
    query = sa.select(_categories.c.type, _categories.c.id).where(
        _categories.c.role == "remboursement", _categories.c.archived.is_(False)).order_by(_categories.c.id.desc())
    return {row.type: row.id for row in op.get_bind().execute(query)}


def _is_pair(received: Rule, sent: Rule, ids: dict[str, int]) -> bool:
    """Deux règles que la règle de remboursement remplace sans rien changer au classement."""
    names = {r["merchant_name"].strip() for r in (received, sent) if (r["merchant_name"] or "").strip()}
    return (received["direction"], sent["direction"]) == ("Entree", "Sortie") and len(names) <= 1 and all(
        r["transaction_type"] is None and r["category_id"] is not None and r["category_id"] == ids.get(kind)
        for r, kind in ((received, "revenu"), (sent, "depense")))


def _merge_reimbursements() -> None:
    """Paires « reçu / envoyé » en une règle, puis une seule règle par nom affiché ; la plus ancienne est gardée."""
    bind, ids = op.get_bind(), _reimbursement_ids()
    rules = [dict(r._mapping) for r in bind.execute(sa.select(_rules).order_by(_rules.c.id))]
    groups: dict[tuple[str, int], list[Rule]] = defaultdict(list)
    for rule in rules:
        groups[rule["pattern"].strip().casefold(), rule["priority"]].append(rule)
    kept: dict[tuple[str, int], Rule] = {}
    for (_, priority), members in groups.items():
        if len(members) != 2:
            continue
        received, sent = sorted(members, key=lambda r: r["direction"] or "")
        if not _is_pair(received, sent, ids):
            continue
        first, second = members
        name = (first["merchant_name"] or "").strip() or (second["merchant_name"] or "").strip() or None
        target = kept.get((name, priority)) if name else None
        if target is None:
            target = first | {"patterns": [], "merchant_name": name}
            kept[name or f"#{first['id']}", priority] = target
        target["patterns"].append(first["pattern"].strip())
        bind.execute(_rules.delete().where(_rules.c.id.in_({first["id"], second["id"]} - {target["id"]})))
    for rule in kept.values():
        bind.execute(_rules.update().where(_rules.c.id == rule["id"]).values(
            patterns=rule["patterns"], merchant_name=rule["merchant_name"], is_reimbursement=True,
            category_id=None, direction=None))


def _aliases_to_rules() -> None:
    """Variantes d'un marchand : une règle « nom seul », après toutes les autres pour n'en masquer aucune. Une variante
    qu'une règle sans sens du même nom reconnaît déjà n'a pas besoin d'être reprise."""
    bind = op.get_bind()
    known: dict[str, list[str]] = defaultdict(list)
    lowest = 0
    for rule in bind.execute(sa.select(_rules.c.priority, _rules.c.direction, _rules.c.merchant_name, _rules.c.patterns)):
        lowest = min(lowest, rule.priority)
        if rule.direction is None and rule.merchant_name:
            known[rule.merchant_name] += [p.strip().lower() for p in rule.patterns]
    variants: dict[str, list[str]] = defaultdict(list)
    query = sa.select(_merchants.c.name, _aliases.c.label).join(_aliases, _aliases.c.merchant_id == _merchants.c.id)
    for name, label in bind.execute(query.order_by(_merchants.c.id, _aliases.c.id)):
        text = (label or "").strip()
        if text and not any(p and p in text.lower() for p in known[name]):
            variants[name].append(text)
    for name, patterns in variants.items():
        bind.execute(_rules.insert().values(patterns=patterns, is_reimbursement=False, merchant_name=name, priority=lowest - 1))


def _convert_journal() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.select(_journal).where(_journal.c.entity == "categorization_rules")).all()
    for row in rows:
        values = [dict(v) if v else v for v in (row.before, row.after)]
        touched = [v for v in values if v and "pattern" in v]
        for value in touched:
            value["patterns"] = [value.pop("pattern")]
        if touched:
            bind.execute(_journal.update().where(_journal.c.id == row.id).values(before=values[0], after=values[1]))


def upgrade() -> None:
    bind = op.get_bind()
    if "pattern" in _columns("categorization_rules"):  # base créée par create_all : déjà à la nouvelle forme
        with op.batch_alter_table("categorization_rules") as batch:
            batch.add_column(sa.Column("patterns", sa.JSON(), nullable=True))
            batch.add_column(sa.Column("is_reimbursement", sa.Boolean(), server_default="0", nullable=False))
        for rule_id, pattern in bind.execute(sa.select(_rules.c.id, _rules.c.pattern)).all():
            bind.execute(_rules.update().where(_rules.c.id == rule_id).values(patterns=[pattern]))
        _merge_reimbursements()
        with op.batch_alter_table("categorization_rules") as batch:
            batch.drop_column("pattern")
            batch.alter_column("patterns", existing_type=sa.JSON(), nullable=False)
        _convert_journal()
    if sa.inspect(bind).has_table("merchant_aliases"):
        _aliases_to_rules()
        op.drop_table("merchant_aliases")


def downgrade() -> None:
    """Avec perte : une règle par texte ; une règle de remboursement redevient deux règles, et les variantes restent des règles."""
    bind, ids = op.get_bind(), _reimbursement_ids()
    op.create_table(
        "merchant_aliases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("merchant_id", sa.Integer(), sa.ForeignKey("merchants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False))
    op.create_index("ix_merchant_aliases_id", "merchant_aliases", ["id"])
    op.create_index("ix_merchant_aliases_label", "merchant_aliases", ["label"], unique=True)
    op.create_index("ix_merchant_aliases_merchant_id", "merchant_aliases", ["merchant_id"])
    rules = [dict(r._mapping) for r in bind.execute(sa.select(*(c for c in _rules.c if c.name != "pattern")).order_by(_rules.c.id))]
    with op.batch_alter_table("categorization_rules") as batch:
        batch.add_column(sa.Column("pattern", sa.String(length=255), server_default="", nullable=False))
        batch.drop_column("patterns")
        batch.drop_column("is_reimbursement")
    bind.execute(_rules.delete())
    for rule in rules:
        sides = [("Entree", ids.get("revenu")), ("Sortie", ids.get("depense"))] if rule["is_reimbursement"] else [
            (rule["direction"], rule["category_id"])]
        for pattern in rule["patterns"]:
            for direction, category_id in sides:
                bind.execute(_rules.insert().values(
                    pattern=pattern, direction=direction, category_id=category_id, transaction_type=rule["transaction_type"],
                    merchant_name=rule["merchant_name"], priority=rule["priority"]))
