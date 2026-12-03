import { useDrilldown } from "@/hooks/useDrilldown"
import { useIsMobile } from "@/hooks/useIsMobile"
import i18n from "i18next"
import { useMemo, useState } from "react"
import type { PatrimoineAllocation } from "../../types"
import { COLORS, OverviewTabProps } from "./types"

type AllocationItem = NonNullable<PatrimoineAllocation["items"]>[number]

/** Ligne affichable du patrimoine (un compte, un groupe de comptes ou un établissement). */
interface WealthRow {
  id: string
  name: string
  type: string
  balance_eur: number
  isGroup?: boolean
  color?: string
  percentage?: number
  original_item?: AllocationItem
}

/** Libellés des types de compte, dans la langue courante (lus à l'appel : pas une dépendance de hook). */
const wealthLabels = (): Record<string, string> => ({
  courant: i18n.t("overview.wealthGroup.courant", { ns: "dashboard" }),
  epargne: i18n.t("overview.wealthGroup.epargne", { ns: "dashboard" }),
  investissement: i18n.t("overview.wealthGroup.investissement", { ns: "dashboard" }),
})

/** Regroupements du patrimoine (compte, catégorie, mixte, établissement) et données des graphiques. */
const CATEGORY_COLORS: Record<string, string> = {
  courant: "#3b82f6", // Blue
  epargne: "#10b981", // Emerald
  investissement: "#6366f1" // Indigo
}

export function useOverviewData(p: { sankeyData: OverviewTabProps["sankeyData"]; expensesByCategory: OverviewTabProps["expensesByCategory"]; displayCurrency: OverviewTabProps["displayCurrency"]; tagTotals: OverviewTabProps["tagTotals"]; patrimoineAllocation: OverviewTabProps["patrimoineAllocation"]; drilldownScope: OverviewTabProps["drilldownScope"] }) {
  const { patrimoineAllocation, drilldownScope } = p
  const isMobile = useIsMobile()
  const { openDrilldown } = useDrilldown()
  const openCategory = (item: { category?: { id?: number | null; name: string } | null } | null | undefined) =>
    item?.category && openDrilldown({ ...drilldownScope, label: item.category.name, categoryId: item.category.id ?? null })
  const [groupBy, setGroupBy] = useState<"account" | "category" | "mixed" | "institution">("mixed")

  // Sous-totaux et parts calculés par le backend (`by_type`, `by_institution`, `percentage`) : ici, on ne fait
  // que ranger les lignes déjà chargées sous leur groupe et choisir les couleurs.
  const flatItems = useMemo(() => {
    if (!patrimoineAllocation?.items) return []
    return patrimoineAllocation.items.map((item, i) => ({
      id: `${item.account_id}-${item.account_name}`,
      name: item.account_name,
      type: item.type,
      balance_eur: item.balance_eur,
      percentage: item.percentage,
      color: COLORS[i % COLORS.length],
      original_item: item
    }))
  }, [patrimoineAllocation])

  const groupedItems = useMemo(() => {
    const groups: Record<string, { total_eur: number; percentage: number; items: AllocationItem[] }> = {}
    const items = patrimoineAllocation?.items ?? []
    for (const g of patrimoineAllocation?.by_type ?? []) {
      groups[g.type] = { total_eur: g.total_eur, percentage: g.percentage, items: items.filter((item) => item.type === g.type) }
    }
    return groups
  }, [patrimoineAllocation])

  const CATEGORY_LABELS = wealthLabels()

  const categoryData = useMemo(() => {
    const labels = wealthLabels()
    return (patrimoineAllocation?.by_type ?? [])
      .filter((g) => g.type in CATEGORY_COLORS && g.total_eur > 0)
      .map((g) => ({ name: labels[g.type], type: g.type, value: g.total_eur, percentage: g.percentage, color: CATEGORY_COLORS[g.type] }))
  }, [patrimoineAllocation])

  const mixedItems = useMemo(() => {
    if (!patrimoineAllocation?.items) return []
    const labels = wealthLabels()
    const result: WealthRow[] = (patrimoineAllocation.by_type ?? [])
      .filter((g) => (g.type === "courant" || g.type === "epargne") && g.total_eur > 0)
      .map((g) => ({
        id: `group-${g.type}`,
        name: labels[g.type],
        type: g.type,
        balance_eur: g.total_eur,
        percentage: g.percentage,
        isGroup: true,
        color: CATEGORY_COLORS[g.type],
      }))
    patrimoineAllocation.items
      .filter((item) => item.type !== "courant" && item.type !== "epargne")
      .forEach((item, index) => result.push({
        id: `${item.account_id}-${item.account_name}`,
        name: item.account_name,
        type: item.type,
        balance_eur: item.balance_eur,
        percentage: item.percentage,
        color: COLORS[(index + 2) % COLORS.length],
        original_item: item
      }))
    return result.sort((a, b) => b.balance_eur - a.balance_eur)
  }, [patrimoineAllocation])

  const institutionData = useMemo(() => {
    const items = patrimoineAllocation?.items ?? []
    const otherLabel = i18n.t("overview.wealthGroup.otherInstitution", { ns: "dashboard" })
    const institutionOf = (item: AllocationItem) => item.institution?.trim() || null
    return (patrimoineAllocation?.by_institution ?? []).map((group, index) => ({
      name: group.institution ?? otherLabel,
      value: group.total_eur,
      percentage: group.percentage,
      color: COLORS[index % COLORS.length],
      items: items.filter((item) => institutionOf(item) === group.institution),
    }))
  }, [patrimoineAllocation])

  const chartData = 
    groupBy === "category" 
      ? categoryData 
      : groupBy === "account" 
      ? flatItems 
      : groupBy === "institution" 
      ? institutionData 
      : mixedItems

  const chartDataKey = groupBy === "category" || groupBy === "institution" ? "value" : "balance_eur"

  return { isMobile, openDrilldown, openCategory, groupBy, setGroupBy, flatItems, groupedItems, CATEGORY_COLORS, CATEGORY_LABELS, categoryData, mixedItems, institutionData, chartData, chartDataKey }
}
