"""Simulateur « acheter ou louer » : aucune donnée en base, le calcul est dans `domain/buy_or_rent.py`."""
from dataclasses import asdict

from app.core.errors import BusinessRuleError
from app.core.i18n import tr
from app.domain.buy_or_rent import BuyOrRentInputs, compare_buy_or_rent
from app.schemas.buy_or_rent import BuyOrRentAssumptions, BuyOrRentQuery, BuyOrRentResult, YearPointRead


def simulate(query: BuyOrRentQuery) -> BuyOrRentResult:
    assumptions = BuyOrRentAssumptions(**query.model_dump())
    inputs = BuyOrRentInputs(**query.model_dump())
    try:
        result = compare_buy_or_rent(inputs)
    except ValueError as exc:
        raise BusinessRuleError(tr("errors.buy_or_rent_invalid")) from exc
    data = asdict(result)
    data["points"] = [YearPointRead(**p) for p in data["points"]]
    return BuyOrRentResult(assumptions=assumptions, **data)
