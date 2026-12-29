import { useEffect, useEffectEvent, useState } from "react"
import { useTranslation } from "react-i18next"
import { useSearchParams } from "react-router-dom"
import { Search } from "lucide-react"
import { MerchantSummary } from "@/components/spending/MerchantSummary"
import { SpendingGrid } from "@/components/spending/SpendingGrid"
import { SpendingHeader } from "@/components/spending/SpendingHeader"
import { valuesOf, type MerchantSpendingData, type SpendingColumn, type SpendingRow } from "@/components/spending/types"
import { useSpending } from "@/components/spending/useSpending"
import { ErrorState } from "@/components/layout/ErrorState"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"
import { useDrilldown } from "@/hooks/useDrilldown"
import { getAnalyticsMerchantSpending } from "@/lib/api/analytics"
import { cn, formatCurrency } from "@/lib/utils"

const TOP = 20
const fetchSpending = (query: string) => getAnalyticsMerchantSpending<MerchantSpendingData>(query)

/** Classement des marchands, recherche avec résumé, abonnements masquables ; tout est porté par l'URL (`?marchand=`, `?abonnements=non`). */
export default function MerchantSpending() {
  const { t } = useTranslation("month")
  const { openDrilldown } = useDrilldown()
  const [params, setParams] = useSearchParams()
  const search = params.get("marchand") ?? ""
  const withSubscriptions = params.get("abonnements") !== "non"
  const filters = new URLSearchParams()
  if (search) filters.set("search", search)
  if (!withSubscriptions) filters.set("subscriptions", "false")
  const { data, loading, failed, view, year, columns, show, retry } = useSpending(fetchSpending, filters.toString())
  const [text, setText] = useState(search)
  const [showAll, setShowAll] = useState(false)

  const setParam = (name: string, value: string | null) =>
    setParams((prev) => {
      const p = new URLSearchParams(prev)
      if (value) p.set(name, value)
      else p.delete(name)
      return p
    }, { replace: true })

  // La recherche part 300 ms après la dernière frappe
  const applySearch = useEffectEvent(() => { if (text.trim() !== search) setParam("marchand", text.trim()) })
  useEffect(() => {
    const timer = setTimeout(applySearch, 300)
    return () => clearTimeout(timer)
  }, [text])

  const used: SpendingRow[] = (data?.items ?? [])
    .map((item) => ({ ...item, key: item.merchant, name: item.merchant }))
    .filter((row) => valuesOf(row, view).some(Boolean))
  const ranked = view === "annees" ? used.sort((a, b) => b.overall - a.overall) : used
  const rows = showAll ? ranked : ranked.slice(0, TOP)

  const select = (row: SpendingRow, column: SpendingColumn) => {
    if (!data) return
    if (view === "annees") show("mois", data.years[column.index])
    else openDrilldown({ month: column.index + 1, year: data.year, label: row.name, merchantName: row.name })
  }

  const emptyMessage = !search ? t("categorySpending.empty")
    : data?.summary.purchases ? t("merchantSpending.noneThisYear", { search, year: data.year })
    : t("merchantSpending.noMatch", { search })

  return (
    <div className="space-y-6 pb-10">
      <SpendingHeader title={t("merchantSpending.title")} description={t("merchantSpending.description")}
        view={view} year={year} data={data} show={show} />

      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="relative md:w-80">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input type="search" value={text} onChange={(e) => setText(e.target.value)} maxLength={120}
            aria-label={t("merchantSpending.searchLabel")} placeholder={t("merchantSpending.searchPlaceholder")}
            className="h-11 bg-white pl-9 md:h-10" />
        </div>
        <div className="flex min-h-11 items-center justify-between gap-3 md:min-h-0">
          <span className="text-sm text-slate-700">
            <span id="merchant-subscriptions">{t("merchantSpending.withSubscriptions")}</span>
            {data && data.hidden_subscriptions > 0 && (
              <span className="block text-xs text-slate-500">
                {t("merchantSpending.hidden", { amount: formatCurrency(data.hidden_subscriptions, data.base_currency), year: data.year })}
              </span>
            )}
          </span>
          <Switch checked={withSubscriptions} aria-labelledby="merchant-subscriptions"
            onCheckedChange={(checked) => setParam("abonnements", checked ? null : "non")} />
        </div>
      </div>

      {failed ? (
        <ErrorState message={t("merchantSpending.loadError")} onRetry={retry} />
      ) : !data ? (
        <Skeleton className="h-96 w-full" />
      ) : (
        <div className={cn("space-y-6 transition-opacity", loading && "opacity-60")}>
          {search && <MerchantSummary data={data} search={search} />}
          <Card>
            <CardContent className="p-4 md:p-5">
              {rows.length === 0 ? (
                <p className="py-10 text-center text-slate-500">{emptyMessage}</p>
              ) : (
                <SpendingGrid data={data} rows={rows} columns={columns} view={view} rowLabel={t("merchantSpending.merchant")}
                  onSelect={select} onOpen={(row) => setText(row.name)} />
              )}
              {ranked.length > TOP && (
                <Button variant="ghost" size="sm" className="mt-2 h-10 text-slate-500 md:h-8" onClick={() => setShowAll((v) => !v)}>
                  {showAll ? t("merchantSpending.showTop", { count: TOP }) : t("merchantSpending.showAll", { count: ranked.length - TOP })}
                </Button>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  )
}
