import { useRecurringState } from "./useRecurringState"
import { useRecurringForm } from "./useRecurringForm"
import { useRecurringActions } from "./useRecurringActions"
import { useExpectedActions, useExpectedData } from "./useExpectedRecurring"

/** Assemble l'état, les chargements et les actions de RecurringTransactions. */
export function useRecurringTransactions() {
  const recurringState = useRecurringState()
  const recurringForm = useRecurringForm({ ...recurringState })
  const expectedData = useExpectedData()
  const recurringActions = useRecurringActions({ ...recurringState, ...recurringForm, loadExpected: expectedData.loadExpected })
  const expectedActions = useExpectedActions(expectedData, recurringActions.loadData)
  return { ...recurringState, ...recurringForm, ...expectedData, ...recurringActions, ...expectedActions }
}

export type RecurringTransactionsCtx = ReturnType<typeof useRecurringTransactions>
