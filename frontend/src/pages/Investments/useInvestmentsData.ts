import i18n from "i18next"
import { DiversityScannerResponse } from "@/types/diversity"
import { toast } from "sonner"
import { useEffect, useState } from "react"
import { resetApiCache } from "@/lib/apiCache"
import { useIsMobile } from "@/hooks/useIsMobile"
import { useNavigate } from "react-router-dom"
import { getAnalyticsDiversityScanner, getAnalyticsInvestmentsAllocation, getAnalyticsInvestmentsAllocationAdvanced } from "@/lib/api/analytics"
import { postEtfProfilesRefreshHeld } from "@/lib/api/investments"
import type { DrillItem, DrillNode } from "@/components/analytics/AllocationTreemap"
import type { AdvancedAllocation, InvestmentsAllocation } from "./types"

/** Chargement des allocations et du scanner de diversité, drill-down et données du graphique. */
export function useInvestmentsData() {
  const navigate = useNavigate()
  const isMobile = useIsMobile()
  const [allocation, setAllocation] = useState<InvestmentsAllocation | null>(null)
  const [advancedAllocation, setAdvancedAllocation] = useState<AdvancedAllocation | null>(null)
  const [diversity, setDiversity] = useState<DiversityScannerResponse | null>(null)
  const [loading, setLoading] = useState(true)
  /** Échec du chargement principal (allocations) : la page affiche un état d'erreur, pas une page vide. */
  const [failed, setFailed] = useState(false)
  /** Échec du scanner de diversité : l'onglet Exposition le dit au lieu de « indisponible ». */
  const [diversityFailed, setDiversityFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [drillDown, setDrillDown] = useState<{ title: string, items: DrillItem[] } | null>(null)
  const [refreshingCompositions, setRefreshingCompositions] = useState(false)

  const refreshCompositions = async () => {
    setRefreshingCompositions(true)
    try {
      const res = await postEtfProfilesRefreshHeld<{ refreshed: number }>({})
      const div = await getAnalyticsDiversityScanner<DiversityScannerResponse>()
      if (div && div.totals.holdings_count > 0) setDiversity(div)
      toast.success(i18n.t("misc.refreshedCount", { ns: "investments", count: res.refreshed }))
    } catch {
      toast.error(i18n.t("useInvestmentsData.impossibleDActualiserLesCompositions", { ns: "investments" }))
    } finally {
      setRefreshingCompositions(false)
    }
  }

  const loadDiversity = async () => {
    try {
      const div = await getAnalyticsDiversityScanner<DiversityScannerResponse>()
      setDiversity(div && div.totals.holdings_count > 0 ? div : null)
      setDiversityFailed(false)
    } catch {
      setDiversityFailed(true)
    }
  }

  /** Relit le scanner après un changement de référence de marché (l'écriture a déjà vidé le cache de lecture). */
  const reloadDiversity = loadDiversity

  /** « Réessayer » de l'onglet Exposition : relit sans resservir la réponse en cache. */
  const retryDiversity = () => {
    resetApiCache()
    void loadDiversity()
  }

  useEffect(() => {
    let cancelled = false
    async function loadData() {
      try {
        const [basic, advanced] = await Promise.all([
          getAnalyticsInvestmentsAllocation(),
          getAnalyticsInvestmentsAllocationAdvanced()
        ])
        if (cancelled) return
        setAllocation(basic)
        setAdvancedAllocation(advanced)
        setFailed(false)
      } catch {
        if (!cancelled) setFailed(true)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void loadData()
    // Le scanner se charge à part : son échec ne bloque pas la page, mais se voit dans l'onglet Exposition.
    void loadDiversity()
    return () => { cancelled = true }
  }, [attempt])

  /** « Réessayer » de la page : relit tout sans cache. */
  const retry = () => {
    resetApiCache()
    setFailed(false)
    setLoading(true)
    setAttempt((n) => n + 1)
  }

  const handleAccountClick = (accountId: number) => {
    navigate(`/accounts/${accountId}`)
  }

  const getDrilldownItems = (clickedData?: DrillNode | null): DrillItem[] => {
    if (!clickedData) return []
    if (Array.isArray(clickedData.items)) return clickedData.items
    if (clickedData.payload && Array.isArray(clickedData.payload.items)) return clickedData.payload.items
    if (clickedData.payload?.payload && Array.isArray(clickedData.payload.payload.items)) return clickedData.payload.payload.items
    return []
  }

  const getDrilldownTitle = (prefix: string, clickedData?: DrillNode | null) => {
    if (!clickedData) return prefix
    const name = clickedData.name || clickedData.payload?.name || clickedData.payload?.payload?.name || ""
    return `${prefix} : ${name}`
  }

  const chartData = (allocation?.items || []).map((item) => ({
    name: item.account_name,
    value: item.current_value,
    percentage: item.percentage,
    id: item.account_id
  }))

  return { navigate, isMobile, allocation, setAllocation, advancedAllocation, setAdvancedAllocation, diversity, setDiversity, loading, setLoading, failed, diversityFailed, retry, retryDiversity, drillDown, setDrillDown, refreshingCompositions, setRefreshingCompositions, refreshCompositions, reloadDiversity, handleAccountClick, getDrilldownItems, getDrilldownTitle, chartData }
}
