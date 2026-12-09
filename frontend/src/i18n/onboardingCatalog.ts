import { useEffect, useState } from "react"
import i18n from "i18next"

let loading: Promise<void> | null = null

/** Catalogue de l'onboarding, chargé à la demande (il ne sert qu'à l'assistant et à sa carte des Paramètres : hors du bundle d'entrée). */
export function loadOnboardingCatalog(): Promise<void> {
  loading ??= Promise.all([
    import("./locales/fr/onboarding.json"),
    import("./locales/en/onboarding.json"),
    import("./locales/es/onboarding.json"),
  ]).then(([fr, en, es]) => {
    i18n.addResourceBundle("fr", "onboarding", fr.default, true, true)
    i18n.addResourceBundle("en", "onboarding", en.default, true, true)
    i18n.addResourceBundle("es", "onboarding", es.default, true, true)
  })
  return loading
}

/** Vrai quand les textes de l'onboarding sont disponibles. */
export function useOnboardingCatalog(): boolean {
  const [ready, setReady] = useState(() => i18n.hasResourceBundle(i18n.language, "onboarding"))
  useEffect(() => {
    let active = true
    void loadOnboardingCatalog().then(() => { if (active) setReady(true) })
    return () => { active = false }
  }, [])
  return ready
}
