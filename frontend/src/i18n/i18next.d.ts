import type frTools from "./locales/fr/tools.json"
import type { resources } from "./index"

// Clés de traduction typées : une faute de frappe dans `t("…")` fait échouer `tsc`
// (l'espace de noms `onboarding` est chargé à la demande : `onboardingCatalog.ts`)
declare module "i18next" {
  interface CustomTypeOptions {
    defaultNS: "common"
    resources: (typeof resources)["fr"] & {
      tools: typeof frTools // `tools` et `onboarding` sont chargés à la demande (hors de `resources`)
      onboarding: typeof import("./locales/fr/onboarding.json")
      banking: typeof import("./locales/fr/banking.json") // chargé à la demande : `bankingCatalog.ts`
    }
  }
}
