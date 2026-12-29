import { useState } from "react"
import { useTranslation } from "react-i18next"
import { SpendingGrid } from "@/components/spending/SpendingGrid"
import { SpendingHeader } from "@/components/spending/SpendingHeader"
import { valuesOf, type CategorySpendingData, type SpendingColumn, type SpendingRow } from "@/components/spending/types"
import { useSpending } from "@/components/spending/useSpending"
import { ErrorState } from "@/components/layout/ErrorState"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useDrilldown } from "@/hooks/useDrilldown"
import { getAnalyticsCategorySpending } from "@/lib/api/analytics"
import { cn } from "@/lib/utils"

const fetchSpending = (query: string) => getAnalyticsCategorySpending<CategorySpendingData>(query)

/** Dépenses de chaque catégorie, mois par mois ou année par année. */
export default function CategorySpending() {
  const { t } = useTranslation("month")
  const { openDrilldown } = useDrilldown()
  const { data, loading, failed, view, year, columns, show, retry } = useSpending(fetchSpending)
  const [showEmpty, setShowEmpty] = useState(false)

  const items = (data?.items ?? []).map(({ category, ...figures }) => ({
    ...figures, key: String(category.id), categoryId: category.id, name: category.name, icon: category.icon, color: category.color,
  }))
  const used = items.filter((row) => valuesOf(row, view).some(Boolean))
  const emptyCount = items.length - used.length
  const rows = showEmpty ? items : used

  const select = (row: SpendingRow, column: SpendingColumn) => {
    if (!data) return
    if (view === "annees") return show("mois", data.years[column.index])
    const categoryId = items.find((item) => item.key === row.key)?.categoryId ?? null
    openDrilldown({ month: column.index + 1, year: data.year, label: row.name, categoryId })
  }

  return (
    <div className="space-y-6 pb-10">
      <SpendingHeader title={t("categorySpending.title")} description={t("categorySpending.description")}
        view={view} year={year} data={data} show={show} />
      {failed ? (
        <ErrorState message={t("categorySpending.loadError")} onRetry={retry} />
      ) : !data ? (
        <Skeleton className="h-96 w-full" />
      ) : (
        <Card className={cn("transition-opacity", loading && "opacity-60")}>
          <CardContent className="p-4 md:p-5">
            {rows.length === 0 ? (
              <p className="py-10 text-center text-slate-500">{t("categorySpending.empty")}</p>
            ) : (
              <SpendingGrid data={data} rows={rows} columns={columns} view={view} rowLabel={t("categorySpending.category")} onSelect={select} />
            )}
            {emptyCount > 0 && (
              <Button variant="ghost" size="sm" className="mt-2 h-10 text-slate-500 md:h-8" onClick={() => setShowEmpty((v) => !v)}>
                {showEmpty ? t("categorySpending.hideEmpty") : t("categorySpending.showEmpty", { count: emptyCount })}
              </Button>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
