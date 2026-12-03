import { type DrilldownScope } from "@/hooks/useDrilldown"
import type { ExpensesByCategory, PatrimoineAllocation, SankeyData, TagSpending } from "../../types"

/** Palette catégorielle commune (`lib/chartPalette.ts`). */
export { CATEGORY_COLORS as COLORS } from "@/lib/chartPalette"

export interface OverviewTabProps {
  sankeyData: SankeyData | null
  expensesByCategory: ExpensesByCategory["items"]
  displayCurrency: string
  tagTotals: TagSpending[]
  patrimoineAllocation: PatrimoineAllocation | null
  drilldownScope: DrilldownScope
  /** Mois en cours sans revenu reçu pour l'instant (salaire pas encore arrivé). */
  incomePending?: boolean
}
