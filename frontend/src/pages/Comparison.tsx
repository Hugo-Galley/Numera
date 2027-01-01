import { monthName } from "@/i18n/locale"
import { useTranslation } from "react-i18next"
import { formatCurrency, formatRate } from "@/lib/utils"
import { useState, useEffect, useEffectEvent, useMemo, useRef } from "react"
import { 
  ArrowUpRight, 
  ArrowDownRight, 
  Minus,
  ArrowRight
} from "lucide-react"
import { useDrilldown } from "@/hooks/useDrilldown"
import { ErrorState } from "@/components/layout/ErrorState"
import { 
  Card, 
  CardContent, 
  CardDescription, 
  CardHeader, 
  CardTitle 
} from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { 
  Select, 
  SelectContent, 
  SelectItem, 
  SelectTrigger, 
  SelectValue 
} from "@/components/ui/select"
import { Badge } from "@/components/ui/badge"
import { toast } from "sonner"
import { yearOptions } from "@/lib/years"
import { getAnalyticsMonthComparison } from "@/lib/api/analytics"
import type { ApiResponse } from "@/lib/api/types"
import { logger } from "@/lib/logger"

/** Comparaison des deux périodes : chiffres, écarts et variations calculés par le backend. */
type MonthComparison = ApiResponse<"/analytics/month-comparison", "get">

export default function Comparison() {
  const { t } = useTranslation("month")
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  // Dernière requête lancée : une réponse en retard d'une combinaison précédente est ignorée
  const requestId = useRef(0)
  const { openDrilldown } = useDrilldown()
  // Montant cliquable : transactions de la catégorie sur la période correspondante (A ou B)
  const amountButton = (row: { name: string; id: number | null }, value: number, month: string, year: string, className = "") => (
    <button
      type="button"
      title={t("shared.voirLesTransactions")}
      disabled={value <= 0}
      onClick={() => openDrilldown({ month: Number(month), year: Number(year), label: row.name, categoryId: row.id })}
      className={`amount-blur rounded tabular-nums underline-offset-2 enabled:hover:underline disabled:cursor-default ${className}`}
    >
      {formatCurrency(value)}
    </button>
  )
  
  // Period A (Base)
  const [monthA, setMonthA] = useState(String(new Date().getMonth() + 1))
  const [yearA, setYearA] = useState(String(new Date().getFullYear()))

  // Period B (Comparison)
  const prevDate = new Date()
  prevDate.setMonth(prevDate.getMonth() - 1)
  const [monthB, setMonthB] = useState(String(prevDate.getMonth() + 1))
  const [yearB, setYearB] = useState(String(prevDate.getFullYear()))
  const [data, setData] = useState<MonthComparison | null>(null)

  const months = Array.from({ length: 12 }, (_, i) => monthName(i + 1))

  const loadComparisonData = async () => {
    const id = ++requestId.current
    setLoading(true)
    setFailed(false)
    setData(null)  // jamais l'ancienne période sous le nouveau libellé
    try {
      const res = await getAnalyticsMonthComparison(`?month_a=${monthA}&year_a=${yearA}&month_b=${monthB}&year_b=${yearB}`)
      if (id !== requestId.current) return
      setData(res)
    } catch (error) {
      if (id !== requestId.current) return
      logger.error("Comparison load error:", error)
      setFailed(true)
      toast.error(t("comparison.erreurLorsDuChargementDe"))
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }

  const reloadComparison = useEffectEvent(() => { loadComparisonData() })
  useEffect(() => {
    reloadComparison()
  }, [monthA, yearA, monthB, yearB])

  // Lignes déjà triées par écart décroissant par le serveur ; seule la mise en forme se fait ici
  const comparisonRows = useMemo(() => (data?.categories ?? []).map((c) => ({
    name: c.category.name,
    id: c.category.id ?? null,
    color: c.category.color,
    valA: c.total_a,
    valB: c.total_b,
    diff: c.diff,
    diffPct: c.diff_pct ?? null,
  })), [data])

  return (
    <div className="space-y-6 pb-10 md:space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight md:text-3xl">{t("comparison.comparaisonMensuelle")}</h1>
        <p className="text-slate-500 mt-1">{t("comparison.comparezVosRevenusEtDepenses")}</p>
      </div>

      <div className="flex flex-col gap-3 rounded-2xl border bg-white p-4 shadow-xs md:flex-row md:flex-wrap md:items-center md:gap-4">
        <div className="grid grid-cols-[1fr_6.5rem] items-center gap-2 md:flex md:gap-3">
          <Badge className="col-span-2 w-fit bg-slate-900">{t("comparison.periodeA")}</Badge>
          <Select value={monthA} onValueChange={setMonthA}>
            <SelectTrigger aria-label={t("comparison.monthOf", { period: t("comparison.periodeA") })} className="h-11 w-full text-base md:h-10 md:w-[8.125rem] md:text-sm"><SelectValue /></SelectTrigger>
            <SelectContent>{months.map((m, i) => <SelectItem key={i+1} value={String(i+1)}>{m}</SelectItem>)}</SelectContent>
          </Select>
          <Select value={yearA} onValueChange={setYearA}>
            <SelectTrigger aria-label={t("comparison.yearOf", { period: t("comparison.periodeA") })} className="h-11 w-full text-base md:h-10 md:w-[6.25rem] md:text-sm"><SelectValue /></SelectTrigger>
            <SelectContent>{yearOptions(yearA, yearB).map(y => <SelectItem key={y} value={String(y)}>{y}</SelectItem>)}</SelectContent>
          </Select>
        </div>

        <div className="flex w-10 items-center justify-center self-center">
          <ArrowRight className="rotate-90 text-slate-300 md:rotate-0" />
        </div>

        <div className="grid grid-cols-[1fr_6.5rem] items-center gap-2 md:flex md:gap-3">
          <Badge variant="outline" className="col-span-2 w-fit border-slate-300 text-slate-500">{t("comparison.periodeB")}</Badge>
          <Select value={monthB} onValueChange={setMonthB}>
            <SelectTrigger aria-label={t("comparison.monthOf", { period: t("comparison.periodeB") })} className="h-11 w-full text-base md:h-10 md:w-[8.125rem] md:text-sm"><SelectValue /></SelectTrigger>
            <SelectContent>{months.map((m, i) => <SelectItem key={i+1} value={String(i+1)}>{m}</SelectItem>)}</SelectContent>
          </Select>
          <Select value={yearB} onValueChange={setYearB}>
            <SelectTrigger aria-label={t("comparison.yearOf", { period: t("comparison.periodeB") })} className="h-11 w-full text-base md:h-10 md:w-[6.25rem] md:text-sm"><SelectValue /></SelectTrigger>
            <SelectContent>{yearOptions(yearA, yearB).map(y => <SelectItem key={y} value={String(y)}>{y}</SelectItem>)}</SelectContent>
          </Select>
        </div>
      </div>

      {failed && <ErrorState message={t("comparison.laComparaisonNAPas")} onRetry={loadComparisonData} />}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 md:gap-6 [&>*:last-child]:col-span-2 md:[&>*:last-child]:col-span-1">
        <Card>
          <CardHeader className="p-4 pb-2 md:p-6 md:pb-2"><CardDescription>{t("comparison.ecartRevenus")}</CardDescription></CardHeader>
          <CardContent className="p-4 pt-0 md:p-6 md:pt-0">
            <CardTitle className="whitespace-nowrap text-xl font-bold tabular-nums md:text-2xl">
              <span className="amount-blur">
                {data ? formatCurrency(data.income.diff) : "-"}
              </span>
            </CardTitle>
            {data && (
              <div className="flex items-center gap-1 mt-1">
                {data.income.diff >= 0 ? (
                  <ArrowUpRight className="h-4 w-4 text-emerald-500" />
                ) : (
                  <ArrowDownRight className="h-4 w-4 text-rose-500" />
                )}
                <span className={`text-xs font-bold ${data.income.diff >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                  {data.income.diff_pct != null ? formatRate(data.income.diff_pct, 1) : "—"}
                </span>
              </div>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="p-4 pb-2 md:p-6 md:pb-2"><CardDescription>{t("comparison.ecartDepenses")}</CardDescription></CardHeader>
          <CardContent className="p-4 pt-0 md:p-6 md:pt-0">
            <CardTitle className="whitespace-nowrap text-xl font-bold tabular-nums md:text-2xl">
              <span className="amount-blur">
                {data ? formatCurrency(data.expenses.diff) : "-"}
              </span>
            </CardTitle>
            {data && (
              <div className="flex items-center gap-1 mt-1">
                {data.expenses.diff <= 0 ? (
                  <ArrowDownRight className="h-4 w-4 text-emerald-500" />
                ) : (
                  <ArrowUpRight className="h-4 w-4 text-rose-500" />
                )}
                <span className={`text-xs font-bold ${data.expenses.diff <= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                  {data.expenses.diff_pct != null ? formatRate(data.expenses.diff_pct, 1) : "—"}
                </span>
              </div>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="p-4 pb-2 md:p-6 md:pb-2"><CardDescription>{t("comparison.ecartEpargne")}</CardDescription></CardHeader>
          <CardContent className="p-4 pt-0 md:p-6 md:pt-0">
            <CardTitle className="whitespace-nowrap text-xl font-bold tabular-nums md:text-2xl">
              <span className="amount-blur">
                {data ? formatCurrency(data.savings.diff) : "-"}
              </span>
            </CardTitle>
            {data && (
              <div className="flex items-center gap-1 mt-1">
                {data.savings.diff >= 0 ? (
                  <ArrowUpRight className="h-4 w-4 text-emerald-500" />
                ) : (
                  <ArrowDownRight className="h-4 w-4 text-rose-500" />
                )}
                <span className={`text-xs font-bold ${data.savings.diff >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                  {t("comparison.evolutionNette")}
                </span>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="p-4 md:p-6">
          <CardTitle>{t("comparison.detailParCategorie")}</CardTitle>
          <CardDescription>{t("comparison.variationDesDepensesEntreLes")}</CardDescription>
        </CardHeader>
        <CardContent className="p-4 pt-0 md:p-6 md:pt-0">
          <ul className="divide-y divide-slate-100 md:hidden">
            {comparisonRows.map((row) => (
              <li key={row.name} className="space-y-1.5 py-3">
                <div className="flex items-center justify-between gap-3">
                  <div className="flex min-w-0 items-center gap-2 font-medium">
                    <div className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: row.color || "#cbd5e1" }} />
                    <span className="truncate">{row.name}</span>
                  </div>
                  <div className={`flex shrink-0 items-center gap-1 whitespace-nowrap font-bold tabular-nums ${row.diff > 0 ? "text-rose-600" : row.diff < 0 ? "text-emerald-600" : "text-slate-400"}`}>
                    {row.diff > 0 ? <ArrowUpRight className="h-3.5 w-3.5" /> : row.diff < 0 ? <ArrowDownRight className="h-3.5 w-3.5" /> : <Minus className="h-3.5 w-3.5" />}
                    <span className="amount-blur">{formatCurrency(Math.abs(row.diff))}</span>
                    <span className="ml-1 text-xs">{row.diffPct === null ? (row.diff > 0 ? "nouveau" : "—") : formatRate(row.diffPct, 1, row.diffPct > 0)}</span>
                  </div>
                </div>
                <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 text-xs text-slate-500">
                  <span className="min-w-0">
                    <span className="block truncate">{months[parseInt(monthA, 10) - 1] || "A"} {yearA}</span>
                    {amountButton(row, row.valA, monthA, yearA, "block min-h-10 whitespace-nowrap font-semibold text-slate-700")}
                  </span>
                  <span className="text-[0.6875rem] font-semibold uppercase text-slate-400">{t("comparison.versus")}</span>
                  <span className="min-w-0 text-right">
                    <span className="block truncate">{months[parseInt(monthB, 10) - 1] || "B"} {yearB}</span>
                    {amountButton(row, row.valB, monthB, yearB, "ml-auto block min-h-10 whitespace-nowrap font-semibold text-slate-700")}
                  </span>
                </div>
              </li>
            ))}
            {comparisonRows.length === 0 && !loading && (
              <li className="py-10 text-center text-slate-400">{t("comparison.selectionnezDeuxPeriodesPourComparer")}</li>
            )}
          </ul>
          <div className="hidden overflow-x-auto md:block">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t("comparison.categorie")}</TableHead>
                  {/* Même ordre que les sélecteurs : période A puis période B */}
                  <TableHead className="text-right">{months[parseInt(monthA, 10)-1] || "A"} {yearA}</TableHead>
                  <TableHead className="text-right">{months[parseInt(monthB, 10)-1] || "B"} {yearB}</TableHead>
                  <TableHead className="text-right">{t("comparison.ecart")}</TableHead>
                  <TableHead className="text-right">%</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {comparisonRows.map((row) => (
                  <TableRow key={row.name}>
                    <TableCell className="font-medium">
                      <div className="flex items-center gap-2">
                        <div className="h-2 w-2 rounded-full" style={{ backgroundColor: row.color || "#cbd5e1" }} />
                        {row.name}
                      </div>
                    </TableCell>
                    <TableCell className="text-right">{amountButton(row, row.valA, monthA, yearA)}</TableCell>
                    <TableCell className="text-right">{amountButton(row, row.valB, monthB, yearB)}</TableCell>
                    <TableCell className={`text-right font-bold ${row.diff > 0 ? "text-rose-600" : row.diff < 0 ? "text-emerald-600" : "text-slate-400"}`}>
                      <div className="flex items-center justify-end gap-1">
                        {row.diff > 0 ? <ArrowUpRight className="h-3 w-3" /> : row.diff < 0 ? <ArrowDownRight className="h-3 w-3" /> : <Minus className="h-3 w-3" />}
                        <span className="amount-blur">{formatCurrency(Math.abs(row.diff))}</span>
                      </div>
                    </TableCell>
                    <TableCell className={`text-right text-xs font-bold ${row.diff > 0 ? "text-rose-500" : row.diff < 0 ? "text-emerald-500" : "text-slate-400"}`}>
                      {row.diffPct === null ? (row.diff > 0 ? "nouveau" : "—") : formatRate(row.diffPct, 1, row.diffPct > 0)}
                    </TableCell>
                  </TableRow>
                ))}
                {comparisonRows.length === 0 && !loading && (
                  <TableRow><TableCell colSpan={5} className="text-center py-10 text-slate-400">{t("comparison.selectionnezDeuxPeriodesPourComparer")}</TableCell></TableRow>
                )}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
