import { ChartContainer } from "@/components/analytics/ChartContainer"
import { CHART_COLORS } from "@/lib/chartPalette"
import { dateLocale } from "@/i18n/locale"
import { TrendingUp, ArrowUpRight, ArrowDownRight, Sparkles } from "lucide-react"
import { format } from "date-fns"
import { Trans, useTranslation } from "react-i18next"
import { 
  Card, 
  CardContent, 
  CardHeader, 
  CardTitle,
  CardDescription
} from "@/components/ui/card"
import { useIsMobile } from "@/hooks/useIsMobile"
import { formatCompactCurrency, formatCurrency } from "@/lib/utils"
import { todayLocal } from "@/lib/dates"
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine
} from "recharts"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import type { CashflowProjection } from "../types"

const safeFormat = (dateStr: string | null | undefined, formatStr: string) => {
  if (!dateStr) return "-"
  try {
    const d = new Date(dateStr)
    if (isNaN(d.getTime())) return "-"
    return format(d, formatStr, { locale: dateLocale() })
  } catch {
    return "-"
  }
}

interface ProjectionsTabProps {
  projection: CashflowProjection | null
  displayCurrency: string
  /** Vue « Tous les comptes » : la projection additionne tous les comptes actifs (pas seulement le courant). */
  allAccounts?: boolean
}

export function ProjectionsTab({ projection, displayCurrency, allAccounts = false }: ProjectionsTabProps) {
  const { t } = useTranslation("dashboard")
  const isMobile = useIsMobile()
  // Point bas le jour même : le solde ne fait que monter, une « prévision » datée d'aujourd'hui n'a pas de sens
  const lowPointIsToday = !!projection?.low_point_date && projection.low_point_date.slice(0, 10) === todayLocal()
  return (
    <div className="space-y-5 md:space-y-8">
      <div className="grid grid-cols-2 gap-3 md:gap-6 md:grid-cols-3">
        <Card className="shadow-xs border-slate-100">
          <CardHeader className="p-3 pb-1 md:p-6 md:pb-2">
            <CardDescription className="font-medium text-slate-500">
              {allAccounts ? t("projections.projectedBalanceAll") : t("projections.projectedBalanceAccount")}
            </CardDescription>
          </CardHeader>
          <CardContent className="p-3 pt-0 md:p-6 md:pt-0">
            <CardTitle className="text-xl md:text-2xl font-bold text-slate-900 whitespace-nowrap tabular-nums amount-blur">
              {formatCurrency(projection?.projected_balance || 0, displayCurrency)}
            </CardTitle>
            <div className="flex items-center gap-1.5 mt-1">
               <TrendingUp className={`h-3.5 w-3.5 ${((projection?.projected_balance || 0) >= (projection?.current_balance || 0)) ? 'text-emerald-500' : 'text-rose-500'}`} />
               <span className={`text-xs font-bold ${((projection?.projected_balance || 0) >= (projection?.current_balance || 0)) ? 'text-emerald-600' : 'text-rose-600'}`}>
                 {((projection?.projected_balance || 0) - (projection?.current_balance || 0) > 0 ? "+" : "")}
                 {formatCurrency((projection?.projected_balance || 0) - (projection?.current_balance || 0), displayCurrency)}
               </span>
            </div>
          </CardContent>
        </Card>

        <Card className="shadow-xs border-slate-100">
          <CardHeader className="p-3 pb-1 md:p-6 md:pb-2">
            <CardDescription className="font-medium text-slate-500">{t("projections.lowPoint")}</CardDescription>
          </CardHeader>
          <CardContent className="p-3 pt-0 md:p-6 md:pt-0">
            <CardTitle className="text-xl md:text-2xl font-bold text-slate-900 whitespace-nowrap tabular-nums amount-blur">
              {formatCurrency(projection?.low_point || 0, displayCurrency)}
            </CardTitle>
            <p className="text-xs text-slate-500 mt-1 font-semibold">
              {lowPointIsToday
                ? t("projections.lowPointToday")
                : t("projections.expectedOn", { date: projection?.low_point_date ? format(new Date(projection.low_point_date), "d MMMM", { locale: dateLocale() }) : "-" })}
            </p>
          </CardContent>
        </Card>

        <Card className="col-span-2 md:col-span-1 shadow-xs border-slate-100">
          <CardHeader className="p-3 pb-1 md:p-6 md:pb-2">
            <CardDescription className="font-medium text-slate-500">{t("projections.recurringFlows")}</CardDescription>
          </CardHeader>
          <CardContent className="p-3 pt-0 md:p-6 md:pt-0">
            <CardTitle className="text-2xl font-bold text-slate-900">
              {projection?.events?.length || 0}
            </CardTitle>
            <p className="text-xs text-slate-400 mt-1 uppercase font-bold tracking-tight">{t("projections.next60")}</p>
          </CardContent>
        </Card>
      </div>

      <Card className="shadow-xs border-slate-100 overflow-hidden">
        <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
          <CardTitle className="text-lg">{t("projections.chartTitle")}</CardTitle>
          <CardDescription>
            {t("projections.chartSubtitle")}
            {allAccounts && <> {t("projections.scopeAll")}</>}
          </CardDescription>
        </CardHeader>
        <CardContent className="p-2 pt-4 sm:p-6 h-[280px] md:h-[400px]">
          <ChartContainer label={t("projections.chartTitle")} width="100%" height="100%">
            <AreaChart data={projection?.points || []} margin={isMobile ? { top: 8, right: 12, left: 0, bottom: 4 } : { top: 40, right: 30, left: 20, bottom: 20 }}>
              <defs>
                <linearGradient id="colorProj" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={CHART_COLORS.primary} stopOpacity={0.2}/>
                  <stop offset="95%" stopColor={CHART_COLORS.primary} stopOpacity={0}/>
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
              <XAxis 
                dataKey="date" 
                axisLine={false} 
                tickLine={false} 
                tick={{ fontSize: 11, fill: CHART_COLORS.axis }} 
                tickFormatter={(v) => safeFormat(v, "d MMM")}
                minTickGap={30}
              />
              <YAxis 
                axisLine={false} 
                tickLine={false} 
                tick={{ fontSize: isMobile ? 11 : 12, fill: CHART_COLORS.axis }} 
                width={isMobile ? 52 : 60}
                tickFormatter={(v) => formatCompactCurrency(v, displayCurrency)}
              />
              <Tooltip itemSorter={keepSeriesOrder} 
                contentStyle={TOOLTIP_STYLE} 
                labelFormatter={(v) => format(new Date(String(v)), "EEEE d MMMM", { locale: dateLocale() })}
                formatter={numberFormatter((v: number) => [formatCurrency(v, displayCurrency), t("projections.estimatedBalance")])}
              />
              <Area type="monotone" dataKey="balance" name={t("projections.balance")} stroke={CHART_COLORS.primary} fill="url(#colorProj)" strokeWidth={4} />
              <ReferenceLine y={0} stroke={CHART_COLORS.negative} strokeDasharray="3 3" />
            </AreaChart>
          </ChartContainer>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-5 md:gap-8 lg:grid-cols-2">
         <Card className="shadow-xs border-slate-100">
           <CardHeader className="p-4 md:p-6">
             <CardTitle className="text-lg">{t("projections.nextFlows")}</CardTitle>
             <CardDescription>{t("projections.nextFlowsSubtitle")}</CardDescription>
           </CardHeader>
           <CardContent className="p-0">
             <div className="divide-y">
               {projection?.events?.slice(0, 10).map((ev, i: number) => (
                 <div key={i} className="min-h-14 p-3 md:p-4 flex items-center justify-between gap-3 hover:bg-slate-50 transition-colors">
                   <div className="flex min-w-0 items-center gap-3">
                     <div className={`h-8 w-8 shrink-0 rounded-lg flex items-center justify-center ${ev.is_income ? 'bg-emerald-100 text-emerald-600' : 'bg-rose-100 text-rose-600'}`}>
                       {ev.is_income ? <ArrowUpRight className="h-4 w-4" /> : <ArrowDownRight className="h-4 w-4" />}
                     </div>
                     <div className="min-w-0">
                       <p className="truncate text-sm font-bold text-slate-900">{ev.name}</p>
                       <p className="text-[11px] text-slate-500 font-medium uppercase">{format(new Date(ev.date), "d MMMM", { locale: dateLocale() })}</p>
                     </div>
                   </div>
                   <span className={`shrink-0 whitespace-nowrap tabular-nums text-sm font-black amount-blur ${ev.is_income ? 'text-emerald-600' : 'text-slate-900'}`}>
                     {ev.is_income ? '+' : '-'}{formatCurrency(ev.amount, displayCurrency)}
                   </span>
                 </div>
               ))}
             </div>
           </CardContent>
         </Card>

         <div className="space-y-4 md:space-y-6">
            <Card className="shadow-xs border-blue-100 bg-blue-50/20">
              <CardHeader className="p-4 md:p-6">
                <CardTitle className="text-lg flex items-center gap-2">
                  <Sparkles className="h-5 w-5 text-blue-500" />
                  {t("projections.cashAnalysis")}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 p-4 pt-0 md:p-6 md:pt-0">
                <p className="text-sm text-slate-600 leading-relaxed">
                  {(projection?.low_point || 0) >= 0 ? (
                    <Trans t={t} i18nKey="projections.staysPositive" components={{ strong: <strong /> }} />
                  ) : (
                    <Trans t={t} i18nKey="projections.goesNegative" components={{ negative: <strong className="text-rose-600" /> }} />
                  )}{" "}
                  <Trans t={t} i18nKey="projections.lowPointIs" values={{ value: formatCurrency(projection?.low_point || 0, displayCurrency) }} components={{ amount: <span className="font-bold text-slate-900 amount-blur" /> }} />
                </p>
                {(projection?.projected_balance || 0) > (projection?.current_balance || 0) && (
                  <div className="p-4 bg-white rounded-xl border border-blue-100 shadow-xs">
                     <p className="text-xs font-bold text-blue-800 uppercase mb-2">{t("projections.adviceLabel")}</p>
                     <p className="text-sm text-slate-700"><Trans t={t} i18nKey="projections.advice" values={{ value: formatCurrency((projection?.projected_balance || 0) - (projection?.current_balance || 0), displayCurrency) }} components={{ amount: <span className="font-bold amount-blur" /> }} /></p>
                  </div>
                )}
              </CardContent>
            </Card>
         </div>
      </div>
    </div>
  )
}
