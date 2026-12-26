/** Récurrences suivies par la banque : réponses de `/recurring-transactions/expected`. */
import type { ApiResponse } from "@/lib/api/types"

type Expected = ApiResponse<"/recurring-transactions/expected", "get">
type Operation = Expected["questions"][number]
type Missing = Expected["missing"][number]

export const makeOperation = (over: Partial<Operation> = {}): Operation => ({
  recurring_id: 10, recurring_name: "Assurance auto", due_date: "2026-12-05", expected_amount: 42, currency: "EUR",
  transaction_id: 501, transaction_date: "2026-12-07", label: "PRLV SEPA MAIF 8842", amount: 42, amount_changed: false,
  can_update_amount: true, ...over,
})

export const makeMissing = (over: Partial<Missing> = {}): Missing => ({
  recurring_id: 11, recurring_name: "Loyer", due_date: "2026-12-01", expected_amount: 750, currency: "EUR",
  action_id: "recurring-missing-11-2026-12-01", ...over,
})

export const makeExpected = (over: Partial<Expected> = {}): Expected => ({
  tracked_recurring_ids: [], questions: [], missing: [], recognized: [], ...over,
})
