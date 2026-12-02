import { useEffect, useState } from "react"
import { getHealth } from "@/lib/api/settings"

// Identifiants publics de l'instance de démonstration (cf. infra/docker-compose.demo.yml)
export const DEMO_CREDENTIALS = { username: "demo", password: "demo" }

// /health est public : une seule requête par chargement de l'app
let demoPromise: Promise<boolean> | null = null

function fetchDemoMode(): Promise<boolean> {
  demoPromise ??= getHealth()
    .then((health) => !!health?.demo)
    .catch(() => false)
  return demoPromise
}

/** Vrai si le backend tourne en mode démo (données fictives, régénérées chaque jour). */
export function useDemoMode(): boolean {
  const [demo, setDemo] = useState(false)
  useEffect(() => {
    let alive = true
    fetchDemoMode().then((value) => alive && setDemo(value))
    return () => {
      alive = false
    }
  }, [])
  return demo
}
