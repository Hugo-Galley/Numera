import { useEffect, useState } from "react"
import { getConnectionsSettings } from "@/lib/api/accounts"

/** Connexions automatiques (alpha) activées dans les Paramètres ; faux tant que la réponse n'est pas connue. */
export function useConnectionsEnabled(): boolean {
  const [enabled, setEnabled] = useState(false)
  useEffect(() => {
    let active = true
    getConnectionsSettings().then((settings) => { if (active) setEnabled(settings.enabled) }).catch(() => { if (active) setEnabled(false) })
    return () => { active = false }
  }, [])
  return enabled
}
