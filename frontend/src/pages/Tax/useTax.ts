import i18n from "i18next"
import { toast } from "sonner"
import { resetApiCache } from "@/lib/apiCache"
import { useEffect, useState } from "react"
import { AnnualReport, KIND_LABELS, TaxOverview, TaxSettings, WrapperSuggestion } from "./types"
import { patchAccountsById } from "@/lib/api/accounts"
import { getTaxAnnualReport, getTaxOverview, patchTaxSettings } from "@/lib/api/investments"

/** État, chargements et actions de la page Fiscalité : enveloppes, récapitulatif annuel, réglages, suggestions. */
export function useTax() {
  const currentYear = new Date().getFullYear()
  const [overview, setOverview] = useState<TaxOverview | null>(null)
  const [report, setReport] = useState<AnnualReport | null>(null)
  /** Rapport de l'année en cours : le résumé ne change pas quand on consulte une autre année. */
  const [currentReport, setCurrentReport] = useState<AnnualReport | null>(null)
  const [year, setYear] = useState(currentYear)
  const [loadingOverview, setLoadingOverview] = useState(true)
  const [loadingReport, setLoadingReport] = useState(true)
  const [overviewFailed, setOverviewFailed] = useState(false)
  const [reportFailed, setReportFailed] = useState(false)
  const [reportAttempt, setReportAttempt] = useState(0)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [draft, setDraft] = useState<TaxSettings | null>(null)

  const loadOverview = async () => {
    try {
      const data = await getTaxOverview<TaxOverview>()
      setOverview(data)
      setDraft(data.settings)
      setOverviewFailed(false)
    } catch {
      setOverviewFailed(true)
    } finally {
      setLoadingOverview(false)
    }
  }

  useEffect(() => {
    loadOverview()
  }, [])

  useEffect(() => {
    let cancelled = false
    setLoadingReport(true)
    setReportFailed(false)
    getTaxAnnualReport<AnnualReport>(`?year=${year}`)
      .then((data) => {
        if (cancelled) return
        setReport(data)
        if (year === currentYear) setCurrentReport(data)
      })
      .catch(() => { if (!cancelled) setReportFailed(true) })
      .finally(() => { if (!cancelled) setLoadingReport(false) })
    return () => {
      cancelled = true
    }
  }, [year, currentYear, reportAttempt])

  /** « Réessayer » : relit sans resservir la réponse en cache. */
  const retryOverview = () => {
    resetApiCache()
    setLoadingOverview(true)
    void loadOverview()
  }
  const retryReport = () => {
    resetApiCache()
    setReportAttempt((n) => n + 1)
  }

  const saveSettings = async () => {
    if (!draft) return
    try {
      await patchTaxSettings(draft)
      toast.success(i18n.t("useTaxData.reglagesEnregistres", { ns: "tax" }))
      await loadOverview()
    } catch {
      toast.error(i18n.t("useTaxData.erreurLorsDeLEnregistrement", { ns: "tax" }))
    }
  }

  const applySuggestion = async (s: WrapperSuggestion) => {
    try {
      await patchAccountsById(s.account_id, { tax_wrapper: s.kind })
      toast.success(i18n.t("misc.tracked", { ns: "tax", account: s.account_name, kind: KIND_LABELS[s.kind] }))
      await loadOverview()
    } catch {
      toast.error(i18n.t("useTaxData.impossibleDEnregistrerLEnveloppe", { ns: "tax" }))
    }
  }

  const cards = (overview?.wrappers ?? []).filter((w) => w.kind !== "cto")
  const suggestions = overview?.suggestions ?? []
  const advice = overview?.allocation_advice ?? []
  const years = Array.from({ length: 6 }, (_, i) => currentYear - i)

  return {
    overview, report, currentReport, year, setYear, loadingOverview, loadingReport, overviewFailed, reportFailed, retryOverview, retryReport,
    settingsOpen, setSettingsOpen, draft, setDraft, saveSettings, applySuggestion, cards, suggestions, advice, years,
  }
}

export type TaxCtx = ReturnType<typeof useTax>
