"""Modifications faites par un agent (token MCP avec droit d'écriture) : entrées fermées, journal et annulation.

Tout champ inconnu est refusé : l'agent ne peut toucher que ce qui est écrit ici, jamais le libellé bancaire."""
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.core.i18n import tr
from app.schemas.categorization_rule import CategorizationRuleCreate, CategorizationRuleUpdate
from app.schemas.category import CategoryCreate, CategoryUpdate
from app.schemas.merchant import MerchantAliasCreate, MerchantCreate, MerchantUpdate
from app.schemas.tag import TagCreate, TagUpdate
from app.schemas.types import MAX_ID, AmountOrZero, BoundedDatetime, not_null

MAX_BULK_IDS = 200

RowId = Annotated[int, Field(ge=1, le=MAX_ID)]


@dataclass(frozen=True)
class AgentIdentity:
    token_id: int
    name: str


class _Closed(BaseModel):
    """Corps fermé et non vide."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _not_empty(self) -> "_Closed":
        if not self.model_fields_set - {"ids"}:
            raise ValueError(tr("validation.nothing_to_change"))
        return self


class AgentTransactionUpdate(_Closed):
    date: BoundedDatetime | None = None
    type: str | None = None
    amount: AmountOrZero | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    category_id: RowId | None = None
    merchant_id: RowId | None = None
    tag_ids: list[RowId] | None = None
    note: str | None = Field(default=None, max_length=255)
    is_exceptional: bool | None = None

    _required = not_null("date", "type", "amount", "currency")


def _unique(ids: list[int]) -> list[int]:
    return list(dict.fromkeys(ids))


class AgentTransactionsUpdate(_Closed):
    """Lot : jamais de type, montant ni date (ils changent les soldes)."""

    ids: Annotated[list[RowId], Field(min_length=1, max_length=MAX_BULK_IDS), AfterValidator(_unique)]
    category_id: RowId | None = None
    merchant_id: RowId | None = None
    tag_ids: list[RowId] | None = None

    _required = not_null("category_id", "merchant_id", "tag_ids")


class AgentCategoryCreate(_Closed, CategoryCreate):
    pass


class AgentCategoryUpdate(_Closed, CategoryUpdate):
    _required = not_null("name", "type")


class AgentTagCreate(_Closed, TagCreate):
    pass


class AgentTagUpdate(_Closed, TagUpdate):
    _required = not_null("name")


class AgentMerchantCreate(_Closed, MerchantCreate):
    pass


class AgentMerchantUpdate(_Closed, MerchantUpdate):
    pass


class AgentAliasCreate(_Closed, MerchantAliasCreate):
    pass


class AgentRuleCreate(_Closed, CategorizationRuleCreate):
    pass


class AgentRuleUpdate(_Closed, CategorizationRuleUpdate):
    pass


class FieldChange(BaseModel):
    field: str
    before: Any = None  # valeur lisible : nom de la catégorie, pas son identifiant
    after: Any = None


class RowChangeRead(BaseModel):
    entity: str
    row_id: int
    label: str | None = None
    date: datetime | None = None
    currency: str | None = None
    created: bool
    fields: list[FieldChange]


class AgentEditResult(BaseModel):
    id: int | None  # numéro au journal ; None : simulation ou aucun effet
    dry_run: bool
    summary: str
    touched_transactions: int
    touched_rows: int
    changes: list[RowChangeRead]  # les premières seulement, `touched_rows` donne le compte


class AgentEditRead(BaseModel):
    id: int
    created_at: datetime
    token_name: str
    summary: str
    touched_transactions: int
    undone_at: datetime | None = None
    restored_rows: int | None = None
    skipped_rows: int | None = None


class AgentEditDetail(AgentEditRead):
    changes: list[RowChangeRead]


class AgentEditPage(BaseModel):
    items: list[AgentEditRead]
    total: int


class AgentEditUndo(BaseModel):
    ids: Annotated[list[RowId], Field(min_length=1, max_length=MAX_BULK_IDS), AfterValidator(_unique)]


class SkippedRow(BaseModel):
    entity: str
    label: str | None = None
    reason: str


class AgentEditUndoResult(BaseModel):
    restored: int
    skipped: list[SkippedRow]
