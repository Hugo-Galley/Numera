"""Simulateur « acheter ou louer » : aucune donnée en base, le calcul est dans `domain/buy_or_rent.py`."""
from dataclasses import asdict

from app.core.errors import BusinessRuleError
from app.core.i18n import tr
from app.core.time import today_local
from app.domain.buy_or_rent import BuyOrRentInputs, compare_buy_or_rent
from app.domain.tax_rules import default_gains_tax_pct
from app.schemas.buy_or_rent import BuyOrRentAssumptions, BuyOrRentQuery, BuyOrRentResult, YearPointRead


def simulate(query: BuyOrRentQuery) -> BuyOrRentResult:
    values = query.model_dump()
    if query.tax_pct is None:
        values["tax_pct"] = default_gains_tax_pct(today_local().year)
    assumptions = BuyOrRentAssumptions(**values)
    inputs = BuyOrRentInputs(**values)
    try:
        result = compare_buy_or_rent(inputs)
    except ValueError as exc:
        raise BusinessRuleError(tr("errors.buy_or_rent_invalid")) from exc
    data = asdict(result)
    data["points"] = [YearPointRead(**p) for p in data["points"]]
    return BuyOrRentResult(assumptions=assumptions, **data)
