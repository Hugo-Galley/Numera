import type { BankLink, BankSession } from "@/lib/api/banking"

/** Tonalité d'une pastille d'état : gris non connecté, vert OK, ambre à vérifier, rouge expiré. */
export type SyncTone = "off" | "ok" | "warn" | "bad"

/** Échéance proche : un consentement qui expire dans moins de 7 jours passe en ambre. */
const SOON_DAYS = 7
const DAY_MS = 86_400_000

/** Date du backend : naïve en UTC (comme `last_sync_at` des connexions crypto) ; un fuseau explicite est respecté. */
export const parseUtc = (value: string) => new Date(/(Z|[+-]\d\d:?\d\d)$/i.test(value) ? value : `${value}Z`)

/** Jours restants avant l'échéance du consentement (arrondi au jour supérieur, négatif ou nul si expiré). */
export const daysLeft = (validUntil: string, now = Date.now()) => Math.ceil((parseUtc(validUntil).getTime() - now) / DAY_MS)

/** État d'un consentement (banque connectée) d'après son statut et son échéance. */
export function sessionTone(session: Pick<BankSession, "status" | "valid_until">): SyncTone {
  if (session.status === "expired" || session.status === "revoked") return "bad"
  const days = daysLeft(session.valid_until)
  if (days <= 0) return "bad"
  return session.status === "pending" || days < SOON_DAYS ? "warn" : "ok"
}

/** État d'un compte lié : expiré en rouge ; erreur, écart de solde (servi par le backend) ou échéance proche en ambre. */
export function linkTone(link: BankLink | null): SyncTone {
  if (!link) return "off"
  const days = daysLeft(link.valid_until)
  if (days <= 0) return "bad"
  return link.last_error || (link.balance_gap ?? 0) !== 0 || days < SOON_DAYS ? "warn" : "ok"
}

export const TONE_TEXT: Record<SyncTone, string> = { off: "text-slate-500", ok: "text-emerald-700", warn: "text-amber-700", bad: "text-rose-700" }
