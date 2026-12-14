/** Connexion bancaire Enable Banking (DSP2, lecture seule) : réglages, banques, consentements, liens compte ↔ compte bancaire.
 * Une fonction par route. Types locaux : ces routes ne figurent pas encore dans `generated/schema.d.ts` (à remplacer par
 * `ApiResponse` / `ApiBody` au prochain `make api-contract`). */
import { api } from "@/lib/api"
import type { Id } from "./types"

export type BankingSettings = { app_id: string | null; has_private_key: boolean; redirect_url: string; configured: boolean }
export type BankingSettingsUpdate = { app_id: string; private_key?: string; current_password: string; code?: string }
export type Aspsp = { name: string; country: string; logo: string; maximum_consent_validity: number }
export type BankSessionStatus = "active" | "expired" | "revoked" | "pending"
export type BankAccount = { uid: string; name: string; iban_hint: string; currency: string; linked_account_id: number | null }
export type BankSession = { id: number; aspsp_name: string; country: string; valid_until: string; status: BankSessionStatus; accounts: BankAccount[] }
export type BankLink = {
  account_id: number
  session_id: number
  account_uid: string
  aspsp_name: string
  iban_hint: string
  valid_until: string
  last_sync_at: string | null
  last_error: string | null
  last_imported: number
  /** Opérations bancaires rapprochées d'une saisie à la dernière synchro. */
  last_merged: number
  bank_balance: number | null
  balance_gap: number | null
}

/** GET /banking/settings */
export const getBankingSettings = () => api.get<BankingSettings>(`/banking/settings`)

/** PUT /banking/settings */
export const putBankingSettings = (body: BankingSettingsUpdate) => api.put<BankingSettings>(`/banking/settings`, body)

/** GET /banking/aspsps (`query` : « ?country=FR ») */
export const getBankingAspsps = (query = "") => api.get<Aspsp[]>(`/banking/aspsps${query}`)

/** POST /banking/authorize → adresse de la banque où envoyer le navigateur */
export const postBankingAuthorize = (body: { aspsp_name: string; country: string; renew_session_id?: number }) =>
  api.post<{ url: string }>(`/banking/authorize`, body)

/** POST /banking/sessions (retour de la banque : `code` et `state`) */
export const postBankingSessions = (body: { code: string; state: string }) => api.post<BankSession>(`/banking/sessions`, body)

/** GET /banking/sessions */
export const getBankingSessions = () => api.get<BankSession[]>(`/banking/sessions`)

/** DELETE /banking/sessions/:id */
export const deleteBankingSessionsById = (id: Id) => api.delete<void>(`/banking/sessions/${id}`)

/** GET /banking/links */
export const getBankingLinks = () => api.get<BankLink[]>(`/banking/links`)

/** PUT /banking/links/:account_id */
export const putBankingLinksById = (id: Id, body: { session_id: number; account_uid: string }) => api.put<BankLink>(`/banking/links/${id}`, body)

/** DELETE /banking/links/:account_id */
export const deleteBankingLinksById = (id: Id) => api.delete<void>(`/banking/links/${id}`)

/** POST /banking/links/:account_id/sync */
export const postBankingLinksSync = (id: Id) => api.post<BankLink>(`/banking/links/${id}/sync`)
