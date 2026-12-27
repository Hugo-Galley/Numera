import { format } from "date-fns"
import { isOneOf } from "@/lib/guards"
import type { Account, RecurringTransaction } from "./types"

/** Type choisi par l'utilisateur ; `auto` (modification seulement) = déduit par le backend. */
export const KINDS = ["subscriptions", "investments", "other"] as const
export const KIND_CHOICES = ["auto", ...KINDS] as const
export type KindChoice = (typeof KIND_CHOICES)[number]

/** Opérations d'un compte titres. */
export const SECURITY_TYPES = ["versement", "retrait", "dividende"] as const

const isSecurities = (account?: Account) => account?.type === "investissement"

/** Un abonnement n'est jamais prélevé sur un compte titres. */
export function allowedAccounts(kind: KindChoice, accounts: Account[]) {
  return kind === "subscriptions" ? accounts.filter((a) => !isSecurities(a)) : accounts
}

export function emptyForm(accounts: Account[], kind: KindChoice = "subscriptions") {
  const account = allowedAccounts(kind, accounts)[0]
  return {
    kind,
    account_id: account?.id.toString() || "",
    name: "",
    type: "Sortie",
    amount: "",
    currency: account?.currency || "EUR",
    category_id: "none",
    frequency: "monthly",
    day_of_month: "1",
    excluded_months: [] as number[],
    start_date: format(new Date(), "yyyy-MM-dd"),
    is_active: true,
    auto_generate: false,
    transfer_to_account_id: "none",
    transfer_credit_day: "",
    note: "",
    asset_class: "",
    sector: "",
    geographic_zone: "",
    ticker: "",
    isin: "",
    quantity: "",
    unit_price: "",
    whole_shares: false,
    etf_profile_id: null as number | null,
    logo: null as string | null,
  }
}

export type RecurringForm = ReturnType<typeof emptyForm>

/** Formulaire prérempli avec une récurrence existante. */
export function formFrom(tx: RecurringTransaction): RecurringForm {
  return {
    kind: tx.kind ?? "auto",
    account_id: tx.account_id.toString(),
    name: tx.name,
    type: tx.type,
    amount: tx.amount.toString(),
    currency: tx.currency,
    category_id: tx.category_id?.toString() || "none",
    frequency: tx.frequency,
    day_of_month: tx.day_of_month?.toString() || "1",
    excluded_months: tx.excluded_months || [],
    start_date: format(new Date(tx.start_date), "yyyy-MM-dd"),
    is_active: tx.is_active,
    auto_generate: tx.auto_generate,
    transfer_to_account_id: tx.transfer_to_account_id?.toString() || "none",
    transfer_credit_day: tx.transfer_credit_day?.toString() || "",
    note: tx.note || "",
    asset_class: tx.asset_class || "",
    sector: tx.sector || "",
    geographic_zone: tx.geographic_zone || "",
    ticker: tx.ticker || "",
    isin: tx.isin || "",
    quantity: tx.quantity != null ? tx.quantity.toString() : "",
    unit_price: tx.unit_price != null ? tx.unit_price.toString() : "",
    whole_shares: Boolean(tx.whole_shares),
    etf_profile_id: tx.etf_profile_id || null,
    logo: tx.logo || null,
  }
}

/** Change le type : le compte ne change que s'il n'est pas permis, le reste de la saisie est gardé. */
export function withKind(form: RecurringForm, kind: KindChoice, accounts: Account[]): RecurringForm {
  const allowed = allowedAccounts(kind, accounts)
  if (allowed.some((a) => a.id.toString() === form.account_id)) return { ...form, kind }
  const account = allowed[0]
  return { ...form, kind, account_id: account?.id.toString() || "", currency: account?.currency || form.currency }
}

function effectiveType(form: RecurringForm, onSecurities: boolean): string {
  if (form.kind === "subscriptions") return "Sortie"
  if (onSecurities) return isOneOf(SECURITY_TYPES, form.type) ? form.type : "versement"
  if (form.kind === "investments") return "Sortie"
  if (form.kind === "auto" && form.ticker) return form.type
  return isOneOf(SECURITY_TYPES, form.type) ? "Sortie" : form.type
}

/**
 * Ce que le type et le compte choisis rendent utile : valeurs réellement enregistrées et champs à montrer.
 * La saisie masquée reste dans le formulaire (revenir en arrière la retrouve), elle n'est juste pas envoyée.
 */
export function describeForm(form: RecurringForm, accounts: Account[]) {
  const accountOptions = allowedAccounts(form.kind, accounts)
  const account = accountOptions.find((a) => a.id.toString() === form.account_id)
  const onSecurities = isSecurities(account)
  const type = effectiveType(form, onSecurities)
  const showDestination = form.kind !== "subscriptions" && type === "Sortie" && !onSecurities
  const destinations = showDestination
    ? accounts.filter((a) => a.id.toString() !== form.account_id && !(form.kind === "other" && isSecurities(a)))
    : []
  const destination = destinations.find((a) => a.id.toString() === form.transfer_to_account_id)
  const transferToInvestment = isSecurities(destination)
  const showSecurities = form.kind === "auto"
    ? onSecurities || transferToInvestment || !!form.ticker
    : form.kind === "investments" && (onSecurities || transferToInvestment)
  return { accountOptions, account, onSecurities, type, showDestination, destinations, destination, transferToInvestment, showSecurities }
}

export type FormView = ReturnType<typeof describeForm>

/**
 * Compte relié à une banque : l'opération reçue fait foi, rien n'est généré (affichage seulement, la règle est celle du
 * backend, `tracked_rules`). La banque ne dit rien des titres achetés : sans virement, ils restent générés.
 */
export function isGenerationPaused(form: RecurringForm, view: FormView, linkedAccountIds: number[]): boolean {
  if (!view.account || !linkedAccountIds.includes(view.account.id) || isOneOf(SECURITY_TYPES, view.type)) return false
  return !(view.showSecurities && form.ticker.trim()) || !!view.destination
}

export type FormField = "name" | "amount" | "account" | "day"

/** Champs manquants ou invalides. */
export function formErrors(form: RecurringForm, view: FormView): FormField[] {
  const day = Number(form.day_of_month)
  const errors: FormField[] = []
  if (!form.name.trim()) errors.push("name")
  if (!(Number(form.amount) > 0)) errors.push("amount")
  if (!view.account) errors.push("account")
  if (!Number.isInteger(day) || day < 1 || day > 31) errors.push("day")
  return errors
}
