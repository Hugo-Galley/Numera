import type { ApiResponse } from "@/lib/api/types"

/** Dépenses par catégorie ou par marchand : tous les montants, totaux et moyennes viennent du backend. */
export type CategorySpendingData = ApiResponse<"/analytics/category-spending", "get">
export type MerchantSpendingData = ApiResponse<"/analytics/merchant-spending", "get">

/** Totaux communs aux deux vues. */
export type SpendingTotals = Omit<CategorySpendingData, "items">

/** Ligne affichée : une catégorie ou un marchand. */
export type SpendingRow = Omit<CategorySpendingData["items"][number], "category"> & {
  key: string
  name: string
  icon: string | null
  color: string | null
}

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
  data: SpendingTotals
  rows: SpendingRow[]
  columns: SpendingColumn[]
  view: SpendingView
  /** En-tête de la première colonne : « Catégorie », « Marchand ». */
  rowLabel: string
  /** Montant cliqué : transactions du mois, ou détail de l'année. */
  onSelect: (row: SpendingRow, column: SpendingColumn) => void
  /** Nom cliqué (grille seulement) ; sans elle, le nom est un simple texte. */
  onOpen?: (row: SpendingRow) => void
}

export const valuesOf = (row: SpendingRow, view: SpendingView): (number | null)[] => (view === "mois" ? row.months : row.years)

/** Montants à l'euro dans la grille ; le détail au centime est dans l'infobulle. */
export const WHOLE = { maximumFractionDigits: 0 } as const
