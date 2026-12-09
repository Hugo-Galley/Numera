import { createContext, useCallback, useContext, useEffect, useEffectEvent, useMemo, useRef, useState, type ReactNode } from "react"
import { useLocation, useNavigate } from "react-router-dom"
import { getOnboarding, putOnboarding } from "@/lib/api/settings"
import { logger } from "@/lib/logger"
import type { ApiBody, ApiResponse } from "@/lib/api/types"

export type OnboardingState = ApiResponse<"/onboarding", "get">
export type OnboardingFocus = OnboardingState["focus"][number]

interface OnboardingContextType {
  state: OnboardingState | null
  /** Sections suivies : toutes tant que l'état n'est pas chargé (rien n'est masqué à tort). */
  focus: readonly OnboardingFocus[]
  refresh: () => Promise<void>
  update: (changes: ApiBody<"/onboarding", "put">) => Promise<void>
}

const ALL_FOCUS: readonly OnboardingFocus[] = ["budget", "investments", "loans", "savings"]
const fallback: OnboardingContextType = { state: null, focus: ALL_FOCUS, refresh: async () => {}, update: async () => {} }

const OnboardingContext = createContext<OnboardingContextType>(fallback)

/** État de l'onboarding (persisté côté serveur). Sans fournisseur : tout est suivi, rien ne s'impose. */
export function useOnboarding(): OnboardingContextType {
  return useContext(OnboardingContext)
}

export function OnboardingProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<OnboardingState | null>(null)

  const refresh = useCallback(async () => {
    try {
      setState(await getOnboarding())
    } catch (error) {
      // Échec de lecture : on ne bloque jamais l'application, l'onboarding ne s'impose pas
      logger.error("Failed to fetch onboarding state:", error)
    }
  }, [])

  const update = useCallback(async (changes: ApiBody<"/onboarding", "put">) => {
    setState(await putOnboarding(changes))
  }, [])

  const load = useEffectEvent(() => { void refresh() })
  useEffect(() => { load() }, [])

  const value = useMemo(() => ({ state, focus: state?.focus ?? ALL_FOCUS, refresh, update }), [state, refresh, update])
  return (
    <OnboardingContext.Provider value={value}>
      <OnboardingRedirect state={state} />
      {children}
    </OnboardingContext.Provider>
  )
}

/** Premier lancement (aucun compte, onboarding ni terminé ni passé) : une seule redirection par ouverture de l'app. */
function OnboardingRedirect({ state }: { state: OnboardingState | null }) {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const redirected = useRef(false)

  useEffect(() => {
    if (!state?.show_on_start || redirected.current) return
    redirected.current = true
    if (pathname !== "/onboarding") navigate("/onboarding", { replace: true })
  }, [state, pathname, navigate])

  return null
}
