import type { AnnualReport, TaxOverview, WrapperCard } from "@/pages/Tax/types"

/** Enveloppe vide, surchargée champ par champ. */
export const makeCard = (over: Partial<WrapperCard> & Pick<WrapperCard, "kind" | "account_id" | "account_name">): WrapperCard => ({
  opened_at: null, current: null, ceiling: null, remaining: null, used_pct: null, age_years: null, milestone_years: null,
  milestone_reached: null, milestone_date: null, rate: null, estimated_tax_saving: null, allowance: null, total_contributed: null,
  blocked: null, available: null, next_unlock_date: null, alerts: [], ...over,
})

export const makeOverview = (over: Partial<TaxOverview> = {}): TaxOverview => ({
  year: 2026, wrappers: [], suggestions: [], allocation_advice: [], precaution_months: null, next_key_date: null,
  settings: { tmi_pct: 30, prior_year_pro_income: 0, household: "single", gross_annual_salary: 0 },
  rules: { year: 2026, checked_at: null, figures: [] },
  ...over,
})

export const makeReport = (over: Partial<AnnualReport> = {}): AnnualReport => ({
  year: 2026, pfu_rate_dividends: 0.314, pfu_rate_gains: 0.314, accounts: [], box_2dc: 0, box_3vg: 0, box_3vh: 0, estimated_pfu_eur: 0, warnings: [], ...over,
})
