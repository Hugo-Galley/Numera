import { useEffect, useState } from "react"
import { getLogosSecurities } from "@/lib/api/settings"
import { logger } from "@/lib/logger"

type Security = { ticker: string; name: string; isin: string }

const BATCH_SIZE = 20 // plafond de GET /logos/securities
const TEXT_MAX = 200

// Réponses de la session (null : pas de logo) et demandes en cours, partagées par tous les logos de l'écran
const known = new Map<string, string | null>()
const pending = new Map<string, Promise<string | null>>()
let queue: { key: string; security: Security; resolve: (ref: string | null) => void }[] = []

async function sendBatch(batch: typeof queue) {
  let refs: (string | null)[] | null = null
  try {
    const query = new URLSearchParams()
    for (const { security } of batch) {
      query.append("ticker", security.ticker)
      query.append("name", security.name)
      query.append("isin", security.isin)
    }
    refs = (await getLogosSecurities(`?${query}`)).refs
  } catch (err) {
    logger.warn("Logos de titres indisponibles", err)
  }
  batch.forEach(({ key, resolve }, i) => {
    const ref = refs?.[i] ?? null
    if (refs) known.set(key, ref) // échec de la requête : rien de retenu, nouvel essai au prochain montage
    pending.delete(key)
    resolve(ref)
  })
}

function flush() {
  const waiting = queue
  queue = []
  for (let i = 0; i < waiting.length; i += BATCH_SIZE) void sendBatch(waiting.slice(i, i + BATCH_SIZE))
}

/** Les demandes d'un même rendu partent ensemble. */
function request(key: string, security: Security): Promise<string | null> {
  const current = pending.get(key)
  if (current) return current
  const answer = new Promise<string | null>((resolve) => {
    if (queue.length === 0) queueMicrotask(flush)
    queue.push({ key, security, resolve })
  })
  pending.set(key, answer)
  return answer
}

/** Référence du logo d'un titre, cherchée par le backend (`null` : inconnue, absente ou `enabled` faux). */
export function useSecurityLogo(enabled: boolean, rawTicker?: string | null, rawName?: string | null, rawIsin?: string | null): string | null {
  // L'API renvoie `null` (pas `undefined`) pour un champ absent, comme l'ISIN d'une crypto
  const ticker = rawTicker ?? ""
  const name = rawName ?? ""
  const isin = rawIsin ?? ""
  const key = enabled && (ticker || name || isin) ? JSON.stringify([ticker, name, isin]) : null
  const [answer, setAnswer] = useState<{ key: string; ref: string | null } | null>(null)

  useEffect(() => {
    if (!key || known.has(key)) return
    let cancelled = false
    const security = { ticker: ticker.slice(0, TEXT_MAX), name: name.slice(0, TEXT_MAX), isin: isin.slice(0, TEXT_MAX) }
    void request(key, security).then((ref) => {
      if (!cancelled) setAnswer({ key, ref })
    })
    return () => {
      cancelled = true
    }
  }, [key, ticker, name, isin])

  if (!key) return null
  return known.get(key) ?? (answer?.key === key ? answer.ref : null)
}
