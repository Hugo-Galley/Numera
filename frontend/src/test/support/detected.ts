/** Dépense récurrente repérée, pas encore confirmée (`detected` de `/analytics/subscriptions`). */
import type { DetectedSubscription } from "@/components/recurring/detected"

export const makeDetected = (over: Partial<DetectedSubscription> = {}): DetectedSubscription => ({
  key: "3-abc", account_id: 3, account_name: "Courant", name: "Spotify", amount: 10.99, currency: "EUR", amount_varies: false,
  frequency: "monthly", occurrences: 3, last_date: "2026-12-05", category_name: "Loisirs", ...over,
})
