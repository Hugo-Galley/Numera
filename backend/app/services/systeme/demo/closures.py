"""Instance de démonstration : mois passés déjà clôturés, pour que le tableau de bord s'ouvre sans rappel."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.repositories.budget.month_review import get_closure
from app.schemas.month_review import CloseRequest
from app.services.budget.budget_period import current_period, period_window
from app.services.budget.month_review import close_month

REVIEW_DELAY = timedelta(days=2)  # revue faite deux jours après la fin du mois


async def close_past_months(db: Session, start: date, today: date) -> None:
    """Clôture chaque mois budgétaire terminé, du premier mois du jeu à celui qui précède le mois en cours."""
    now = datetime.combine(today, time(12))
    current = current_period(db, now)
    year, month = start.year, start.month
    while (year, month) < current:
        await close_month(db, CloseRequest(year=year, month=month))
        closure = get_closure(db, year, month)
        if closure is not None:
            _, end = period_window(db, year, month)
            closure.closed_at = min(end + REVIEW_DELAY, now)
        year, month = year + month // 12, month % 12 + 1
    db.commit()
