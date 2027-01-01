from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from app.core.i18n import tr
from app.domain.categorization import RuleDirection
from app.domain.finance import normalize_transaction_type


def _check_pattern(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(tr("validation.pattern_empty"))
    return value


def _unique(values: list[str]) -> list[str]:
    """Même texte à la casse près : un seul est gardé, le premier écrit."""
    return list({value.casefold(): value for value in reversed(values)}.values())[::-1]


def _check_type(value: str | None) -> str | None:
    """Type cible normalisé ; `Solde Initial` n'est jamais une cible de règle."""
    if value is None:
        return value
    try:
        normalized = normalize_transaction_type(value)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    if normalized == "Solde Initial":
        raise ValueError(tr("validation.initial_balance_rule_target"))
    return normalized


def _clean_name(value: str | None) -> str | None:
    return (value or "").strip() or None


Pattern = Annotated[str, Field(max_length=200), AfterValidator(_check_pattern)]
Patterns = Annotated[list[Pattern], Field(min_length=1, max_length=50), AfterValidator(_unique)]
TargetType = Annotated[str | None, AfterValidator(_check_type)]
DisplayName = Annotated[str | None, Field(max_length=120), AfterValidator(_clean_name)]


class CategorizationRuleBase(BaseModel):
    patterns: Patterns  # un seul suffit pour que la règle s'applique
    is_reimbursement: bool = False  # catégorie choisie selon le sens ; exclut catégorie, sens et type
    category_id: int | None = None
    direction: RuleDirection | None = None  # None = entrées et sorties
    transaction_type: TargetType = None  # None = ne change pas le type
    merchant_name: DisplayName = None
    priority: int = 0


class CategorizationRuleCreate(CategorizationRuleBase):
    pass


class CategorizationRuleUpdate(BaseModel):
    patterns: Patterns | None = None
    is_reimbursement: bool | None = None
    category_id: int | None = None
    direction: RuleDirection | None = None
    transaction_type: TargetType = None
    merchant_name: DisplayName = None
    priority: int | None = None


class CategorizationRuleRead(CategorizationRuleBase):
    id: int

    model_config = {"from_attributes": True}
