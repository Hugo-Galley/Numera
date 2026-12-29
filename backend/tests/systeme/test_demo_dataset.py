"""Jeu de démo présentable : catégories accentuées et stylées, logos existants, salaire dans le mois qu'il finance."""
import asyncio
from datetime import date, datetime

import pytest
from sqlalchemy.orm import Session

from app.integrations import logos
from app.models.account import Account
from app.models.category import Category
from app.models.etf_profile import EtfProfile
from app.models.portfolio_holding import PortfolioHolding
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.services.analytics.budget import compute_budget
from app.services.budget.budget_period import current_period, period_bounds
from app.services.budget.month_review import get_month_review, list_closures
from app.services.systeme.demo import generate_demo_data
from app.services.systeme.demo.data import DEMO_MONTHS, SALARY_DAY

TODAY = date(2025, 3, 15)  # salaire le 27 : celui du 27 février finance mars


def _generate(db: Session) -> None:
    asyncio.run(generate_demo_data(db, today=TODAY))


def test_demo_categories_are_accented_and_styled(db_session: Session):
    _generate(db_session)
    categories = db_session.query(Category).all()
    names = {c.name for c in categories}

    assert {"Cadeaux (émis)", "Remboursement (reçu)", "Revenus supplémentaires"} <= names
    assert not names & {"Cadeaux (emis)", "Remboursement (recu)", "Revenus supplementaires", "Categorie"}
    assert [c.name for c in categories if not (c.color and c.icon)] == []


def test_demo_logos_all_exist_in_the_catalog(db_session: Session):
    _generate(db_session)
    refs = {r.logo for r in db_session.query(RecurringTransaction).all() if r.logo}
    refs |= {a.logo for a in db_session.query(Account).all() if getattr(a, "logo", None)}
    missing = [ref for ref in refs if ref.startswith("si:") and logos.simple_icon_svg(ref[3:]) is None]
    assert missing == []


def test_demo_subscriptions_all_have_a_servable_logo(db_session: Session, tmp_path, monkeypatch):
    """Sans logo, une ligne d'abonnement de la démo est une pastille grise : chaque dépense fixe en a un."""
    monkeypatch.setattr(logos, "LOGOS_DIR", tmp_path / "logos")
    _generate(db_session)
    fixed = [r for r in db_session.query(RecurringTransaction).all() if r.type == "Sortie" and not r.transfer_to_account_id]

    assert fixed
    assert [r.name for r in fixed if not r.logo] == []
    files = [r.logo for r in fixed if r.logo.startswith("file:")]
    assert files
    assert all(logos.favicon_path(ref).is_file() for ref in files)


def test_demo_etfs_are_broken_down_offline(db_session: Session):
    """Les ETF de la démo (synthétiques) sont décomposés par l'ETF physique de leur indice, sans appel réseau."""
    _generate(db_session)
    demo = [p for p in db_session.query(EtfProfile).all() if p.ticker in ("CW8.PA", "PAEEM.PA")]

    assert len(demo) == 2
    for profile in demo:
        assert profile.replication == "synthetic"
        reference = db_session.get(EtfProfile, profile.exposure_profile_id)
        assert reference is not None
        assert reference.lines_count > 500


def test_demo_salary_funds_the_following_month(db_session: Session):
    _generate(db_session)

    start, _ = period_bounds(db_session, 2025, 3)
    budget = asyncio.run(compute_budget(db_session, month=3, year=2025))

    assert start == datetime(2025, 2, 27)
    assert budget["revenus_totaux"] > 0


def test_demo_salary_config_is_readable_and_current(client, db_session: Session):
    """La page Salaire de la démo lit sa configuration (500 si un champ viole le schéma de lecture)."""
    _generate(db_session)

    response = client.get("/salary/config")

    assert response.status_code == 200
    last_salary = max(
        (t for t in db_session.query(Transaction).filter(Transaction.merchant == "Acme Conseil — Salaire")),
        key=lambda t: t.date,
    )
    assert response.json()["net_salary"] == last_salary.amount


def test_demo_etfs_have_their_own_profile(db_session: Session):
    """Les deux ETF sont reconnus comme tels : un profil par fonds, sans composition propre (synthétiques)."""
    _generate(db_session)

    profiles = {p.ticker: p for p in db_session.query(EtfProfile).all() if p.ticker in ("CW8.PA", "PAEEM.PA")}
    held = {h.ticker: h.etf_profile_id for h in db_session.query(PortfolioHolding).all()}

    assert {t: (p.isin, p.sectors, p.countries, p.top_holdings, p.is_system) for t, p in profiles.items()} == {
        "CW8.PA": ("LU1681043599", "{}", "{}", "[]", False),
        "PAEEM.PA": ("FR0013412020", "{}", "{}", "[]", False),
    }
    assert held == {"CW8.PA": profiles["CW8.PA"].id, "PAEEM.PA": profiles["PAEEM.PA"].id, "TTE.PA": None}


@pytest.mark.parametrize(
    ("today", "current", "previous"),
    [
        (date(2025, 3, 15), (2025, 3), (2025, 2)),
        (date(2025, 1, 15), (2025, 1), (2024, 12)),  # janvier : le mois à clôturer est dans l'année d'avant
        (date(2024, 12, 29), (2025, 1), (2024, 12)),  # salaire du 27 reçu : janvier a déjà commencé
        (date(2025, 3, 26), (2025, 3), (2025, 2)),  # veille de paie
    ],
)
def test_demo_past_budget_months_are_closed(
    db_session: Session, today: date, current: tuple[int, int], previous: tuple[int, int],
):
    """Le rappel de clôture ne s'affiche que si le mois budgétaire précédent n'est pas clôturé : la démo s'ouvre sans tâche."""
    asyncio.run(generate_demo_data(db_session, today=today))

    closures = {(c.year, c.month): c for c in list_closures(db_session)}

    assert current_period(db_session, datetime(today.year, today.month, today.day, 12)) == current
    assert previous in closures
    assert max(closures) == previous  # ni le mois en cours, ni un mois à venir
    assert len(closures) == DEMO_MONTHS + (1 if today.day >= SALARY_DAY else 0)
    assert all(c.unresolved_count == 0 for c in closures.values())
    assert all(c.closed_at.date() <= today for c in closures.values())


def test_demo_closed_month_is_not_reported_as_modified(db_session: Session):
    _generate(db_session)

    review = asyncio.run(get_month_review(db_session, 2025, 2))

    assert review["closed"] is True
    assert review["modified_since_close"] is False
