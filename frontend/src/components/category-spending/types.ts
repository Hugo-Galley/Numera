import type { ApiResponse } from "@/lib/api/types"

/** Dépenses par catégorie : tous les montants, totaux et moyennes viennent du backend. */
export type CategorySpendingData = ApiResponse<"/analytics/category-spending", "get">
export type SpendingRow = CategorySpendingData["items"][number]

export const VIEWS = ["mois", "annees"] as const
export type SpendingView = (typeof VIEWS)[number]

/** Colonne affichée : un mois de l'année, ou une année ; `index` = position dans `months` / `years`. */
export interface SpendingColumn {
  index: number
  label: string
  fullLabel: string
  current: boolean
}

export interface SpendingViewProps {
  data: CategorySpendingData
  rows: SpendingRow[]
  columns: SpendingColumn[]
  view: SpendingView
  /** Montant cliqué : transactions du mois, ou détail de l'année. */
  onSelect: (row: SpendingRow, column: SpendingColumn) => void
}

export const valuesOf = (row: SpendingRow, view: SpendingView): (number | null)[] => (view === "mois" ? row.months : row.years)

/** Montants à l'euro dans la grille ; le détail au centime est dans l'infobulle. */
export const WHOLE = { maximumFractionDigits: 0 } as const
