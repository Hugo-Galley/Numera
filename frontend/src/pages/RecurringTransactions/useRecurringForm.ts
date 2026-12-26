import { useEffect, useState } from "react"
import { describeForm, emptyForm, formErrors, withKind } from "./formModel"
import type { useRecurringState } from "./useRecurringState"

/** Formulaire de récurrence et vue des abonnements (dérivés de l'onglet secondaire). */
export function useRecurringForm(p: ReturnType<typeof useRecurringState>) {
  const { accounts, subsData, activeTab, subTab } = p
  const [formData, setFormData] = useState(() => emptyForm(accounts))

  // Formulaire ouvert avant l'arrivée des comptes : il reçoit le premier compte permis dès qu'ils sont là
  useEffect(() => {
    if (accounts.length > 0) setFormData(prev => (prev.account_id ? prev : withKind(prev, prev.kind, accounts)))
  }, [accounts])

  const formView = describeForm(formData, accounts)
  const missingFields = formErrors(formData, formView)

  useEffect(() => {
    // Mobile : garde l'onglet actif visible dans la liste d'onglets scrollable
    document.querySelector<HTMLElement>('[role="tab"][data-state="active"]')?.scrollIntoView({ inline: "center", block: "nearest" })
  }, [activeTab])

  const allSubs = subsData?.subscriptions || []
  // Onglet (`kind`), totaux et appartenance au total : calculés par le backend
  const activeSubs = allSubs.filter((s) => s.is_recurring_entity && s.kind === subTab)
  const potentialSubs = allSubs.filter((s) => !s.is_recurring_entity && s.kind === subTab)
  const countedSubs = activeSubs.filter((s) => s.in_kind_total)
  const monthlyTotal: number = subsData?.totals_by_kind?.[subTab]?.monthly ?? 0
  const annualTotal: number = subsData?.totals_by_kind?.[subTab]?.annual ?? 0
  const monthlyBreakdown = [...countedSubs].sort((a, b) => b.monthly_cost - a.monthly_cost)
  return { formData, setFormData, formView, missingFields, allSubs, activeSubs, potentialSubs, countedSubs, monthlyTotal, annualTotal, monthlyBreakdown }
}
