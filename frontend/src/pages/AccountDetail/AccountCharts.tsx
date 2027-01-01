import { ChartContainer } from "@/components/analytics/ChartContainer"
import { CHART_COLORS } from "@/lib/chartPalette"
import { dateLocale } from "@/i18n/locale"
import { Activity } from "lucide-react"
import { useTranslation } from "react-i18next"
import { Area, AreaChart, CartesianGrid, Tooltip, XAxis, YAxis } from "recharts"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { format } from "date-fns"
import type { AccountDetailView } from "./useAccountDetail"

/** Graphiques d'évolution du compte (et de performance pour un compte d'investissement). */
export function AccountCharts({ ctx }: { ctx: AccountDetailView }) {
  const { t } = useTranslation("accountDetail")
  const { formatCurrency, investmentData, isInvestment, perfHistory, timeseries } = ctx
  const investmentAreaData: ReadonlyArray<object> = investmentData?.totals?.value_source === "positions" ? perfHistory : (investmentData?.value_series || [])
  return (
    <>
      {/* Charts Section */}
      <div className="w-full space-y-8">
        <Card className="shadow-xs overflow-hidden border-slate-100 w-full">
          <CardHeader className="bg-slate-50/50 border-b pb-4 flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-lg font-bold">{isInvestment ? t("charts.capitalTitle") : t("charts.balanceTitle")}</CardTitle>
              <CardDescription>{t("charts.history")}</CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant="outline" className="bg-white">{t("charts.overview")}</Badge>
            </div>
          </CardHeader>
          <CardContent className="p-0 h-[18.75rem] md:h-[28.125rem] w-full">
            <ChartContainer label={isInvestment ? t("charts.capitalTitle") : t("charts.balanceTitle")} width="100%" height="100%">
              {isInvestment ? (
                <AreaChart data={investmentAreaData} margin={{ top: 20, right: 0, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="colorInv" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor={CHART_COLORS.ink} stopOpacity={0.1}/><stop offset="95%" stopColor={CHART_COLORS.ink} stopOpacity={0}/></linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
                  <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.muted }} tickFormatter={(val) => format(new Date(val), "dd/MM")} minTickGap={40} />
                  <YAxis hide domain={['auto', 'auto']} />
                  <Tooltip itemSorter={keepSeriesOrder} labelFormatter={(val) => format(new Date(String(val)), "PPP", { locale: dateLocale() })} formatter={numberFormatter((val: number, name: string) => [formatCurrency(val), name === "net_invested" ? t("charts.invested") : t("shared.value")])} contentStyle={TOOLTIP_STYLE} />
                  <Area type="monotone" dataKey="current_value" stroke={CHART_COLORS.ink} fillOpacity={1} fill="url(#colorInv)" strokeWidth={4} />
                  {investmentData?.totals?.value_source === "positions" && (
                    <Area type="stepAfter" dataKey="net_invested" stroke={CHART_COLORS.muted} strokeDasharray="5 4" fill="none" strokeWidth={2} />
                  )}
                </AreaChart>
              ) : (
                <AreaChart data={timeseries?.balance_points || []} margin={{ top: 20, right: 0, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="colorBalance" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor={CHART_COLORS.ink} stopOpacity={0.1}/><stop offset="95%" stopColor={CHART_COLORS.ink} stopOpacity={0}/></linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
                  <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.muted }} tickFormatter={(val) => format(new Date(val), "dd/MM")} minTickGap={40} />
                  <YAxis hide domain={['auto', 'auto']} />
                  <Tooltip itemSorter={keepSeriesOrder} labelFormatter={(val) => format(new Date(String(val)), "PPP", { locale: dateLocale() })} formatter={numberFormatter((val: number) => [formatCurrency(val), t("shared.balance")])} contentStyle={TOOLTIP_STYLE} />
                  <Area type="monotone" dataKey="running_balance" stroke={CHART_COLORS.ink} fillOpacity={1} fill="url(#colorBalance)" strokeWidth={4} />
                </AreaChart>
              )}
            </ChartContainer>
          </CardContent>
        </Card>

        {isInvestment && (
          <Card className="shadow-xs overflow-hidden border-slate-100 w-full">
            <CardHeader className="bg-slate-50/50 border-b pb-4 flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-lg font-bold">{t("charts.unrealizedTitle")}</CardTitle>
                <CardDescription>{t("charts.unrealizedHint")}</CardDescription>
              </div>
              <Activity className="h-4 w-4 text-slate-400" />
            </CardHeader>
            <CardContent className="p-0 h-[15.625rem] md:h-[21.875rem] w-full">
              <ChartContainer label={t("charts.unrealizedTitle")} width="100%" height="100%">
                <AreaChart data={perfHistory} margin={{ top: 20, right: 0, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="colorPerf" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor={CHART_COLORS.positive} stopOpacity={0.1}/><stop offset="95%" stopColor={CHART_COLORS.positive} stopOpacity={0}/></linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
                  <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.muted }} tickFormatter={(val) => format(new Date(val), "dd/MM")} minTickGap={40} />
                  <YAxis hide domain={['auto', 'auto']} />
                  <Tooltip itemSorter={keepSeriesOrder} labelFormatter={(val) => format(new Date(String(val)), "PPP", { locale: dateLocale() })} formatter={numberFormatter((val: number) => [formatCurrency(val), t("shared.performance")])} contentStyle={TOOLTIP_STYLE} />
                  <Area type="monotone" dataKey="gain_eur" stroke={CHART_COLORS.positive} fillOpacity={1} fill="url(#colorPerf)" strokeWidth={4} />
                </AreaChart>
              </ChartContainer>
            </CardContent>
          </Card>
        )}
      </div>
    </>
  )
}
