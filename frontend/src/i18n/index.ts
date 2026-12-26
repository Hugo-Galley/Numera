import { isOneOf } from "@/lib/guards"
import i18n from "i18next"
import { initReactI18next } from "react-i18next"
import { safeStorage } from "@/lib/storage"
// Les trois langues d'un domaine se suivent : leurs clés identiques tiennent dans la fenêtre de gzip (32 Ko), ce qui allège
// nettement le chunk d'entrée. Garder cet ordre en ajoutant un domaine ou une langue.
import frAccounts from "./locales/fr/accounts.json"
import enAccounts from "./locales/en/accounts.json"
import esAccounts from "./locales/es/accounts.json"
import frAuth from "./locales/fr/auth.json"
import enAuth from "./locales/en/auth.json"
import esAuth from "./locales/es/auth.json"
import frImport from "./locales/fr/import.json"
import enImport from "./locales/en/import.json"
import esImport from "./locales/es/import.json"
import frLoans from "./locales/fr/loans.json"
import enLoans from "./locales/en/loans.json"
import esLoans from "./locales/es/loans.json"
import frAccountDetail from "./locales/fr/accountDetail.json"
import enAccountDetail from "./locales/en/accountDetail.json"
import esAccountDetail from "./locales/es/accountDetail.json"
import frTransactions from "./locales/fr/transactions.json"
import enTransactions from "./locales/en/transactions.json"
import esTransactions from "./locales/es/transactions.json"
import frInvestments from "./locales/fr/investments.json"
import enInvestments from "./locales/en/investments.json"
import esInvestments from "./locales/es/investments.json"
import frOmnibox from "./locales/fr/omnibox.json"
import enOmnibox from "./locales/en/omnibox.json"
import esOmnibox from "./locales/es/omnibox.json"
import frSavings from "./locales/fr/savings.json"
import enSavings from "./locales/en/savings.json"
import esSavings from "./locales/es/savings.json"
import frRecurring from "./locales/fr/recurring.json"
import enRecurring from "./locales/en/recurring.json"
import esRecurring from "./locales/es/recurring.json"
import frReimbursements from "./locales/fr/reimbursements.json"
import enReimbursements from "./locales/en/reimbursements.json"
import esReimbursements from "./locales/es/reimbursements.json"
import frMonth from "./locales/fr/month.json"
import enMonth from "./locales/en/month.json"
import esMonth from "./locales/es/month.json"
import frClassement from "./locales/fr/classement.json"
import enClassement from "./locales/en/classement.json"
import esClassement from "./locales/es/classement.json"
import frAudit from "./locales/fr/audit.json"
import enAudit from "./locales/en/audit.json"
import esAudit from "./locales/es/audit.json"
import frTax from "./locales/fr/tax.json"
import enTax from "./locales/en/tax.json"
import esTax from "./locales/es/tax.json"
import frWrapped from "./locales/fr/wrapped.json"
import enWrapped from "./locales/en/wrapped.json"
import esWrapped from "./locales/es/wrapped.json"
import frEtfSheet from "./locales/fr/etfSheet.json"
import enEtfSheet from "./locales/en/etfSheet.json"
import esEtfSheet from "./locales/es/etfSheet.json"
import frCommon from "./locales/fr/common.json"
import enCommon from "./locales/en/common.json"
import esCommon from "./locales/es/common.json"
import frDashboard from "./locales/fr/dashboard.json"
import enDashboard from "./locales/en/dashboard.json"
import esDashboard from "./locales/es/dashboard.json"
import frNav from "./locales/fr/nav.json"
import enNav from "./locales/en/nav.json"
import esNav from "./locales/es/nav.json"
import frSettings from "./locales/fr/settings.json"
import enSettings from "./locales/en/settings.json"
import esSettings from "./locales/es/settings.json"
import { resetApiCache } from "@/lib/apiCache"

export const LANGUAGES = ["fr", "en", "es"] as const
export type Language = (typeof LANGUAGES)[number]

const STORAGE_KEY = "language"

/** Un catalogue (JSON) par domaine ; le français est la référence, les autres langues doivent avoir les mêmes clés. */
export const resources = {
  fr: { common: frCommon, accounts: frAccounts, accountDetail: frAccountDetail, import: frImport, loans: frLoans, transactions: frTransactions, investments: frInvestments, omnibox: frOmnibox, savings: frSavings, recurring: frRecurring, reimbursements: frReimbursements, month: frMonth, classement: frClassement, audit: frAudit, tax: frTax, wrapped: frWrapped, etfSheet: frEtfSheet, nav: frNav, auth: frAuth, settings: frSettings, dashboard: frDashboard },
  en: { common: enCommon, accounts: enAccounts, accountDetail: enAccountDetail, import: enImport, loans: enLoans, transactions: enTransactions, investments: enInvestments, omnibox: enOmnibox, savings: enSavings, recurring: enRecurring, reimbursements: enReimbursements, month: enMonth, classement: enClassement, audit: enAudit, tax: enTax, wrapped: enWrapped, etfSheet: enEtfSheet, nav: enNav, auth: enAuth, settings: enSettings, dashboard: enDashboard },
  es: { common: esCommon, accounts: esAccounts, accountDetail: esAccountDetail, import: esImport, loans: esLoans, transactions: esTransactions, investments: esInvestments, omnibox: esOmnibox, savings: esSavings, recurring: esRecurring, reimbursements: esReimbursements, month: esMonth, classement: esClassement, audit: esAudit, tax: esTax, wrapped: esWrapped, etfSheet: esEtfSheet, nav: esNav, auth: esAuth, settings: esSettings, dashboard: esDashboard },
} as const

/** Catalogue des Outils (prévision, FIRE, simulateurs, salaire) : le plus volumineux et le seul chargé à la demande,
 *  un import dynamique par langue, pour ne pas alourdir le chunk d'entrée (budget de bundle). */
const TOOLS_NS = "tools"
const toolsLoaders: Record<Language, () => Promise<{ default: object }>> = {
  fr: () => import("./locales/fr/tools.json"),
  en: () => import("./locales/en/tools.json"),
  es: () => import("./locales/es/tools.json"),
}
const toolsLoading = new Map<Language, Promise<void>>()

/** Vrai quand le catalogue des Outils de cette langue est enregistré (aucune attente à prévoir). */
export const isToolsCatalogLoaded = (language: Language) => i18n.hasResourceBundle(language, TOOLS_NS)

/** Charge une seule fois le catalogue des Outils de la langue donnée. */
export function loadToolsCatalog(language: Language): Promise<void> {
  const known = toolsLoading.get(language)
  if (known) return known
  const loading = toolsLoaders[language]().then((module) => {
    i18n.addResourceBundle(language, TOOLS_NS, module.default, true, true)
  })
  loading.catch(() => toolsLoading.delete(language)) // un échec réseau se retente au prochain essai
  toolsLoading.set(language, loading)
  return loading
}

const isLanguage = (value: unknown): value is Language => typeof value === "string" && isOneOf(LANGUAGES, value)

/** Langue enregistrée sur cet appareil, sinon celle du navigateur si elle est prise en charge, par défaut l'anglais. */
export function detectLanguage(): Language {
  const saved = safeStorage.getItem(STORAGE_KEY)
  if (isLanguage(saved)) return saved
  const browser = typeof navigator === "undefined" ? "" : navigator.language
  const code = browser.toLowerCase().slice(0, 2)
  return isLanguage(code) ? code : "en"
}

void i18n.use(initReactI18next).init({
  resources,
  lng: detectLanguage(),
  fallbackLng: "fr",
  defaultNS: "common",
  ns: [...Object.keys(resources.fr), TOOLS_NS],
  interpolation: { escapeValue: false }, // React échappe déjà
  initAsync: false, // catalogues embarqués : disponibles dès le premier rendu
})

i18n.on("languageChanged", (language) => {
  document.documentElement.lang = language
})
document.documentElement.lang = i18n.language

/** Change la langue de l'interface et la retient pour cet appareil. */
export function setLanguage(language: Language) {
  const apply = () => {
    safeStorage.setItem(STORAGE_KEY, language)
    // Les réponses mises en cache portent des textes du serveur dans l'ancienne langue
    resetApiCache()
    return i18n.changeLanguage(language)
  }
  // Une fois les Outils utilisés, leur catalogue est prêt dans la nouvelle langue avant le changement (jamais de clé
  // brute) ; sinon, et dès qu'il est chargé, le changement reste immédiat.
  if (toolsLoading.size > 0 && !isToolsCatalogLoaded(language)) return loadToolsCatalog(language).then(apply)
  return apply()
}

export { i18n }
