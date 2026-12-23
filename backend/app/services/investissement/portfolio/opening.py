"""Valeur d'ouverture d'un compte titres au Point Zéro : inventaire valorisé, espèces d'après le relevé."""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.domain.holdings import Position, Replay
from app.domain.portfolio import SNAPSHOT_MATCH_DAYS
from app.repositories.investissement import portfolio as repo
from app.services.investissement.portfolio.books import FxBook, PriceBook, unit_price


async def inventory_values(replay: Replay, book: PriceBook, fx: FxBook, currency: str) -> tuple[dict[str, float], bool]:
    """(valeur de chaque ligne de l'inventaire au Point Zéro en devise du compte, valeur approchée au coût faute de cours)."""
    values: dict[str, float] = {}
    if replay.baseline_date is None:
        return values, False
    opening_approx = False
    for ticker, pos in replay.baseline.items():
        unit = await unit_price(book, fx, ticker, replay.baseline_date.date(), currency)
        if unit is not None:
            values[ticker] = pos.quantity * unit
        else:
            values[ticker] = await _line_cost(pos, replay.baseline_date, fx, currency) or 0.0
            opening_approx = True
    return values, opening_approx


def opening_value(db: Session, account_id: int, baseline_date: datetime | None, inventory_value: float) -> tuple[float, float]:
    """(valeur d'ouverture, espèces d'ouverture) : inventaire valorisé, complété par le relevé du courtier s'il y en a un."""
    if baseline_date is None:
        return 0.0, 0.0
    snapshot = repo.latest_zero_point(db, account_id)
    if snapshot is None or abs((snapshot.date - baseline_date).days) > SNAPSHOT_MATCH_DAYS:
        snapshot = repo.latest_snapshot_until(db, account_id, baseline_date + timedelta(days=SNAPSHOT_MATCH_DAYS))
        if snapshot is not None and (baseline_date - snapshot.date).days > SNAPSHOT_MATCH_DAYS:
            snapshot = None
    if snapshot is not None:
        return max(snapshot.current_value, inventory_value), max(0.0, snapshot.current_value - inventory_value)
    return inventory_value, 0.0


async def _line_cost(pos: Position, baseline_date: datetime, fx: FxBook, currency: str) -> float | None:
    """Coût d'une ligne en devise du compte, au taux du Point Zéro : coût EUR saisi en priorité, sinon PRU × quantité."""
    if pos.cost_eur and not pos.cost_eur_estimated:
        return await fx.convert(pos.cost_eur, "EUR", currency, baseline_date.date())
    return await fx.convert(pos.cost, pos.currency, currency, baseline_date.date()) if pos.cost else None


async def inventory_cost(replay: Replay, fx: FxBook, currency: str, values: dict[str, float]) -> tuple[float | None, list[str]]:
    """(coût de l'inventaire en devise du compte, lignes sans coût connu) ; None sans inventaire.

    Une ligne sans coût compte à sa valeur d'ouverture (`values`) : elle seule est approximative, pas tout le compte."""
    if replay.baseline_date is None or not replay.baseline:
        return None, []
    total = 0.0
    without_cost: list[str] = []
    for ticker, pos in replay.baseline.items():
        cost = await _line_cost(pos, replay.baseline_date, fx, currency)
        if cost is None:
            without_cost.append(ticker)
            cost = values.get(ticker, 0.0)
        total += cost
    return total, without_cost
