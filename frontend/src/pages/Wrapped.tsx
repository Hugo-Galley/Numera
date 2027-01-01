import { ChartContainer } from "@/components/analytics/ChartContainer"
import { CHART_COLORS } from "@/lib/chartPalette"
import { useTranslation } from "react-i18next"
import { appLocale, percentSuffix } from "@/i18n/locale"
import { toast } from "sonner"
import { ErrorState } from "@/components/layout/ErrorState"
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react"
import { useSearchParams } from "react-router-dom"
import { Gift, Play, Receipt, Store, TrendingUp, Repeat, CalendarRange } from "lucide-react"
import { Bar, BarChart, CartesianGrid, Legend, Tooltip, XAxis, YAxis } from "recharts"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { WrappedStory } from "@/components/wrapped/WrappedStory"
import { Delta, hoursLabel, monthName, monthShort } from "@/components/wrapped/format"
import { formatCompactCurrency, formatCurrency } from "@/lib/utils"
import { useWorkTime } from "@/providers/WorkTimeProvider"
import type { WrappedReport } from "@/types/wrapped"
import { getAnalyticsWrapped } from "@/lib/api/analytics"
import { logger } from "@/lib/logger"

function Kpi({ label, value, delta }: { label: string; value: string; delta?: ReactNode }) {
  return (
    <Card className="shadow-xs">
      <CardContent className="space-y-1 p-4 sm:p-5">
        <p className="text-[0.6875rem] font-bold uppercase tracking-wider text-muted-foreground sm:text-xs">{label}</p>
        <p className="whitespace-nowrap text-lg font-black tabular-nums tracking-tight amount-blur min-[400px]:text-xl sm:text-2xl">{value}</p>
        <div className="min-h-5">{delta}</div>
      </CardContent>
    </Card>
  )
}

function Section({ icon, title, description, children }: { icon: ReactNode; title: string; description?: string; children: ReactNode }) {
  return (
    <Card className="shadow-xs">
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-lg">
          {icon}
          {title}
        </CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  )
}

export default function Wrapped() {
  const { t } = useTranslation("wrapped")
  const [params, setParams] = useSearchParams()
  const year = Number(params.get("year")) || new Date().getFullYear()
  const [report, setReport] = useState<WrappedReport | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadFailed, setLoadFailed] = useState(false)
  const [storyOpen, setStoryOpen] = useState(false)
  const { workTime } = useWorkTime()
  const hoursPerDay = workTime?.work_hours_per_day ?? 7
  const [narrow, setNarrow] = useState(() => typeof window !== "undefined" && window.matchMedia("(max-width: 639px)").matches)
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 639px)")
    const onChange = () => setNarrow(mq.matches)
    mq.addEventListener("change", onChange)
    return () => mq.removeEventListener("change", onChange)
  }, [])

  // Numéro de la dernière requête : la réponse d'une année quittée entre-temps est ignorée
  const requestId = useRef(0)
  const load = useCallback(async () => {
    const id = ++requestId.current
    setLoading(true)
    setLoadFailed(false)
    setReport(null)
    try {
      const data = await getAnalyticsWrapped<WrappedReport>(`?year=${year}`)
      if (id === requestId.current) setReport(data)
    } catch (error) {
      if (id !== requestId.current) return
      logger.error("Erreur lors du chargement du bilan annuel", error)
      setLoadFailed(true)
      toast.error(t("wrapped.impossibleDeChargerLeBilan"))
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }, [year, t])

  useEffect(() => {
    load()
  }, [load])

  const years = report?.available_years.length ? report.available_years : [year]
  const prev = report?.previous ?? null
  const period = report?.is_partial ? t("wrappedPage.periodPartial", { month: monthName(report.months_covered) }) : t("wrappedPage.periodFull")

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-black tracking-tight md:text-3xl">{t("wrapped.bilanAnnuel")}</h1>
          <p className="text-muted-foreground">{t("wrapped.tonAnneeEnChiffresComparee")}</p>
        </div>
        <Select value={String(year)} onValueChange={(v) => setParams({ year: v })}>
          <SelectTrigger aria-label={t("wrapped.annee")} className="h-11 w-full text-base sm:h-10 sm:w-32 sm:text-sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {years.map((y) => (
              <SelectItem key={y} value={String(y)}>
                {y}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {loading ? (
        <div className="space-y-6">
          <Skeleton className="h-44 w-full rounded-2xl" />
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-28" />
            ))}
          </div>
          <Skeleton className="h-72 w-full" />
        </div>
      ) : loadFailed ? (
        <ErrorState message={t("wrapped.leBilanAnnuelNA")} onRetry={load} />
      ) : !report || !report.has_data ? (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-16 text-center">
            <Gift className="h-10 w-10 text-slate-300" />
            <p className="font-semibold">{t("wrappedPage.noData", { year })}</p>
            <p className="text-sm text-muted-foreground">{t("wrapped.importeOuSaisisDesTransactions")}</p>
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="theme-island relative overflow-hidden rounded-2xl bg-linear-to-br from-slate-950 via-indigo-950 to-slate-900 p-5 text-white shadow-md sm:p-8">
            <div className="flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-1">
                <p className="text-xs font-bold uppercase tracking-[0.2em] text-white/60">{period}</p>
                <p className="text-5xl font-black tracking-tight sm:text-6xl">{report.year}</p>
                <p className="text-white/70">
                  {t("wrappedPage.lead", { count: report.totals.expense_count.toLocaleString(appLocale()), top: report.top_merchants.length ? t("wrappedPage.leadTop", { merchant: report.top_merchants[0].merchant }) : t("wrappedPage.leadNone") })}
                </p>
              </div>
              <Button size="lg" onClick={() => setStoryOpen(true)} className="h-12 w-full bg-white sm:w-auto text-slate-950 hover:bg-white/90">
                <Play className="mr-2 h-4 w-4" /> {t("wrapped.revivreMonAnnee")}
              </Button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
            <Kpi
              label={t("wrapped.revenus")}
              value={formatCurrency(report.totals.income)}
              delta={prev && <Delta value={prev.income_change_pct} vsYear={prev.year} />}
            />
            <Kpi
              label={t("wrapped.depensesReelles")}
              value={formatCurrency(report.totals.real_expenses)}
              delta={prev && <Delta value={prev.real_expenses_change_pct} higherIsBetter={false} vsYear={prev.year} />}
            />
            <Kpi
              label={t("wrapped.tauxDEpargne")}
              value={`${report.totals.savings_rate.toLocaleString(appLocale())}${percentSuffix()}`}
              delta={prev && <Delta value={prev.savings_rate_change_pts} unit="pts" vsYear={prev.year} />}
            />
            <Kpi
              label={t("wrapped.patrimoine")}
              value={`${report.totals.net_worth_change >= 0 ? "+" : ""}${formatCurrency(report.totals.net_worth_change)}`}
              delta={
                report.net_worth_change_pct !== null && (
                  <span className="text-sm text-muted-foreground">
                    {report.net_worth_change_pct > 0 ? "+" : ""}
                    {t("wrappedPage.onTheYear", { pct: report.net_worth_change_pct.toLocaleString(appLocale()) + percentSuffix() })}
                  </span>
                )
              }
            />
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <Section icon={<CalendarRange className="h-5 w-5 text-slate-400" />} title={t("wrapped.moisParMois")}>
                <div className="h-60 sm:h-72">
                  <ChartContainer label={t("wrapped.moisParMois")} width="100%" height="100%">
                    <BarChart data={report.months} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
                      <XAxis dataKey="month" tickFormatter={(m: number) => (narrow ? monthShort(m).charAt(0).toUpperCase() : monthShort(m))} axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} interval={0} />
                      <YAxis axisLine={false} tickLine={false} tick={{ fontSize: "0.75rem", fill: CHART_COLORS.axis }} tickFormatter={(v: number) => formatCompactCurrency(v)} width={52} />
                      <Tooltip itemSorter={keepSeriesOrder}
                        labelFormatter={(m) => monthName(Number(m))}
                        formatter={numberFormatter((v: number) => formatCurrency(v))}
                        contentStyle={TOOLTIP_STYLE}
                      />
                      <Legend itemSorter={null} wrapperStyle={{ fontSize: "0.75rem" }} />
                      <Bar dataKey="income" name={t("wrapped.revenus")} fill={CHART_COLORS.positive} radius={[4, 4, 0, 0]} />
                      <Bar dataKey="real_expenses" name={t("shared.depenses")} fill={CHART_COLORS.negative} radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ChartContainer>
                </div>
                <div className="mt-4 grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
                  {report.most_expensive_month && (
                    <p>
                      <span className="text-muted-foreground">{t("wrapped.moisLePlusCher")} </span>
                      <span className="font-semibold capitalize">{monthName(report.most_expensive_month.month)}</span>{" "}
                      <span className="amount-blur">({formatCurrency(report.most_expensive_month.real_expenses)})</span>
                    </p>
                  )}
                  {report.thriftiest_month && (
                    <p>
                      <span className="text-muted-foreground">{t("wrapped.moisLePlusSobre")} </span>
                      <span className="font-semibold capitalize">{monthName(report.thriftiest_month.month)}</span>{" "}
                      <span className="amount-blur">({formatCurrency(report.thriftiest_month.real_expenses)})</span>
                    </p>
                  )}
                </div>
              </Section>
            </div>

            <Section icon={<Receipt className="h-5 w-5 text-slate-400" />} title={t("wrapped.plusGrosPostes")}>
              <ol className="space-y-3">
                {report.top_categories.map((c) => (
                  <li key={c.name} className="space-y-1">
                    <div className="flex justify-between gap-3 text-sm">
                      <span className="min-w-0 truncate font-medium">{c.name}</span>
                      <span className="shrink-0 whitespace-nowrap font-bold amount-blur">{formatCurrency(c.total)}</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-slate-100">
                      <div className="h-1.5 rounded-full" style={{ width: `${c.percentage}%`, backgroundColor: c.color || "#0f172a" }} />
                    </div>
                    {hoursLabel(c.work_hours, hoursPerDay) && (
                      <p className="text-[0.6875rem] text-muted-foreground amount-blur">{hoursLabel(c.work_hours, hoursPerDay)}</p>
                    )}
                  </li>
                ))}
              </ol>
            </Section>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Section icon={<Store className="h-5 w-5 text-slate-400" />} title={t("wrapped.topMarchands")}>
              <ol className="space-y-2">
                {report.top_merchants.map((m, i) => (
                  <li key={m.merchant} className="flex items-center justify-between gap-3 text-sm">
                    <span className="truncate">
                      <span className="mr-2 font-bold text-muted-foreground">{i + 1}</span>
                      {m.merchant}
                    </span>
                    <span className="shrink-0 whitespace-nowrap font-bold amount-blur">{formatCurrency(m.total)}</span>
                  </li>
                ))}
              </ol>
              {report.biggest_expense && (
                <div className="mt-5 rounded-xl border bg-slate-50/60 p-4 text-sm">
                  <p className="text-xs font-bold uppercase tracking-widest text-muted-foreground">{t("wrapped.plusGrosseDepense")}</p>
                  <p className="mt-1">
                    <span className="font-black amount-blur">{formatCurrency(report.biggest_expense.amount)}</span> · {report.biggest_expense.merchant}
                    <span className="text-muted-foreground">
                      {" "}
                      {t("wrappedPage.onDate", { date: new Date(report.biggest_expense.date).toLocaleDateString(appLocale(), { day: "numeric", month: "long" }) })}
                    </span>
                  </p>
                  {hoursLabel(report.biggest_expense.work_hours, hoursPerDay) && (
                    <p className="text-xs text-muted-foreground amount-blur">{hoursLabel(report.biggest_expense.work_hours, hoursPerDay)}</p>
                  )}
                </div>
              )}
            </Section>

            <div className="space-y-6">
              <Section icon={<TrendingUp className="h-5 w-5 text-slate-400" />} title={t("wrapped.patrimoineInvestissements")}>
                <dl className="grid grid-cols-2 gap-4 text-sm">
                  {[
                    [t("wrappedPage.startOfYear"), formatCurrency(report.totals.net_worth_start)],
                    [report.is_partial ? t("wrapped.aujourdHui") : t("wrappedPage.endOfYear"), formatCurrency(report.totals.net_worth_end)],
                    [t("shared.invested"), formatCurrency(report.totals.invested)],
                    [t("shared.dividends"), formatCurrency(report.totals.dividends)],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt className="text-muted-foreground">{label}</dt>
                      <dd className="whitespace-nowrap text-base font-black tabular-nums amount-blur min-[400px]:text-lg">{value}</dd>
                    </div>
                  ))}
                </dl>
                {prev && <Delta value={prev.invested_change_pct} vsYear={prev.year} className="mt-2" />}
              </Section>

              <Section
                icon={<Repeat className="h-5 w-5 text-slate-400" />}
                title={t("wrapped.abonnements")}
                description={t("wrappedPage.paidPeriod", { amount: formatCurrency(report.totals.subscriptions_cost) })}
              >
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-widest text-muted-foreground">{t("shared.nouveaux")}</p>
                    {report.new_subscriptions.length ? (
                      <ul className="mt-1 space-y-0.5">
                        {report.new_subscriptions.map((s) => (
                          <li key={s.name}>{s.name}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="mt-1 text-muted-foreground">{t("shared.aucun")}</p>
                    )}
                  </div>
                  <div>
                    <p className="text-xs font-bold uppercase tracking-widest text-muted-foreground">{t("shared.arretes")}</p>
                    {report.stopped_subscriptions.length ? (
                      <>
                        <ul className="mt-1 space-y-0.5">
                          {report.stopped_subscriptions.map((s) => (
                            <li key={s.name}>{s.name}</li>
                          ))}
                        </ul>
                        <p className="mt-1 font-semibold text-emerald-600 amount-blur">
                          {t("wrappedPage.savedPerYear", { amount: formatCurrency(report.stopped_subscriptions_yearly_saving) })}
                        </p>
                      </>
                    ) : (
                      <p className="mt-1 text-muted-foreground">{t("shared.aucun")}</p>
                    )}
                  </div>
                </div>
              </Section>
            </div>
          </div>

          {storyOpen && <WrappedStory report={report} onClose={() => setStoryOpen(false)} />}
        </>
      )}
    </div>
  )
}
