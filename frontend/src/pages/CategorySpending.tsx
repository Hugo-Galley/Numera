import { useEffect, useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { useSearchParams } from "react-router-dom"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { SpendingList } from "@/components/category-spending/SpendingList"
import { SpendingTable } from "@/components/category-spending/SpendingTable"
import { valuesOf, VIEWS, type CategorySpendingData, type SpendingColumn, type SpendingRow, type SpendingView } from "@/components/category-spending/types"
import { ErrorState } from "@/components/layout/ErrorState"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useDrilldown } from "@/hooks/useDrilldown"
import { useIsMobile } from "@/hooks/useIsMobile"
import { monthName, monthShort } from "@/i18n/locale"
import { getAnalyticsCategorySpending } from "@/lib/api/analytics"
import { isOneOf } from "@/lib/guards"
import { logger } from "@/lib/logger"
import { cn, formatCurrency } from "@/lib/utils"

/** Dépenses de chaque catégorie, mois par mois ou année par année ; vue et année portées par l'URL (`?vue=annees`, `?year=`). */
export default function CategorySpending() {
  const { t } = useTranslation("month")
  const { openDrilldown } = useDrilldown()
  const isMobile = useIsMobile()
  const [params, setParams] = useSearchParams()
  const vue = params.get("vue")
  const view: SpendingView = isOneOf(VIEWS, vue) ? vue : "mois"
  const requested = /^20\d\d$/.test(params.get("year") ?? "") ? params.get("year") : null

  const [data, setData] = useState<CategorySpendingData | null>(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [showEmpty, setShowEmpty] = useState(false)

  useEffect(() => {
    let cancelled = false
    async function load() {
      setLoading(true)
      setFailed(false)
      try {
        const res = await getAnalyticsCategorySpending(requested ? `?year=${requested}` : "")
        if (!cancelled) setData(res)
      } catch (error) {
        if (cancelled) return
        logger.error("Category spending load error:", error)
        setFailed(true)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => { cancelled = true }
  }, [requested, attempt])

  const update = (next: { vue: SpendingView; year: number | null }) =>
    setParams((prev) => {
      const p = new URLSearchParams(prev)
      if (next.vue === "mois") p.delete("vue")
      else p.set("vue", next.vue)
      if (next.year === null) p.delete("year")
      else p.set("year", String(next.year))
      return p
    })

  const columns = useMemo<SpendingColumn[]>(() => {
    if (!data) return []
    const { current, year } = data
    if (view === "annees") {
      return data.years.map((y, index) => ({ index, label: String(y), fullLabel: String(y), current: y === current.year }))
    }
    return data.month_totals.map((_, index) => ({
      index,
      label: monthShort(index + 1),
      fullLabel: `${monthName(index + 1)} ${year}`,
      current: year === current.year && index + 1 === current.month,
    }))
  }, [data, view])

  const select = (row: SpendingRow, column: SpendingColumn) => {
    if (!data) return
    if (view === "annees") update({ vue: "mois", year: data.years[column.index] })
    else openDrilldown({ month: column.index + 1, year: data.year, label: row.category.name, categoryId: row.category.id })
  }

  const used = data?.items.filter((row) => valuesOf(row, view).some(Boolean)) ?? []
  const emptyCount = (data?.items.length ?? 0) - used.length
  const rows = showEmpty ? data?.items ?? [] : used
  const year = requested ? Number(requested) : data?.year
  const Spending = isMobile ? SpendingList : SpendingTable

  return (
    <div className="space-y-6 pb-10">
      <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight md:text-3xl">{t("categorySpending.title")}</h1>
          <p className="mt-1 text-slate-500">{t("categorySpending.description")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2 md:shrink-0 md:flex-nowrap">
          <div role="group" aria-label={t("categorySpending.viewLabel")} className="grid flex-1 grid-cols-2 rounded-xl bg-slate-100 p-1 md:flex-none">
            {VIEWS.map((v) => (
              <button
                key={v}
                type="button"
                aria-pressed={view === v}
                onClick={() => update({ vue: v, year: null })}
                className={cn(
                  "min-h-10 whitespace-nowrap rounded-lg px-3 text-sm font-medium transition-colors md:min-h-8",
                  view === v ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900",
                )}
              >
                {t(`categorySpending.views.${v}`)}
              </button>
            ))}
          </div>
          {view === "mois" && data && year !== undefined && (
            <div className="flex flex-1 items-center justify-between rounded-xl border border-slate-200 bg-white p-1 shadow-xs md:flex-none">
              <Button variant="ghost" size="icon" className="h-10 w-10 md:h-8 md:w-8" aria-label={t("categorySpending.previousYear")}
                disabled={year <= data.years[0]} onClick={() => update({ vue: view, year: year - 1 })}>
                <ChevronLeft className="h-5 w-5" />
              </Button>
              <span className="min-w-14 text-center text-sm font-bold tabular-nums">{year}</span>
              <Button variant="ghost" size="icon" className="h-10 w-10 md:h-8 md:w-8" aria-label={t("categorySpending.nextYear")}
                disabled={year >= data.current.year} onClick={() => update({ vue: view, year: year + 1 })}>
                <ChevronRight className="h-5 w-5" />
              </Button>
            </div>
          )}
        </div>
      </div>

      {failed ? (
        <ErrorState message={t("categorySpending.loadError")} onRetry={() => setAttempt((n) => n + 1)} />
      ) : !data ? (
        <Skeleton className="h-96 w-full" />
      ) : (
        <Card className={cn("transition-opacity", loading && "opacity-60")}>
          <CardContent className="p-4 md:p-5">
            {isMobile && view === "mois" && (
              <div className="flex items-baseline justify-between gap-3 border-b border-slate-200 pb-3">
                <span className="text-sm text-slate-500">
                  {t("categorySpending.total")}
                  {data.monthly_average !== null && ` · ${t("categorySpending.perMonth", { amount: formatCurrency(data.monthly_average, data.base_currency) })}`}
                </span>
                <span className="whitespace-nowrap text-lg font-black tabular-nums text-slate-900">{formatCurrency(data.total, data.base_currency)}</span>
              </div>
            )}
            {rows.length === 0 ? (
              <p className="py-10 text-center text-slate-500">{t("categorySpending.empty")}</p>
            ) : (
              <Spending data={data} rows={rows} columns={columns} view={view} onSelect={select} />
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
