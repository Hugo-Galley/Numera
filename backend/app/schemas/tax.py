from typing import Literal

from pydantic import BaseModel, Field

Household = Literal["single", "couple"]


class TaxSettings(BaseModel):
    tmi_pct: float = 30.0
    prior_year_pro_income: float = 0.0
    household: Household = "single"
    gross_annual_salary: float = 0.0


class TaxSettingsUpdate(BaseModel):
    tmi_pct: float | None = Field(default=None, ge=0, le=45)
    prior_year_pro_income: float | None = Field(default=None, ge=0)
    household: Household | None = None
    gross_annual_salary: float | None = Field(default=None, ge=0)


class WrapperCard(BaseModel):
    kind: Literal["pea", "per", "cto", "assurance_vie", "livret_a", "livret_jeune", "pee", "ldds", "lep"]
    account_id: int
    account_name: str
    opened_at: str | None = None
    current: float | None = None
    ceiling: float | None = None
    remaining: float | None = None
    used_pct: float | None = None
    age_years: float | None = None
    milestone_years: int | None = None
    milestone_reached: bool | None = None
    milestone_date: str | None = None
    rate: float | None = None
    estimated_tax_saving: float | None = None
    allowance: float | None = None
    total_contributed: float | None = None
    blocked: float | None = None
    available: float | None = None
    next_unlock_date: str | None = None
    alerts: list[str] = []


class WrapperSuggestion(BaseModel):
    """Compte actif sans enveloppe dont le nom évoque une enveloppe connue."""
    account_id: int
    account_name: str
    kind: Literal["pea", "per", "cto", "assurance_vie", "livret_a", "livret_jeune", "pee", "ldds", "lep"]


class AllocationAdvice(BaseModel):
    """Étape de l'ordre de remplissage conseillé ; `account_id = None` = enveloppe à ouvrir."""
    rank: int
    kind: Literal["pea", "per", "cto", "assurance_vie", "livret_a", "livret_jeune", "ldds", "lep"]
    account_id: int | None = None
    account_name: str | None = None
    reason: str
    remaining: float | None = None


class RuleFigure(BaseModel):
    """Chiffre du barème : euros ou fraction (`*_rate*`) ; `official = False` = valeur intégrée, source pas encore lue."""
    key: str
    value: float
    official: bool
    url: str | None = None
    published: str | None = None


class TaxRulesRead(BaseModel):
    """Barème de l'année et date de la dernière lecture des sources officielles."""
    year: int
    checked_at: str | None = None
    figures: list[RuleFigure] = []


class KeyDate(BaseModel):
    """Prochaine échéance fiscale : ancienneté du PEA ou de l'assurance-vie, déblocage du PEE."""
    date: str
    event: Literal["pea_milestone", "av_milestone", "pee_unlock"]
    account_id: int
    account_name: str


class TaxOverview(BaseModel):
    year: int
    settings: TaxSettings
    wrappers: list[WrapperCard]
    suggestions: list[WrapperSuggestion] = []
    allocation_advice: list[AllocationAdvice] = []
    precaution_months: float | None = None
    next_key_date: KeyDate | None = None
    rules: TaxRulesRead


class CtoYearRow(BaseModel):
    account_id: int
    account_name: str
    dividends_gross_eur: float
    dividends_net_eur: float
    withholding_eur: float
    realized_eur: float
    proceeds_eur: float
    sales: int
    unknown_cost_sales: int


class AnnualReport(BaseModel):
    year: int
    pfu_rate_dividends: float
    pfu_rate_gains: float
    accounts: list[CtoYearRow]
    box_2dc: float
    box_3vg: float
    box_3vh: float
    estimated_pfu_eur: float
    warnings: list[str] = []
