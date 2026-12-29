from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field

from app.core.time import end_of_today
from app.schemas.category import CategoryRead
from app.schemas.merchant import MerchantRead
from app.schemas.tag import TagRead
from app.schemas.types import Amount, AmountOrZero, BoundedDatetime, not_null


class TransactionBase(BaseModel):
    account_id: int
    date: BoundedDatetime
    type: str
    merchant: str = Field(min_length=1, max_length=120)
    merchant_id: int | None = None
    category_id: int | None = None
    amount: AmountOrZero
    currency: str = "EUR"
    original_amount: AmountOrZero | None = None
    note: str | None = None
    is_recurring: bool = False
    recurring_transaction_id: int | None = None
    is_transfer: bool = False
    is_transfer_ignored: bool = False
    linked_transaction_id: int | None = None
    linked_investment_transaction_id: int | None = None
    custom_icon: str | None = None
    custom_color: str | None = None
    is_exceptional: bool = False


class TransactionCreate(TransactionBase):
    tag_ids: list[int] | None = None
    # Saisie d'une opération déjà reçue de la banque (`GET /transactions/bank-match`) : `merge_into_id` complète cette
    # ligne bancaire au lieu d'en créer une ; `ignore_bank_match` crée la ligne, que la synchro ne rapprochera jamais
    merge_into_id: int | None = None
    ignore_bank_match: bool = False


class TransactionUpdate(BaseModel):
    date: BoundedDatetime | None = None
    type: str | None = None
    merchant: str | None = Field(default=None, min_length=1, max_length=120)
    merchant_id: int | None = None
    category_id: int | None = None
    amount: AmountOrZero | None = None
    currency: str | None = None
    note: str | None = None
    is_recurring: bool | None = None
    recurring_transaction_id: int | None = None
    is_transfer_ignored: bool | None = None
    custom_icon: str | None = None
    custom_color: str | None = None
    is_exceptional: bool | None = None
    tag_ids: list[int] | None = None

    _required = not_null("date", "type", "merchant", "amount", "currency", "is_recurring", "is_transfer_ignored")


class TransactionBulkDelete(BaseModel):
    ids: list[int]


class TransactionBulkDeleteResult(BaseModel):
    deleted: int


class TransactionBulkUpdate(BaseModel):
    ids: list[int]
    category_id: int | None = None
    merchant_id: int | None = None
    is_recurring: bool | None = None
    type: str | None = None
    merchant: str | None = None
    tag_ids: list[int] | None = None


class TransactionSplitItem(BaseModel):
    category_id: int
    amount: Amount
    note: str | None = Field(default=None, max_length=255)


class TransactionSplitsUpdate(BaseModel):
    """Liste vide = annuler le découpage."""
    items: list[TransactionSplitItem]


class TransactionSplitRead(BaseModel):
    id: int
    category_id: int | None = None
    amount: float
    note: str | None = None
    category: CategoryRead | None = None

    model_config = {"from_attributes": True}


class TransactionRead(TransactionBase):
    id: int
    month_label: str
    running_balance: float
    is_subscription_ignored: bool = False
    is_transfer: bool = False
    is_transfer_ignored: bool = False
    linked_transaction_id: int | None = None
    linked_investment_transaction_id: int | None = None
    link_origin: str | None = None
    transfer_rule_id: int | None = None
    transfer_credit_due: datetime | None = None
    recurring_logo: str | None = None
    benefit_id: int | None = None
    is_provisional: bool = False
    linked_account_id: int | None = None
    reimbursement_offset: float = 0.0
    reimbursement_expected: float = 0.0
    has_claims: bool = False
    category: CategoryRead | None = None
    merchant_obj: MerchantRead | None = Field(None, alias="merchant_obj")
    tags: list[TagRead] = []
    splits: list[TransactionSplitRead] = []
    # Liste filtrée (`GET /transactions`) : montant net retenu par le filtre (part de la catégorie filtrée d'une
    # dépense découpée, remboursements déduits) ; la somme des lignes donne le total de `/transactions/total`
    net_share: float | None = None
    # Synchro bancaire : référence de la banque ; `bank_merge` = côté banque d'une ligne rapprochée d'une saisie
    # (libellé, date…) ; `possible_duplicate_of_id` = saisie que cette opération bancaire double peut-être
    external_ref: str | None = None
    bank_merge: dict[str, Any] | None = None
    possible_duplicate_of_id: int | None = None
    # `note` garde aussi le libellé recopié par l'import ; `own_note` = seulement ce que l'utilisateur a écrit,
    # `bank_labels` = libellés bruts du relevé sans répétition (`domain/transaction_labels.py`)
    own_note: str | None = None
    bank_labels: list[str] = []

    model_config = {"from_attributes": True, "populate_by_name": True}

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_upcoming(self) -> bool:
        """Saisie datée après aujourd'hui : elle ne compte dans aucun solde ni total avant sa date."""
        return self.date >= end_of_today()


class TransferCandidate(BaseModel):
    sortie_id: int
    other_id: int
    type: str  # regular | investment
    account_id: int
    date: datetime
    amount: float
    currency: str
    label: str | None = None
    day_gap: int
    amount_gap_pct: float


class TransferCounterpartCreate(BaseModel):
    account_id: int
    date: BoundedDatetime | None = None
    amount: Amount | None = None  # devise du compte de destination


class TransferCounterpartRead(BaseModel):
    id: int
    type: str  # regular | investment


class TransactionsTotal(BaseModel):
    """Nombre et total net (remboursements déduits) des transactions d'un filtre, sans limite de page."""
    count: int
    total: float
    currency: str | None = None  # devise commune des comptes filtrés ; None si plusieurs (total non additionnable)


class BankMatchRead(BaseModel):
    """Opération bancaire que la saisie décrite recouvre : `sure` → fusion directe, `doubt` → demander."""
    confidence: Literal["sure", "doubt", "none"]
    candidate: TransactionRead | None = None
