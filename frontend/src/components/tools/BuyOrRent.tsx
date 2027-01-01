import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { CartesianGrid, Legend, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts"
import { Home, TriangleAlert } from "lucide-react"

import { ChartContainer } from "@/components/analytics/ChartContainer"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { useIsMobile } from "@/hooks/useIsMobile"
import { getAnalyticsBuyOrRent } from "@/lib/api/analytics"
import type { ApiResponse } from "@/lib/api/types"
import { CHART_COLORS } from "@/lib/chartPalette"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import { errorMessage, formatCompactCurrency, formatCurrency, formatRate } from "@/lib/utils"

type Comparison = ApiResponse<"/analytics/buy-or-rent", "get">

/** Champs de saisie : clé de requête, libellé (valeurs par défaut dans `DEFAULTS`, les mêmes que celles du backend sauf prix, apport et loyer ; impôt : fourni par le backend). */
const FIELDS = [
  ["price", "price"], ["down_payment", "down"], ["monthly_rent", "rent"], ["notary_pct", "notary"], ["loan_rate_pct", "rate"],
  ["loan_years", "years"], ["property_tax_yearly", "tax"], ["charges_monthly", "charges"], ["maintenance_pct", "maintenance"],
  ["price_growth_pct", "priceGrowth"], ["rent_growth_pct", "rentGrowth"], ["return_pct", "return"], ["tax_pct", "gainsTax"],
  ["selling_cost_pct", "selling"], ["horizon_years", "horizon"],
] as const

type Field = (typeof FIELDS)[number][0]
/** `tax_pct` absent : pas encore saisi, le backend applique l'impôt de l'année (PFU) et le renvoie dans les hypothèses. */
type Values = Record<Exclude<Field, "tax_pct">, string> & { tax_pct?: string }

const DEFAULTS: Values = {
  price: "250000", down_payment: "50000", monthly_rent: "900", notary_pct: "7.5", loan_rate_pct: "3.5", loan_years: "20",
  property_tax_yearly: "1000", charges_monthly: "100", maintenance_pct: "1", price_growth_pct: "2", rent_growth_pct: "2",
  return_pct: "4", selling_cost_pct: "5", horizon_years: "20",
}

/** Acheter ou louer : toutes les valeurs affichées sont calculées par le backend. */
export function BuyOrRent() {
  const { t } = useTranslation("tools")
  const isMobile = useIsMobile()
  const [values, setValues] = useState<Values>(DEFAULTS)
  const [data, setData] = useState<Comparison | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const entries = Object.entries(values)
    if (entries.some(([, v]) => v.trim() === "" || Number.isNaN(Number(v)))) return
    let cancelled = false
    const timer = setTimeout(async () => {
      try {
        const res = await getAnalyticsBuyOrRent(`?${new URLSearchParams(entries).toString()}`)
        if (!cancelled) {
          setData(res)
          setMessage(null)
        }
      } catch (error) {
        if (!cancelled) {
          setData(null)
          setMessage(errorMessage(error, t("buyOrRent.error")))
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }, 300)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [values, t])

  if (loading && !data) return <Skeleton className="h-[26.25rem] w-full rounded-xl" />

  const a = data?.assumptions
  const pct = (v: number) => formatRate(v, 1)
  const years = a?.horizon_years ?? 0

  return (
    <Card className="shadow-xs border-slate-100">
      <CardHeader>
        <div className="flex items-center gap-2">
          <Home className="h-5 w-5 text-indigo-500" />
          <CardTitle className="text-lg">{t("buyOrRent.title")}</CardTitle>
        </div>
        <CardDescription>{t("buyOrRent.intro")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        <p role="note" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
          {t("buyOrRent.disclaimer")}
        </p>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {FIELDS.map(([key, label]) => (
            <label key={key} className="space-y-1 text-xs text-slate-500">
              {t(`buyOrRent.${label}`)}
              <Input
                type="number" inputMode="decimal" step="any" className="h-10 md:h-9" value={values[key] ?? String(a?.[key] ?? "")}
                onChange={(e) => setValues((prev) => ({ ...prev, [key]: e.target.value }))}
              />
            </label>
          ))}
        </div>

        {message && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{message}</p>}

        {data && a && (
          <>
            <div className={`rounded-xl p-4 ${data.winner === "buy" ? "bg-emerald-50" : data.winner === "rent" ? "bg-indigo-50" : "bg-slate-50"}`}>
              <p className="text-xl font-black text-slate-900">
                {data.winner === "buy" && t("buyOrRent.winnerBuy", { amount: formatCurrency(data.advantage), years })}
                {data.winner === "rent" && t("buyOrRent.winnerRent", { amount: formatCurrency(data.advantage), years })}
                {data.winner === "tie" && t("buyOrRent.winnerTie")}
              </p>
              <p className="text-sm text-slate-600">
                {data.break_even_years === null
                  ? t("buyOrRent.breakEvenNone")
                  : data.break_even_years === 0
                    ? t("buyOrRent.breakEvenNow")
                    : t("buyOrRent.breakEven", { year: data.break_even_years })}
              </p>
            </div>

            <div className="grid gap-3 sm:grid-cols-5">
              <div className="rounded-xl bg-emerald-50 p-4">
                <p className="text-xs font-medium text-emerald-700">{t("buyOrRent.finalBuy")}</p>
                <p className="text-xl font-black tabular-nums text-slate-900">{formatCurrency(data.final_buy)}</p>
                <p className="text-xs text-slate-500">{t("buyOrRent.atYear", { years })}</p>
              </div>
              <div className="rounded-xl bg-indigo-50 p-4">
                <p className="text-xs font-medium text-indigo-700">{t("buyOrRent.finalRent")}</p>
                <p className="text-xl font-black tabular-nums text-slate-900">{formatCurrency(data.final_rent)}</p>
                <p className="text-xs text-slate-500">{t("buyOrRent.atYear", { years })}</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs font-medium text-slate-500">{t("buyOrRent.upfront")}</p>
                <p className="text-xl font-black tabular-nums text-slate-900">{formatCurrency(data.initial_capital)}</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs font-medium text-slate-500">{t("buyOrRent.monthlyPayment")}</p>
                <p className="text-xl font-black tabular-nums text-slate-900">{formatCurrency(data.monthly_payment)}</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs font-medium text-slate-500">{t("buyOrRent.ownerCost")}</p>
                <p className="text-xl font-black tabular-nums text-slate-900">{formatCurrency(data.owner_monthly_cost)}</p>
              </div>
            </div>

            <div className="h-[15rem] md:h-[18.75rem]">
              <ChartContainer label={t("buyOrRent.chart")} width="100%" height="100%">
                <LineChart data={data.points} margin={isMobile ? { top: 8, right: 8, left: 0, bottom: 0 } : { top: 10, right: 20, left: 10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
                  <XAxis dataKey="year" axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} />
                  <YAxis width={isMobile ? 48 : 70} axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} tickFormatter={(v) => formatCompactCurrency(v)} />
                  <Tooltip itemSorter={keepSeriesOrder} labelFormatter={(y) => t("buyOrRent.yearLabel", { year: y })} formatter={numberFormatter((v: number) => formatCurrency(v))} contentStyle={TOOLTIP_STYLE} />
                  <Legend itemSorter={null} wrapperStyle={{ fontSize: "0.75rem" }} />
                  <Line type="monotone" dataKey="buy" name={t("buyOrRent.seriesBuy")} stroke={CHART_COLORS.positive} dot={false} strokeWidth={2.5} />
                  <Line type="monotone" dataKey="rent" name={t("buyOrRent.seriesRent")} stroke={CHART_COLORS.primary} dot={false} strokeWidth={2.5} />
                </LineChart>
              </ChartContainer>
            </div>

            <div className="rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
              <p className="font-medium text-slate-700">{t("buyOrRent.assumptionsTitle")}</p>
              <p>
                {t("buyOrRent.assumptions", {
                  price: formatCurrency(a.price), down: formatCurrency(a.down_payment), notary: pct(a.notary_pct),
                  loan: formatCurrency(data.loan_amount), rate: pct(a.loan_rate_pct), years: a.loan_years,
                  tax: formatCurrency(a.property_tax_yearly), charges: formatCurrency(a.charges_monthly),
                  maintenance: pct(a.maintenance_pct), priceGrowth: pct(a.price_growth_pct),
                  rent: formatCurrency(a.monthly_rent), rentGrowth: pct(a.rent_growth_pct), ret: pct(a.return_pct),
                  gainsTax: pct(a.tax_pct), selling: pct(a.selling_cost_pct), horizon: a.horizon_years,
                })}
              </p>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
