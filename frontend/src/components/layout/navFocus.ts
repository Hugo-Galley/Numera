import type { OnboardingFocus } from "@/providers/OnboardingProvider"

/** Section de l'onboarding dont dépend une entrée du menu ; absente = toujours visible. */
const REQUIRED_FOCUS: Record<string, OnboardingFocus> = {
  reports: "budget",
  recurring: "budget",
  reimbursements: "budget",
  savings: "savings",
  investments: "investments",
  tax: "investments",
}

/** Une entrée n'est masquée que si la section qui la porte a été décochée à l'onboarding. */
export function isNavItemVisible(name: string, focus: readonly OnboardingFocus[]): boolean {
  const required = REQUIRED_FOCUS[name]
  return !required || focus.includes(required)
}
