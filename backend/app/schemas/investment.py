from pydantic import BaseModel, Field, computed_field

from app.core.time import NaiveUTCDatetime, end_of_today
from app.schemas.types import Amount, AmountOrZero, BoundedNaiveUTCDatetime, Quantity, not_null


class InvestmentTransactionBase(BaseModel):
    account_id: int
    date: BoundedNaiveUTCDatetime
    type: str
    amount: Amount
    currency: str = "EUR"
    original_amount: AmountOrZero | None = None
    note: str | None = None
    asset_class: str | None = None
    sector: str | None = None
    geographic_zone: str | None = None
    ticker: str | None = None
    isin: str | None = None
    quantity: Quantity | None = None
    unit_price: Quantity | None = None
    reference_price: Quantity | None = None
    price_currency: str | None = None
    fees: AmountOrZero | None = None
    withholding_tax: AmountOrZero | None = None
    reinvested: bool = False
    etf_profile_id: int | None = None
    is_transfer: bool = False
    is_transfer_ignored: bool = False
    linked_transaction_id: int | None = None


class InvestmentTransactionCreate(InvestmentTransactionBase):
    pass


class InvestmentTransactionRead(InvestmentTransactionBase):
    id: int
    reinvest_of_id: int | None = None
    recurring_transaction_id: int | None = None
    kept_as_cash: bool = False

    model_config = {"from_attributes": True}

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_upcoming(self) -> bool:
        """Opération datée après aujourd'hui : elle ne compte dans aucune position, espèce ni capital avant sa date."""
        return self.date >= end_of_today()


class InvestmentTransactionUpdate(BaseModel):
    date: BoundedNaiveUTCDatetime | None = None
    type: str | None = None
    amount: Amount | None = None
    currency: str | None = None
    note: str | None = None
    asset_class: str | None = None
    sector: str | None = None
    geographic_zone: str | None = None
    ticker: str | None = None
    isin: str | None = None
    quantity: Quantity | None = None
    unit_price: Quantity | None = None
    reference_price: Quantity | None = None
    price_currency: str | None = None
    fees: AmountOrZero | None = None
    withholding_tax: AmountOrZero | None = None
    reinvested: bool | None = None
    etf_profile_id: int | None = None
    is_transfer: bool | None = None
    is_transfer_ignored: bool | None = None
    linked_transaction_id: int | None = None
    kept_as_cash: bool | None = None

    _required = not_null("date", "type", "amount", "currency", "reinvested", "is_transfer", "is_transfer_ignored", "kept_as_cash")


class SecurityProposal(BaseModel):
    """Taille proposée pour relier un versement à un titre ; champs vides sans cours connu à sa date."""

    ticker: str
    quantity: float | None
    unit_price: float | None
    price_currency: str | None
    price_date: str | None


class BalanceSnapshotBase(BaseModel):
    account_id: int
    date: NaiveUTCDatetime
    current_value: float = Field(ge=0)
    note: str | None = None
    is_zero_point: bool = False


class BalanceSnapshotCreate(BalanceSnapshotBase):
    pass


class BalanceSnapshotRead(BalanceSnapshotBase):
    id: int

    model_config = {"from_attributes": True}


class BalanceSnapshotUpdate(BaseModel):
    date: NaiveUTCDatetime | None = None
    current_value: float | None = Field(default=None, ge=0)
    note: str | None = None
    is_zero_point: bool | None = None


class SetZeroPointRequest(BaseModel):
    account_id: int
    current_value: float | None = Field(default=None, ge=0)
    date: NaiveUTCDatetime | None = None
    note: str | None = None
