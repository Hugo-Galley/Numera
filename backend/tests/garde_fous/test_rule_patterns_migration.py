"""Reprise des règles et des variantes de marchands : aucune opération ne change, les paires de remboursement se réunissent."""
import json

import pytest
from sqlalchemy import create_engine, text

from tests.garde_fous.test_migrations import _alembic, _schema_diffs

BEFORE = "e7a2c9d4f1b8"

# id, texte, catégorie, sens, type imposé, nom, priorité
RULES = [
    (1, "Dupont Marie", 12, "Entree", None, "Maman", 0), (2, "Dupont Marie", 22, "Sortie", None, "Maman", 0),
    (3, "SALON COIFFURE", 30, "Sortie", None, "Coiffeur", 0),
    (4, "CARREF", 30, None, None, "Intermarché", 0),
    (5, "CE", 12, "Entree", None, "Remboursement CE", 0),
    (8, "MARIE DUPONT", 12, "Entree", None, "Maman", 0), (9, "MARIE DUPONT", 22, "Sortie", None, "Maman", 0),
    (10, "LUCIE", 12, "Entree", None, "Lucie", 0), (13, "LUCIE", 22, "Sortie", None, "", 0),
    (14, "PAUL", 12, "Entree", None, "Paul", 0), (15, "PAUL", 30, "Sortie", None, "Paul", 0),  # pas un remboursement envoyé
    (16, "LEA", 12, "Entree", None, "Léa", 0), (17, "LEA", 22, "Sortie", None, "Lea B", 0),  # deux noms
    (18, "TOM", 12, "Entree", None, "Tom", 1), (19, "TOM", 22, "Sortie", None, "Tom", 0),  # deux priorités
    (20, "ZOE", 12, "Entree", "Sortie", "Zoé", 0), (21, "ZOE", 22, "Sortie", None, "Zoé", 0),  # type imposé
]


@pytest.fixture
def migrated(tmp_path):
    url = f"sqlite:///{tmp_path / 'rules.db'}"
    assert _alembic(url, "upgrade", BEFORE).returncode == 0
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM categories"))
        for cid, name, kind, role in ((12, "Reçus", "revenu", "remboursement"), (22, "Envoyés", "depense", "remboursement"),
                                      (30, "Courses", "depense", None), (40, "Anciens", "revenu", "remboursement")):
            conn.execute(text("INSERT INTO categories (id, name, type, role, archived) VALUES (:i, :n, :t, :r, 0)"),
                         {"i": cid, "n": name, "t": kind, "r": role})
        for row in RULES:
            conn.execute(text("INSERT INTO categorization_rules (id, pattern, category_id, direction, transaction_type, merchant_name, priority) "
                              "VALUES (:a, :b, :c, :d, :e, :f, :g)"), dict(zip("abcdefg", row, strict=True)))
        conn.execute(text("INSERT INTO merchants (id, name) VALUES (1, 'Intermarché'), (2, 'Amazon'), (3, 'Maman')"))
        conn.execute(text("INSERT INTO merchant_aliases (merchant_id, label) VALUES (1, 'CB CARREF 12'), (2, 'AMZN Digital'), (2, 'AMAZON.FR')"))
        conn.execute(text("INSERT INTO accounts (id, name, type, currency, active, is_main, created_at, last_verified_at, valuation_mode) "
                          "VALUES (1, 'A', 'courant', 'EUR', 1, 0, '2026-01-01', '2026-01-01', 'snapshot')"))
        conn.execute(text("INSERT INTO transactions (id, account_id, date, month_label, type, merchant, amount, original_amount, currency, "
                          "running_balance, category_id, merchant_id) VALUES "
                          "(1, 1, '2026-02-01', 'Février', 'Entree', 'MARIE DUPONT', 10, 10, 'EUR', 10, 12, 3), "
                          "(2, 1, '2026-02-02', 'Février', 'Sortie', 'AMZN Digital', 4, 4, 'EUR', 6, NULL, 2)"))
        conn.execute(text("INSERT INTO agent_edits (id, created_at, token_id, token_name, action, touched_transactions) "
                          "VALUES (1, '2026-12-01', 1, 'Claude', 'rule_updated', 0)"))
        conn.execute(text("INSERT INTO agent_edit_changes (edit_id, entity, row_id, before, after) VALUES (1, 'categorization_rules', 4, :b, :a)"),
                     {"b": json.dumps({"pattern": "CARR"}), "a": json.dumps({"pattern": "CARREF"})})
        before = conn.execute(text("SELECT * FROM transactions ORDER BY id")).all()
    result = _alembic(url, "upgrade", "head")
    assert result.returncode == 0, result.stderr
    yield url, engine, before
    engine.dispose()


def _rules(conn):
    rows = conn.execute(text("SELECT id, patterns, is_reimbursement, category_id, direction, merchant_name, priority FROM categorization_rules ORDER BY id"))
    return {r.id: (json.loads(r.patterns), bool(r.is_reimbursement), r.category_id, r.direction, r.merchant_name, r.priority) for r in rows}


def test_pairs_are_merged_and_everything_else_is_kept(migrated):
    url, engine, before = migrated
    with engine.connect() as conn:
        rules = _rules(conn)
        assert conn.execute(text("SELECT * FROM transactions ORDER BY id")).all() == before
        change = conn.execute(text("SELECT before, after FROM agent_edit_changes")).one()
    assert rules[1] == (["Dupont Marie", "MARIE DUPONT"], True, None, None, "Maman", 0)
    assert rules[10] == (["LUCIE"], True, None, None, "Lucie", 0)
    assert not {2, 8, 9, 13} & rules.keys()
    for rule_id, pattern, category_id, direction, _, name, priority in RULES:
        if rule_id not in (1, 2, 8, 9, 10, 13):
            assert rules[rule_id] == ([pattern], False, category_id, direction, name, priority)
    assert (json.loads(change.before), json.loads(change.after)) == ({"patterns": ["CARR"]}, {"patterns": ["CARREF"]})
    assert _schema_diffs(url) == []


def test_variants_become_a_name_only_rule_ranked_last(migrated):
    _, engine, _ = migrated
    with engine.connect() as conn:
        added = [r for i, r in _rules(conn).items() if i not in {row[0] for row in RULES}]
    # « CB CARREF 12 » est déjà reconnu par la règle CARREF
    assert added == [(["AMZN Digital", "AMAZON.FR"], False, None, None, "Amazon", -1)]


def test_downgrade_gives_back_one_rule_per_text_and_direction(migrated):
    url, engine, _ = migrated
    result = _alembic(url, "downgrade", BEFORE)
    assert result.returncode == 0, result.stderr
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT pattern, category_id, direction FROM categorization_rules WHERE merchant_name = 'Maman' ORDER BY id")).all()
    assert [tuple(r) for r in rows] == [("Dupont Marie", 12, "Entree"), ("Dupont Marie", 22, "Sortie"),
                                        ("MARIE DUPONT", 12, "Entree"), ("MARIE DUPONT", 22, "Sortie")]
