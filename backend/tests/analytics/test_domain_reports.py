"""Calculs purs des rapports : écarts, blocs money-flow, graphe Sankey, projection de trésorerie."""
from datetime import datetime
from types import SimpleNamespace

from app.domain.reports import calc_diff, money_flow_block, sankey_graph, simulate_cashflow
from app.domain.set_aside import SetAside


def _group(id_, name, color=None, position=0):
    return SimpleNamespace(id=id_, name=name, color=color, position=position)


def test_calc_diff_with_negative_values():
    assert calc_diff(200.0, -500.0) == (700.0, 140.0)
    assert calc_diff(-100.0, -200.0) == (100.0, 50.0)
    assert calc_diff(-300.0, -200.0) == (-100.0, -50.0)
    assert calc_diff(10.0, 0.0) == (10.0, 0.0)


def test_money_flow_block_share_of_income_and_change():
    block = money_flow_block(300.0, 200.0, 1200.0)
    assert (block.amount, block.percentage, block.diff_prev_month, block.diff_prev_month_pct) == (300.0, 25.0, 100.0, 50.0)
    assert money_flow_block(5.0, 0.0, 0.0).percentage == 0


def test_sankey_graph_balances_budget_node_with_savings():
    food = SimpleNamespace(id=1, name="Courses", color="#f00", category_group=_group(1, "Vie courante"))
    rent = SimpleNamespace(id=2, name="Loyer", color="#00f", category_group=None)
    graph = sankey_graph(
        income_sources=[{"name": "Salaire", "total": 2000.0, "color": "#0f0"}],
        total_income=2000.0,
        aside=SetAside(invested=300.0),
        cat_expenses={1: {"obj": food, "total": 400.0}, 2: {"obj": rent, "total": 800.0}},
    )
    names = [n["name"] for n in graph["nodes"]]
    assert names == ["Budget", "Salaire", "Investissements", "Reste sur le compte", "Vie courante", "Courses", "Loyer"]
    out_of_budget = sum(link["value"] for link in graph["links"] if link["source"] == 0)
    assert out_of_budget == 2000.0
    assert graph["nodes"][5]["category_id"] == 1


def test_sankey_graph_adds_deficit_when_spending_exceeds_income():
    rent = SimpleNamespace(id=2, name="Loyer", color="#00f", category_group=None)
    graph = sankey_graph([{"name": "Salaire", "total": 500.0, "color": "#0f0"}], 500.0, SetAside(), {2: {"obj": rent, "total": 800.0}})
    deficit = next(link for link in graph["links"] if graph["nodes"][link["source"]]["name"] == "Déficit / Trésorerie")
    assert deficit["value"] == 300.0


def _budget_sources(income, aside, spent):
    rent = SimpleNamespace(id=2, name="Loyer", color="#00f", category_group=None)
    graph = sankey_graph([{"name": "Salaire", "total": income, "color": "#0f0"}], income, aside, {2: {"obj": rent, "total": spent}})
    return {graph["nodes"][link["source"]]["name"]: round(link["value"], 2) for link in graph["links"] if link["target"] == 0}


def test_sankey_graph_money_moved_beyond_income_was_already_on_the_account():
    """Virement interne plus gros que les revenus du mois : l'argent était déjà là, rien n'est en déficit."""
    assert _budget_sources(1458.5, SetAside(savings=3644.5), 30.06) == {"Salaire": 1458.5, "Déjà sur le compte": 2216.06}


def test_sankey_graph_deficit_is_only_what_spending_exceeds_income_by():
    assert _budget_sources(500.0, SetAside(savings=200.0), 800.0) == {
        "Salaire": 500.0, "Déficit / Trésorerie": 300.0, "Déjà sur le compte": 200.0}


def test_simulate_cashflow_tracks_low_point():
    events = [
        SimpleNamespace(date="2026-06-16T00:00:00", amount=700.0, is_income=False),
        SimpleNamespace(date="2026-06-17T00:00:00", amount=2000.0, is_income=True),
    ]
    points, final, low, low_date = simulate_cashflow(events, 500.0, datetime(2026, 6, 15, 10), datetime(2026, 6, 18, 10))
    assert [p.balance for p in points] == [500.0, -200.0, 1800.0, 1800.0]
    assert (final, low, low_date) == (1800.0, -200.0, "2026-06-16")


def test_sankey_groups_follow_position_then_total_and_keep_their_color():
    small, big = _group(1, "Petit", "#123456", 0), _group(2, "Grand", None, 0)
    expenses = {
        1: {"obj": SimpleNamespace(id=1, name="a", color="#f00", category_group=small), "total": 10.0},
        2: {"obj": SimpleNamespace(id=2, name="b", color="#f00", category_group=big), "total": 90.0},
    }

    def groups():
        nodes = sankey_graph([{"name": "Salaire", "total": 100.0, "color": "#0f0"}], 100.0, SetAside(), expenses)["nodes"]
        return [(n["name"], n["color"]) for n in nodes if n["name"] in ("Petit", "Grand")]

    assert groups() == [("Grand", "#64748b"), ("Petit", "#123456")]  # sans ordre choisi : par total décroissant
    small.position, big.position = 1, 2
    assert groups() == [("Petit", "#123456"), ("Grand", "#64748b")]
