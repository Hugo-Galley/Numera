import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { CartesianGrid, Legend, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts"
import { Scale, TriangleAlert } from "lucide-react"

import { ChartContainer } from "@/components/analytics/ChartContainer"
import { ErrorState } from "@/components/layout/ErrorState"
import { formatDateFr } from "@/components/loans/types"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useIsMobile } from "@/hooks/useIsMobile"
import { getLoans, getLoansPrepayOrInvest } from "@/lib/api/loans"
import type { ApiResponse } from "@/lib/api/types"
import { CHART_COLORS } from "@/lib/chartPalette"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import { errorMessage, formatCompactCurrency, formatCurrency, formatRate } from "@/lib/utils"

type Loans = ApiResponse<"/loans", "get">
type Comparison = ApiResponse<"/loans/{loan_id}/prepay-or-invest", "get">

const DEFAULT_AMOUNT = 10000

/** Valeur saisie utilisable comme paramètre de requête, sinon `null`. */
const numberOrNull = (value: string) => (value.trim() !== "" && !Number.isNaN(Number(value)) ? value : null)

/** Rembourser un prêt par anticipation ou investir la même somme : tous les chiffres viennent du backend. */
export function PrepayOrInvest() {
  const { t } = useTranslation("tools")
  const isMobile = useIsMobile()
  const [loans, setLoans] = useState<Loans | null>(null)
  const [loanId, setLoanId] = useState("")
  const [amount, setAmount] = useState(String(DEFAULT_AMOUNT))
  const [date, setDate] = useState("")
  const [mode, setMode] = useState("reduce_duration")
  const [penalty, setPenalty] = useState("0")
  const [ret, setRet] = useState("5")
  // `null` : pas encore saisi, le backend applique l'impôt de l'année (PFU) et le renvoie dans les hypothèses
  const [tax, setTax] = useState<string | null>(null)
  const [data, setData] = useState<Comparison | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let cancelled = false
    getLoans()
      .then((res) => {
        if (cancelled) return
        setLoans(res)
        if (res.length > 0) setLoanId(String(res[0].id))
        else setLoading(false)
      })
      .catch(() => {
        if (!cancelled) {
          setMessage(t("prepayOrInvest.error"))
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [t, reload])

  useEffect(() => {
    const amountValue = numberOrNull(amount)
    if (!loanId || amountValue === null || Number(amountValue) <= 0) return
    let cancelled = false
    const timer = setTimeout(async () => {
      try {
        const qs = new URLSearchParams({ amount: amountValue, mode })
        const optional: [string, string][] = [["penalty_pct", penalty], ["annual_return_pct", ret], ["tax_pct", tax ?? ""], ["date", date]]
        optional.forEach(([key, value]) => {
          const v = numberOrNull(value) ?? (key === "date" && value ? value : null)
          if (v !== null) qs.set(key, v)
        })
        const res = await getLoansPrepayOrInvest(loanId, `?${qs.toString()}`)
        if (!cancelled) {
          setData(res)
          setMessage(null)
        }
      } catch (error) {
        if (!cancelled) {
          setData(null)
          setMessage(errorMessage(error, t("prepayOrInvest.error")))
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }, 250)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [loanId, amount, date, mode, penalty, ret, tax, t])

  if (loading && !data) return <Skeleton className="h-[26.25rem] w-full rounded-xl" />
  if (loans && loans.length === 0) {
    return (
      <Card className="shadow-xs border-slate-100">
        <CardHeader>
          <CardTitle className="text-lg">{t("prepayOrInvest.title")}</CardTitle>
          <CardDescription>{t("prepayOrInvest.noLoan")}</CardDescription>
        </CardHeader>
      </Card>
    )
  }
  if (!loans) return <ErrorState message={message ?? t("prepayOrInvest.error")} onRetry={() => setReload((n) => n + 1)} />

  const a = data?.assumptions
  const modeLabel = (m: string) => (m === "reduce_payment" ? t("prepayOrInvest.reducePayment") : t("prepayOrInvest.reduceDuration"))

  return (
    <Card className="shadow-xs border-slate-100">
      <CardHeader>
        <div className="flex items-center gap-2">
          <Scale className="h-5 w-5 text-indigo-500" />
          <CardTitle className="text-lg">{t("prepayOrInvest.title")}</CardTitle>
        </div>
        <CardDescription>{t("prepayOrInvest.intro")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        <p role="note" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
          {t("prepayOrInvest.disclaimer")}
        </p>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <label className="col-span-2 space-y-1 text-xs text-slate-500">
            {t("prepayOrInvest.loan")}
            <Select value={loanId} onValueChange={setLoanId}>
              <SelectTrigger aria-label={t("prepayOrInvest.loan")}><SelectValue /></SelectTrigger>
              <SelectContent>
                {loans.map((loan) => (
                  <SelectItem key={loan.id} value={String(loan.id)}>{loan.name}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </label>
          <label className="space-y-1 text-xs text-slate-500">
            {t("prepayOrInvest.amount")}
            <Input type="number" inputMode="decimal" min={0} className="h-10 md:h-9" value={amount} onChange={(e) => setAmount(e.target.value)} />
          </label>
          <label className="space-y-1 text-xs text-slate-500">
            {t("prepayOrInvest.date")}
            <Input type="date" className="h-10 md:h-9" value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <label className="col-span-2 space-y-1 text-xs text-slate-500">
            {t("prepayOrInvest.mode")}
            <Select value={mode} onValueChange={setMode}>
              <SelectTrigger aria-label={t("prepayOrInvest.mode")}><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="reduce_duration">{t("prepayOrInvest.reduceDuration")}</SelectItem>
                <SelectItem value="reduce_payment">{t("prepayOrInvest.reducePayment")}</SelectItem>
              </SelectContent>
            </Select>
          </label>
          <label className="space-y-1 text-xs text-slate-500">
            {t("prepayOrInvest.penalty")}
            <Input type="number" inputMode="decimal" min={0} max={10} step="0.1" className="h-10 md:h-9" value={penalty} onChange={(e) => setPenalty(e.target.value)} />
          </label>
          <label className="space-y-1 text-xs text-slate-500">
            {t("prepayOrInvest.return")}
            <Input type="number" inputMode="decimal" step="0.1" className="h-10 md:h-9" value={ret} onChange={(e) => setRet(e.target.value)} />
          </label>
          <label className="space-y-1 text-xs text-slate-500">
            {t("prepayOrInvest.tax")}
            <Input type="number" inputMode="decimal" min={0} max={100} step="0.1" className="h-10 md:h-9" value={tax ?? String(a?.tax_pct ?? "")} onChange={(e) => setTax(e.target.value)} />
          </label>
        </div>

        {message && (
          <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{message}</p>
        )}

        {data && a && (
          <>
            <div className={`rounded-xl p-4 ${data.winner === "invest" ? "bg-emerald-50" : data.winner === "prepay" ? "bg-indigo-50" : "bg-slate-50"}`}>
              <p className="text-xl font-black text-slate-900">
                {data.winner === "invest" && t("prepayOrInvest.winnerInvest", { amount: formatCurrency(data.advantage) })}
                {data.winner === "prepay" && t("prepayOrInvest.winnerPrepay", { amount: formatCurrency(data.advantage) })}
                {data.winner === "tie" && t("prepayOrInvest.winnerTie")}
              </p>
              {data.winner !== "tie" && (
                <p className="text-sm text-slate-600">{data.winner === "invest" ? t("prepayOrInvest.hintInvest") : t("prepayOrInvest.hintPrepay")}</p>
              )}
            </div>

            <div className="grid gap-3 sm:grid-cols-4">
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs font-medium text-slate-500">{t("prepayOrInvest.interestSaved")}</p>
                <p className="text-xl font-black tabular-nums text-slate-900">{formatCurrency(data.interest_saved)}</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-xs font-medium text-slate-500">{t("prepayOrInvest.monthsSaved")}</p>
                <p className="text-xl font-black tabular-nums text-slate-900">{t("prepayOrInvest.monthsSavedValue", { count: data.months_saved })}</p>
              </div>
              <div className="rounded-xl bg-indigo-50 p-4">
                <p className="text-xs font-medium text-indigo-700">{t("prepayOrInvest.finalPrepay")}</p>
                <p className="text-xl font-black tabular-nums text-slate-900">{formatCurrency(data.final_prepay)}</p>
                <p className="text-xs text-slate-500">{t("prepayOrInvest.atEnd")}</p>
              </div>
              <div className="rounded-xl bg-emerald-50 p-4">
                <p className="text-xs font-medium text-emerald-700">{t("prepayOrInvest.finalInvest")}</p>
                <p className="text-xl font-black tabular-nums text-slate-900">{formatCurrency(data.final_invest)}</p>
                <p className="text-xs text-slate-500">{t("prepayOrInvest.atEnd")}</p>
              </div>
            </div>

            <div className="h-[15rem] md:h-[18.75rem]">
              <ChartContainer label={t("prepayOrInvest.chart")} width="100%" height="100%">
                <LineChart data={data.points} margin={isMobile ? { top: 8, right: 8, left: 0, bottom: 0 } : { top: 10, right: 20, left: 10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
                  <XAxis dataKey="date" axisLine={false} tickLine={false} minTickGap={40} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} tickFormatter={(d: string) => d.slice(0, 4)} />
                  <YAxis width={isMobile ? 48 : 70} axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} tickFormatter={(v) => formatCompactCurrency(v)} />
                  <Tooltip itemSorter={keepSeriesOrder} labelFormatter={(d) => formatDateFr(String(d))} formatter={numberFormatter((v: number) => formatCurrency(v))} contentStyle={TOOLTIP_STYLE} />
                  <Legend itemSorter={null} wrapperStyle={{ fontSize: "0.75rem" }} />
                  <Line type="monotone" dataKey="prepay" name={t("prepayOrInvest.seriesPrepay")} stroke={CHART_COLORS.primary} dot={false} strokeWidth={2.5} />
                  <Line type="monotone" dataKey="invest" name={t("prepayOrInvest.seriesInvest")} stroke={CHART_COLORS.positive} dot={false} strokeWidth={2.5} />
                </LineChart>
              </ChartContainer>
            </div>

            <div className="space-y-2 border-t pt-4 text-sm text-slate-600">
              <p>
                {data.break_even_return_pct === null
                  ? t("prepayOrInvest.breakEvenNone")
                  : t("prepayOrInvest.breakEven", { rate: formatRate(data.break_even_return_pct, 1) })}
              </p>
              {data.max_penalty > 0 && <p>{t("prepayOrInvest.maxPenalty", { amount: formatCurrency(data.max_penalty) })}</p>}
              <div className="rounded-xl bg-slate-50 p-3">
                <p className="font-medium text-slate-700">{t("prepayOrInvest.assumptionsTitle")}</p>
                <p>
                  {t("prepayOrInvest.assumptions", {
                    amount: formatCurrency(data.amount_applied),
                    date: formatDateFr(a.date),
                    mode: modeLabel(a.mode).toLowerCase(),
                    penalty: `${formatRate(a.penalty_pct, 1)} (${formatCurrency(data.penalty)})`,
                    ret: formatRate(a.annual_return_pct, 1),
                    tax: formatRate(a.tax_pct, 1),
                  })}
                </p>
              </div>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
