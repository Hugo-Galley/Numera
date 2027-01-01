export interface ExpenseRef {
  id: number
  account_id: number
  date: string
  label: string
  amount: number
}

export interface ClaimAllocation {
  id: number
  entree_id: number
  amount: number
  date: string | null
  label: string | null
  account_id: number | null
}

export interface Claim {
  id: number
  debtor: string
  expected_amount: number
  received: number
  remaining: number
  note: string | null
  created_at: string
  currency: string
  expense: ExpenseRef
  allocations: ClaimAllocation[]
}

export interface CurrencyDue {
  currency: string
  amount: number
}

export interface DebtorDue {
  debtor: string
  claims: number
  due: CurrencyDue[]
}

/** Restes dus : un montant par devise, jamais additionnés entre eux. */
export interface ReimbursementSummary {
  total_due: CurrencyDue[]
  debtors: DebtorDue[]
}

export interface ClaimCandidate {
  id: number
  account_id: number
  date: string
  label: string
  amount: number
  available: number
  day_gap: number
  debtor_match: boolean
}

/** Créances d'une dépense et total déclaré (backend : `GET /reimbursements/expenses/:id/claims`). */
export interface ExpenseClaims {
  expense_id: number
  amount: number
  declared: number
  undeclared: number
  claims: Claim[]
}

export interface EntryClaims {
  entree_id: number
  amount: number
  available: number
  open_claims: Claim[]
  allocations: { id: number; claim_id: number; amount: number; debtor: string }[]
}

export interface ReimbursableTransaction {
  id: number
  type: string
  merchant: string
  merchant_obj?: { name: string } | null
  date: string
  amount: number
  currency: string
}
