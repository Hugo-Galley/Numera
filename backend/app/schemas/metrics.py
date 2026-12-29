"""Réponses de `/analytics/{tags,expenses-by-category,category-spending,merchant-spending,month-comparison,top-merchants,account-flow-summary,kpi-history,timeseries,calendar}`."""
from datetime import date

from pydantic import BaseModel, Field

from app.domain.category_roles import CategoryRole
from app.schemas.common import VIEW_CURRENCY


class TagSpending(BaseModel):
    id: int
    name: str
    color: str | None
    total_eur: float


class CategoryRef(BaseModel):
    id: int | None
    name: str
    role: CategoryRole | None = None
    icon: str | None
    color: str | None
    monthly_limit: float | None
    annual_limit: float | None


class CategoryExpense(BaseModel):
    category: CategoryRef
    total: float
    percentage: float


class ComparisonPeriod(BaseModel):
    """Chiffres d'un mois tels que `/analytics/budget` les donne (revenus, dépenses réelles, épargne réalisée)."""

    month: int
    year: int
    income: float
    expenses: float
    savings: float


class ComparisonGap(BaseModel):
    diff: float  # période A − période B
    diff_pct: float | None  # par rapport à la valeur absolue de B ; None sans montant en B


class CategoryComparison(BaseModel):
    category: CategoryRef
    total_a: float
    total_b: float
    diff: float
    diff_pct: float | None


class MonthComparison(BaseModel):
    period_a: ComparisonPeriod
    period_b: ComparisonPeriod
    income: ComparisonGap
    expenses: ComparisonGap
    savings: ComparisonGap
    categories: list[CategoryComparison]  # écart décroissant


class ExpensesByCategory(BaseModel):
    month: int
    year: int
    base_currency: str = Field(description=VIEW_CURRENCY)
    total: float
    items: list[CategoryExpense]


class SpendingMonth(BaseModel):
    year: int
    month: int


class SpendingFigures(BaseModel):
    months: list[float | None]  # janvier à décembre de `year` ; None pour un mois à venir
    years: list[float]  # total de chaque année de `SpendingTotals.years`
    total: float  # total de `year`
    overall: float  # total depuis le début du suivi
    monthly_average: float | None  # sur les mois terminés de `year` ; None s'il n'y en a aucun
    percentage: float


class SpendingTotals(BaseModel):
    year: int
    base_currency: str = Field(description=VIEW_CURRENCY)
    current: SpendingMonth
    years: list[int]
    average_months: int
    month_totals: list[float | None]
    year_totals: list[float]
    total: float
    overall_total: float
    monthly_average: float | None


class CategorySpendingRow(SpendingFigures):
    category: CategoryRef


class CategorySpending(SpendingTotals):
    """Dépenses réelles par catégorie : chaque mois de `year` et le total de chaque année suivie."""

    items: list[CategorySpendingRow]  # la plus dépensière d'abord


class MerchantSpendingRow(SpendingFigures):
    merchant: str
    icon: str | None
    color: str | None


class PurchaseSummary(BaseModel):
    """Achats retenus depuis le début du suivi, toutes années confondues."""

    merchants: int
    purchases: int
    average_purchase: float | None
    first_purchase: date | None
    last_purchase: date | None


class MerchantSpending(SpendingTotals):
    """Dépenses réelles par marchand ; avec une recherche, tout (totaux et résumé compris) porte sur les marchands trouvés."""

    items: list[MerchantSpendingRow]  # le plus dépensier d'abord
    summary: PurchaseSummary
    hidden_subscriptions: float  # abonnements masqués, total de `year`


class MerchantTotal(BaseModel):
    merchant: str
    total: float


class TopMerchants(BaseModel):
    month: int
    year: int
    base_currency: str = Field(description=VIEW_CURRENCY)
    items: list[MerchantTotal]


class AccountFlowSummary(BaseModel):
    currency: str
    monthly_net_flow: float
    prev_monthly_net_flow: float
    monthly_variation: float | None
    avg_expense: float


class KpiHistoryPoint(BaseModel):
    month: int
    year: int
    label: str
    base_currency: str = Field(description=VIEW_CURRENCY)
    revenus: float
    interets: float
    depenses: float
    depenses_reelles: float
    investissements: float
    epargne: float
    epargne_flow: float
    cash_flow: float
    taux_epargne: float | None


class BalancePoint(BaseModel):
    account_id: int
    date: str
    running_balance: float


class MonthlyFlow(BaseModel):
    month: int
    income: float
    expense: float
    burn_rate: float


class SalaryPoint(BaseModel):
    month: int
    salary: float


class Timeseries(BaseModel):
    year: int
    account_id: int | None
    base_currency: str = Field(description=VIEW_CURRENCY)
    monthly_flows: list[MonthlyFlow]
    balance_points: list[BalancePoint]
    salary_series: list[SalaryPoint]


class CalendarEvent(BaseModel):
    """Transaction réelle, opération de placement ou occurrence projetée d'une récurrence."""

    id: str
    date: str
    name: str
    amount: float
    type: str
    category_id: int | None = None
    is_projected: bool
    is_upcoming: bool
    currency: str
    account_id: int
    running_balance: float | None = None
    recurring_id: int | None = None
    ticker: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    logo: str | None = None


class CalendarDailyBalance(BaseModel):
    date: str
    balance: float


class Calendar(BaseModel):
    month: int
    year: int
    events: list[CalendarEvent]
    daily_balances: list[CalendarDailyBalance]
