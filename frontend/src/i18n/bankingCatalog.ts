import { useEffect, useState } from "react"
import i18n from "i18next"

let loading: Promise<void> | null = null

/** Catalogue de la connexion bancaire, chargé à la demande (Paramètres, en-tête d'un compte, page de retour) : hors du bundle d'entrée. */
export function loadBankingCatalog(): Promise<void> {
  loading ??= Promise.all([
    import("./locales/fr/banking.json"),
    import("./locales/en/banking.json"),
    import("./locales/es/banking.json"),
  ]).then(([fr, en, es]) => {
    i18n.addResourceBundle("fr", "banking", fr.default, true, true)
    i18n.addResourceBundle("en", "banking", en.default, true, true)
    i18n.addResourceBundle("es", "banking", es.default, true, true)
  })
  loading.catch(() => { loading = null }) // un échec réseau se retente au prochain affichage
  return loading
}

/** Vrai quand les textes de la connexion bancaire sont disponibles. */
export function useBankingCatalog(): boolean {
  const [ready, setReady] = useState(() => i18n.hasResourceBundle(i18n.language, "banking"))
  useEffect(() => {
    let active = true
    void loadBankingCatalog().then(() => { if (active) setReady(true) })
    return () => { active = false }
  }, [])
  return ready
}
