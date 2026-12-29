"""Chiffres fiscaux à jour : lecture quotidienne des sources officielles, gardée par année dans les réglages.

Source unique des règles chiffrées pour tout calcul : `current_rules(db, year)`. Les chiffres d'une année passée ne
bougent plus : une page rouverte plus tard garde les taux de son année.
"""
import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.time import now_local
from app.db.system_settings import get_setting, set_setting
from app.domain.tax_figures import (
    OPENFISCA_PARAMETERS,
    SHEETS,
    Figure,
    apply_figures,
    openfisca_figures,
    sheet_figures,
)
from app.domain.tax_rules import TaxRules, rules_for
from app.integrations import tax_sources
from app.schemas.tax import RuleFigure, TaxRulesRead

logger = get_logger(__name__)

REFRESH_EVERY = timedelta(hours=24)

# Chiffres présentés sur la page Fiscalité, dans l'ordre : valeur affichée -> clé du chiffre officiel qui la porte
DISPLAYED: tuple[tuple[str, str], ...] = (
    ("livret_a_ceiling", "livret_a_ceiling"), ("livret_a_rate", "livret_a_rate"),
    ("ldds_ceiling", "ldds_ceiling"), ("ldds_rate", "ldds_rate"),
    ("lep_ceiling", "lep_ceiling"), ("lep_rate", "lep_rate"),
    ("livret_jeune_ceiling", "livret_jeune_ceiling"), ("pea_ceiling", "pea_ceiling"),
    ("per_floor", "per_floor"), ("per_ceiling", "per_ceiling"),
    ("av_allowance_single", "av_allowance_single"), ("av_allowance_couple", "av_allowance_couple"),
    ("pfu_rate_dividends", "social_levies_rate"), ("pfu_rate_gains", "social_levies_rate"),
)


def _key(year: int) -> str:
    return f"tax_figures.{year}"


def _load(db: Session, year: int) -> tuple[datetime | None, dict[str, Figure]]:
    """Dernière lecture de l'année ; un contenu illisible vaut « rien » (les valeurs intégrées prennent le relais)."""
    raw = get_setting(db, _key(year))
    if not raw:
        return None, {}
    try:
        data: dict[str, Any] = json.loads(raw)
        figures = {key: Figure(float(f["value"]), f["source"], f["url"], f["published"]) for key, f in data["figures"].items()}
        return datetime.fromisoformat(data["checked_at"]), figures
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        logger.warning(f"Unreadable tax figures for {year}: {exc}")
        return None, {}


def _rules_with(year: int, figures: dict[str, Figure]) -> TaxRules:
    return apply_figures(rules_for(year), {key: figure.value for key, figure in figures.items()})


def current_rules(db: Session, year: int) -> TaxRules:
    """Règles de l'année, chiffres officiels compris quand ils ont été lus."""
    return _rules_with(year, _load(db, year)[1])


def default_gains_tax_pct(db: Session, year: int) -> float:
    """Impôt par défaut des simulateurs sur une plus-value, en % : le PFU de l'année."""
    return round(current_rules(db, year).pfu_rate_gains * 100, 2)


async def refresh_tax_figures(db: Session, *, force: bool = False) -> None:
    """Relit les sources une fois par jour. Une source en panne n'efface rien ; tout en panne : nouvel essai au passage suivant."""
    now = now_local()
    checked_at, known = _load(db, now.year)
    if not force and checked_at is not None and now - checked_at < REFRESH_EVERY:
        return
    rules = rules_for(now.year)
    read: dict[str, Figure] = {}
    for sheet, page in (await tax_sources.fetch_sheets(list(SHEETS))).items():
        read |= sheet_figures(sheet, page, rules)
    read |= openfisca_figures(await tax_sources.fetch_parameters(OPENFISCA_PARAMETERS), now.year)
    if not read:
        return
    figures = {key: figure._asdict() for key, figure in (known | read).items()}
    set_setting(db, _key(now.year), json.dumps({"checked_at": now.isoformat(), "figures": figures}))
    db.commit()


def describe_rules(db: Session, year: int) -> TaxRulesRead:
    """Barème de l'année tel qu'affiché : chaque chiffre avec sa source, ou signalé comme valeur intégrée."""
    checked_at, figures = _load(db, year)
    rules = _rules_with(year, figures)
    rows = []
    for key, source_key in DISPLAYED:
        value = getattr(rules, key)
        if value is None:
            continue
        figure = figures.get(source_key)
        rows.append(RuleFigure(
            key=key, value=value, official=figure is not None,
            url=figure.url if figure else None, published=figure.published if figure else None,
        ))
    return TaxRulesRead(year=year, checked_at=checked_at.date().isoformat() if checked_at else None, figures=rows)
