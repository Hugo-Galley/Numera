export interface Insight {
  type: "anomaly" | "positive" | "advice"
  title: string
  description: string
  severity: "low" | "medium" | "high"
  value?: number
}

export interface FlowBlock {
  amount: number
  percentage: number
  diff_prev_month: number
  diff_prev_month_pct: number
}

export interface MoneyFlow {
  income: number
  fixed_charges: FlowBlock
  variable_expenses: FlowBlock
  /** Mis de côté sur les livrets, net des retours : négatif si l'épargne a servi. */
  savings: FlowBlock
  investments: FlowBlock
  /** Reste sur le compte. */
  remainder: FlowBlock
}

export interface ReportCategory {
  id: number | null
  name: string
  total: number
  prev_total: number
  /** Écart avec le mois précédent. */
  diff: number
  icon?: string
  color?: string
}

export interface MonthlyReportData {
  month: number
  year: number
  income: number
  real_expenses: number
  savings_rate: number
  net_worth_change: number
  top_categories: ReportCategory[]
  comparison: {
    income_diff: number
    income_diff_pct: number
    expenses_diff: number
    expenses_diff_pct: number
  }
  insights: Insight[]
  exceptional_expenses: number
  real_expenses_excl_exceptional: number
  savings_rate_excl_exceptional: number
  /** Mis de côté (épargne + placements), calculé par l'API ; même valeur que `mis_de_cote` du budget. */
  set_aside: number
  money_flow?: MoneyFlow
}

export interface BudgetLine {
  category_id: number
  category_name: string
  monthly_limit: number | null
  monthly_spent: number
  monthly_ratio: number | null
}

export interface ClosureLite {
  year: number
  month: number
  unresolved_count: number
}
