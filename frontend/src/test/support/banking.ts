/** Données de test de la connexion bancaire (Enable Banking). */
import type { BankLink, BankSession } from "@/lib/api/banking"

/** Date naïve (UTC) dans `days` jours. */
export const inDays = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 19)

export const CONFIGURED = { app_id: "app-123", has_private_key: true, redirect_url: "https://numera.example/banking/callback", configured: true }

export const makeSession = (over: Partial<BankSession> = {}): BankSession => ({
  id: 3,
  aspsp_name: "Banque Test",
  country: "FR",
  valid_until: inDays(120),
  status: "active",
  accounts: [
    { uid: "uid-1", name: "Compte chèques", iban_hint: "FR76 •••• 1234", currency: "EUR", linked_account_id: 9 },
    { uid: "uid-2", name: "Livret A", iban_hint: "FR76 •••• 5678", currency: "EUR", linked_account_id: null },
  ],
  ...over,
})

export const makeLink = (over: Partial<BankLink> = {}): BankLink => ({
  account_id: 9,
  session_id: 3,
  account_uid: "uid-1",
  aspsp_name: "Banque Test",
  iban_hint: "FR76 •••• 1234",
  valid_until: inDays(120),
  last_sync_at: "2026-12-08T10:00:00",
  last_error: null,
  last_imported: 4,
  last_merged: 0,
  bank_balance: 1500,
  balance_gap: 0,
  ...over,
})

/** Remplace `window.location.assign` (redirection vers la banque) le temps d'un test. */
export function stubAssign() {
  const assign = vi.fn()
  vi.stubGlobal("location", { ...window.location, assign })
  return assign
}
