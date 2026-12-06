from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.i18n import tr
from app.domain.isin import is_valid_isin
from app.schemas.types import Amount, BoundedDatetime, Quantity


class PortfolioHoldingBase(BaseModel):
    account_id: int
    ticker: str
    isin: str | None = None
    asset_name: str
    quantity: Quantity
    buy_price_avg: Quantity | None = None
    currency: str = "EUR"
    etf_profile_id: int | None = None


class PortfolioHoldingCreate(PortfolioHoldingBase):
    cost_basis_eur: Quantity | None = None  # coût de revient EUR total de la ligne (prioritaire sur la conversion au taux du Point Zéro)


class PortfolioHoldingUpdate(BaseModel):
    ticker: str | None = None
    isin: str | None = None
    asset_name: str | None = None
    quantity: Quantity | None = None
    buy_price_avg: Quantity | None = None
    currency: str | None = None
    etf_profile_id: int | None = None
    pays_dividends: bool | None = None
    cost_basis_eur: Quantity | None = None
    held_for: str | None = Field(default=None, max_length=60)  # vide = à soi
    held_for_quantity: Quantity | None = None  # None = toute la position

    @field_validator("held_for")
    @classmethod
    def _clean_held_for(cls, value: str | None) -> str | None:
        return (value or "").strip() or None

    @field_validator("isin")
    @classmethod
    def _valid_isin(cls, value: str | None) -> str | None:
        """Vide : efface l'ISIN. Sinon un ISIN valide (format et clé de Luhn), en majuscules."""
        if value is None or not value.strip():
            return value
        cleaned = value.strip().upper()
        if not is_valid_isin(cleaned):
            raise ValueError(tr("validation.isin_invalid"))
        return cleaned


class PortfolioHoldingRead(PortfolioHoldingBase):
    id: int
    created_at: datetime
    updated_at: datetime

    # Dynamic live market fields
    current_price: float | None = None
    current_price_eur: float | None = None
    quote_currency: str | None = None
    price_date: str | None = None
    price_stale: bool = False
    current_value_eur: float | None = None
    weight_pct: float = 0.0  # part de current_value_eur dans les positions listées (même compte ou tous)
    total_invested_eur: float | None = None
    gain_eur: float | None = None
    gain_pct: float | None = None
    is_etf: bool = False
    isin_missing: bool = False  # ISIN à compléter à la main (une crypto n'en a pas)
    cost_basis_eur: float | None = None  # coût de revient EUR total de la position
    held_for: str | None = None  # nom du tiers à qui appartient la position (ou une partie)
    held_for_quantity: float | None = None

    # Dividendes (EUR) rattachés à ce titre
    pays_dividends: bool | None = None
    dividends_received_eur: float = 0.0
    dividends_12m_eur: float = 0.0
    last_dividend_date: str | None = None
    total_return_eur: float | None = None  # plus-value latente + dividendes reçus
    total_return_pct: float | None = None

    model_config = {"from_attributes": True}


class BaselineHoldingItem(BaseModel):
    ticker: str
    asset_name: str
    isin: str | None = None
    quantity: Quantity
    buy_price_avg: Quantity | None = None
    currency: str = "EUR"
    etf_profile_id: int | None = None
    cost_basis_eur: Quantity | None = None  # absent = on garde la valeur déjà saisie ; null = on l'efface


class BaselineInventoryRequest(BaseModel):
    account_id: int
    date: BoundedDatetime | None = None
    holdings: list[BaselineHoldingItem]


class BaselinePreviewLine(BaseModel):
    ticker: str
    quantity: Quantity
    buy_price_avg: Quantity | None = None
    currency: str = "EUR"
    current_price_eur: Quantity | None = None


class BaselinePreviewRequest(BaseModel):
    holdings: list[BaselinePreviewLine]


class BaselinePreviewLineRead(BaseModel):
    ticker: str
    value_eur: float
    source: str  # price (cours EUR) | cost (PRU converti) | none


class BaselinePreview(BaseModel):
    """Valeur EUR estimée d'un inventaire Point Zéro en cours de saisie (rien n'est enregistré)."""

    total_eur: float
    lines: list[BaselinePreviewLineRead]


class CostEstimateRead(BaseModel):
    ticker: str
    asset_name: str
    quantity: float
    currency: str
    current_cost: float | None = None
    estimate: float | None = None
    buys: int
    bought_quantity: float
    sold_quantity: float
    coverage: float | None = None
    first_buy: str | None = None
    method: str = "quantities"
    amount_only_buys: int = 0


class ApplyCostLine(BaseModel):
    ticker: str
    buy_price_avg: Amount


class ApplyCostsRequest(BaseModel):
    account_id: int
    items: list[ApplyCostLine]
