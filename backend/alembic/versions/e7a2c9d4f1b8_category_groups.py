"""category_groups : les groupes du Sankey deviennent une table, reprise de la colonne texte `categories.group`

Revision ID: e7a2c9d4f1b8
Revises: d3b8f5a1c7e2
Create Date: 2026-12-27 12:00:00

"""
from collections import Counter, defaultdict
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e7a2c9d4f1b8"
down_revision: str | Sequence[str] | None = "d3b8f5a1c7e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FK = "fk_categories_group_id_category_groups"
INDEX = "ix_categories_group_id"

_categories = sa.table("categories", sa.column("id", sa.Integer), sa.column("group", sa.String), sa.column("group_id", sa.Integer))
_journal = sa.table("agent_edit_changes", sa.column("id", sa.Integer), sa.column("entity", sa.String),
                    sa.column("before", sa.JSON(none_as_null=True)), sa.column("after", sa.JSON))
_groups = sa.table("category_groups", sa.column("id", sa.Integer), sa.column("name", sa.String))


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _move_names_to_table() -> None:
    """Un groupe par nom, casse et espaces autour ignorés (comparés en Python : le `lower()` de SQLite ignore les
    accents) ; l'orthographe la plus utilisée l'emporte."""
    bind = op.get_bind()
    spellings: dict[str, Counter[str]] = defaultdict(Counter)
    members: dict[str, list[int]] = defaultdict(list)
    rows = bind.execute(sa.select(_categories.c.id, _categories.c.group).order_by(_categories.c.id)).all()
    for category_id, group in rows:
        name = (group or "").strip()
        if name:
            spellings[name.casefold()][name] += 1
            members[name.casefold()].append(category_id)
    for key, counter in spellings.items():
        name = counter.most_common(1)[0][0]
        bind.execute(_groups.insert().values(name=name))
        group_id = bind.execute(sa.select(_groups.c.id).where(_groups.c.name == name)).scalar_one()
        bind.execute(_categories.update().where(_categories.c.id.in_(members[key])).values(group_id=group_id))
    _translate_journal({key: bind.execute(sa.select(_groups.c.id).where(_groups.c.name == c.most_common(1)[0][0])).scalar_one()
                        for key, c in spellings.items()})



def _translate_journal(ids: dict[str, int]) -> None:
    """Journal des agents : le champ `group` (texte) devient `group_id`, pour que ces modifications restent annulables.
    Un nom qui n'existe plus est retiré : le reste de la modification s'annule sans lui."""
    bind = op.get_bind()
    rows = bind.execute(sa.select(_journal).where(_journal.c.entity == "categories")).all()
    for row in rows:
        values = [dict(v) if v else v for v in (row.before, row.after)]
        names = [v.pop("group") for v in values if v and "group" in v]
        keys = [(name or "").strip().casefold() for name in names]
        if not names:
            continue
        if all(not key or key in ids for key in keys):
            for value, key in zip([v for v in values if v], keys, strict=False):
                value["group_id"] = ids.get(key)
        bind.execute(_journal.update().where(_journal.c.id == row.id).values(before=values[0], after=values[1]))


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("category_groups"):  # base créée par create_all : table déjà là
        op.create_table(
            "category_groups",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=32), nullable=False, unique=True),
            sa.Column("color", sa.String(length=20), nullable=True),
            sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        )
    if "group_id" not in _columns("categories"):
        with op.batch_alter_table("categories") as batch:
            batch.add_column(sa.Column("group_id", sa.Integer(), nullable=True))
            batch.create_foreign_key(FK, "category_groups", ["group_id"], ["id"], ondelete="SET NULL")
            batch.create_index(INDEX, ["group_id"])
    if "group" in _columns("categories"):
        _move_names_to_table()
        with op.batch_alter_table("categories") as batch:
            batch.drop_column("group")


def downgrade() -> None:
    with op.batch_alter_table("categories") as batch:
        batch.add_column(sa.Column("group", sa.String(length=32), nullable=True))
    name = sa.select(_groups.c.name).where(_groups.c.id == _categories.c.group_id).scalar_subquery()
    op.get_bind().execute(_categories.update().values(group=name))
    with op.batch_alter_table("categories") as batch:
        batch.drop_index(INDEX)
        batch.drop_constraint(FK, type_="foreignkey")
        batch.drop_column("group_id")
    op.drop_table("category_groups")
