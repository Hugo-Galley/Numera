import { useTranslation } from "react-i18next"
import { useIsMobile } from "@/hooks/useIsMobile"
import { formatCurrency } from "@/lib/utils"
import { SpendingList } from "./SpendingList"
import { SpendingTable } from "./SpendingTable"
import type { SpendingViewProps } from "./types"

/** Grille sur grand écran ; sur mobile, total en tête puis liste dépliable. En vue par année, le plus gros cumul d'abord. */
export function SpendingGrid({ rows, ...props }: SpendingViewProps) {
  const { t } = useTranslation("month")
  const isMobile = useIsMobile()
  const { data, view } = props
  const sorted = view === "annees" ? [...rows].sort((a, b) => b.overall - a.overall) : rows
  if (!isMobile) return <SpendingTable {...props} rows={sorted} />
  return (
    <>
      <div className="flex items-baseline justify-between gap-3 border-b border-slate-200 pb-3">
        <span className="text-sm text-slate-500">
          {t("categorySpending.total")}
          {view === "mois" && data.monthly_average !== null &&
            ` · ${t("categorySpending.perMonth", { amount: formatCurrency(data.monthly_average, data.base_currency) })}`}
        </span>
        <span className="whitespace-nowrap text-lg font-black tabular-nums text-slate-900">
          {formatCurrency(view === "mois" ? data.total : data.overall_total, data.base_currency)}
        </span>
      </div>
      <SpendingList {...props} rows={sorted} />
    </>
  )
}
