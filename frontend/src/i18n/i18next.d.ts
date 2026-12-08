import type { resources } from "./index"

// Clés de traduction typées : une faute de frappe dans `t("…")` fait échouer `tsc`
// (l'espace de noms `onboarding` est chargé à la demande : `onboardingCatalog.ts`)
declare module "i18next" {
  interface CustomTypeOptions {
    defaultNS: "common"
    resources: (typeof resources)["fr"] & { onboarding: typeof import("./locales/fr/onboarding.json") }
  }
}
