import { ChartContainer } from "@/components/analytics/ChartContainer"
import { CHART_COLORS } from "@/lib/chartPalette"
import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { Activity, TrendingUp, Zap } from "lucide-react"
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ReferenceLine, Tooltip, XAxis, YAxis } from "recharts"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { formatCompactCurrency, formatCurrency, formatRate } from "@/lib/utils"
import type { SavingsCtx } from "./useSavings"

/** Section 2 : dynamique et flux. */
export function FlowsSection({ ctx }: { ctx: SavingsCtx }) {
  const { t } = useTranslation("savings")
  const { analytics, history, isMobile, period, shareLabel } = ctx
  return (
    <>
      {/* SECTION 2 : DYNAMIQUE ET FLUX */}
      <section className="space-y-4 md:space-y-6">
        <div className="flex items-center gap-2 border-b pb-2">
          <Activity className="h-5 w-5 text-slate-400" />
          <h2 className="text-xl font-bold text-slate-900">{t("flowsSection.dynamiqueFlux")}</h2>
        </div>

        <div className="grid gap-4 md:gap-6 grid-cols-1 md:grid-cols-2">
          <Card className="shadow-xs border-slate-100 hover:shadow-md transition-shadow">
            <CardContent className="p-4 md:p-6">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-3">
                  <div className="h-10 w-10 bg-blue-50 rounded-xl flex items-center justify-center">
                    <Zap className="h-5 w-5 text-blue-600" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-slate-500">{i18n.t("misc.flowTitle", { ns: "savings", period: period === "all-time" ? t("flowsSection.total") : t("shared.mensuel") })}</p>
                    <p className="whitespace-nowrap text-2xl font-bold tabular-nums text-slate-900">
                      {formatCurrency(analytics?.epargne_realisee || 0)}
                    </p>
                  </div>
                </div>
              </div>
              <div className="pt-4 border-t border-slate-100">
                <div className="h-10 w-full mb-3">
                  <ChartContainer decorative width="100%" height="100%">
                    <BarChart layout="vertical" data={[{
                      name: 'Flux',
                      Cash: analytics?.reste_tresorerie || 0,
                      Investissements: analytics?.investissements_du_mois || 0
                    }]} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
                      <XAxis type="number" hide />
                      <YAxis dataKey="name" type="category" hide />
                      <Tooltip itemSorter={keepSeriesOrder} cursor={{fill: 'transparent'}} formatter={numberFormatter((v: number, _n: string, item: { payload?: Record<string, unknown> }) => shareLabel(v, item?.payload, ['Cash', 'Investissements']))} contentStyle={TOOLTIP_STYLE} />
                      <ReferenceLine x={0} stroke={CHART_COLORS.gridStrong} />
                      <Bar dataKey="Cash" name={i18n.t("misc.cash", { ns: "savings" })} stackId="a" fill={(analytics?.reste_tresorerie || 0) >= 0 ? "#94a3b8" : "#f43f5e"} radius={[4, 4, 4, 4]} barSize={12} />
                      <Bar dataKey="Investissements" name={i18n.t("shared.investments", { ns: "savings" })} stackId="a" fill={CHART_COLORS.ink} radius={[4, 4, 4, 4]} barSize={12} />
                    </BarChart>
                  </ChartContainer>
                </div>
                <div className="flex justify-between items-center">
                  <div>
                    <div className="flex items-center gap-1.5">
                      <div className={`w-2 h-2 rounded-full ${(analytics?.reste_tresorerie || 0) >= 0 ? 'bg-slate-400' : 'bg-rose-500'}`} />
                      <p className="text-[0.6875rem] uppercase tracking-wider text-slate-400 font-bold">{t("flowsSection.resteEnTresorerie")}</p>
                    </div>
                    <p className="font-semibold text-slate-700 text-sm mt-0.5">{formatCurrency(analytics?.reste_tresorerie || 0)}</p>
                  </div>
                  <div className="text-right">
                    <div className="flex items-center justify-end gap-1.5">
                      <div className="w-2 h-2 rounded-full bg-slate-900" />
                      <p className="text-[0.6875rem] uppercase tracking-wider text-slate-400 font-bold">{t("shared.investments")}</p>
                    </div>
                    <p className="font-semibold text-slate-700 text-sm mt-0.5">{formatCurrency(analytics?.investissements_du_mois || 0)}</p>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="shadow-xs border-slate-100 hover:shadow-md transition-shadow">
            <CardContent className="p-4 md:p-6">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-3">
                  <div className="h-10 w-10 bg-amber-50 rounded-xl flex items-center justify-center">
                    <TrendingUp className="h-5 w-5 text-amber-600" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-slate-500">{i18n.t("misc.interestTitle", { ns: "savings", period: period === "all-time" ? t("flowsSection.cumules") : i18n.t("misc.ofMonth", { ns: "savings" }) })}</p>
                    <p className="whitespace-nowrap text-2xl font-bold tabular-nums text-slate-900">
                      {formatCurrency(analytics?.interets_totaux || 0)}
                    </p>
                  </div>
                </div>
              </div>
              <div className="pt-4 border-t border-slate-100">
                 <p className="text-sm text-slate-500">
                   {t("flowsSection.lArgentQuiTravaillePour")}
                 </p>
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="grid gap-4 md:gap-6 grid-cols-1 lg:grid-cols-2">
          <Card className="shadow-xs border-slate-100">
            <CardHeader className="pb-4">
              <CardTitle className="text-base">{t("flowsSection.historiqueDesFluxDEpargne")}</CardTitle>
              <CardDescription>{t("flowsSection.repartitionDeVotreEpargneMensuelle")}</CardDescription>
            </CardHeader>
            <CardContent className="h-[16.25rem] px-2 md:h-[18.75rem] md:px-6">
              <ChartContainer label={t("flowsSection.historiqueDesFluxDEpargne")} width="100%" height="100%">
                <BarChart data={history} margin={{ top: 10, right: 10, left: isMobile ? -8 : -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
                  <XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} dy={10} interval="preserveStartEnd" minTickGap={12} />
                  <YAxis axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} tickFormatter={(v) => formatCompactCurrency(v)} />
                  <Tooltip itemSorter={keepSeriesOrder} cursor={{ fill: CHART_COLORS.hover }} formatter={numberFormatter((v: number, _n: string, item: { payload?: Record<string, unknown> }) => shareLabel(v, item?.payload, ['cash_flow', 'investissements', 'interets']))} contentStyle={TOOLTIP_STYLE} />
                  <Legend itemSorter={null} verticalAlign="top" height={36} wrapperStyle={{ fontSize: '0.75rem', paddingBottom: '20px' }}/>
                  <Bar dataKey="cash_flow" name={i18n.t("misc.cashLeft", { ns: "savings" })} stackId="a" fill={CHART_COLORS.muted} radius={[0, 0, 0, 0]} maxBarSize={40} />
                  <Bar dataKey="investissements" name={i18n.t("shared.investments", { ns: "savings" })} stackId="a" fill={CHART_COLORS.ink} radius={[0, 0, 0, 0]} maxBarSize={40} />
                  <Bar dataKey="interets" name={i18n.t("misc.interest", { ns: "savings" })} stackId="a" fill={CHART_COLORS.warning} radius={[4, 4, 0, 0]} maxBarSize={40} />
                </BarChart>
              </ChartContainer>
            </CardContent>
          </Card>

          <Card className="shadow-xs border-slate-100">
            <CardHeader className="pb-4">
              <CardTitle className="text-base">{t("flowsSection.evolutionDuTauxDEpargne")}</CardTitle>
              <CardDescription>{t("flowsSection.visualisezLaRegulariteDeVos")}</CardDescription>
            </CardHeader>
            <CardContent className="h-[16.25rem] px-2 md:h-[18.75rem] md:px-6">
              <ChartContainer label={t("flowsSection.evolutionDuTauxDEpargne")} width="100%" height="100%">
                <AreaChart 
                  data={history.map(h => ({ label: h.label, rate: h.taux_epargne }))}
                  margin={{ top: 10, right: 10, left: isMobile ? -8 : -20, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="colorRate" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor={CHART_COLORS.primary} stopOpacity={0.2}/>
                      <stop offset="95%" stopColor={CHART_COLORS.primary} stopOpacity={0}/>
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
                  <XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} dy={10} interval="preserveStartEnd" minTickGap={12} />
                  <YAxis domain={[-100, 100]} axisLine={false} tickLine={false} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} tickFormatter={(v) => formatRate(v, 0)} />
                  <Tooltip itemSorter={keepSeriesOrder} formatter={numberFormatter((v: number) => [formatRate(v, 1), t("flowsSection.rateLabel")])} contentStyle={TOOLTIP_STYLE} />
                  <Area type="monotone" dataKey="rate" stroke={CHART_COLORS.primary} fillOpacity={1} fill="url(#colorRate)" strokeWidth={3} dot={{ r: 4, fill: CHART_COLORS.primary, strokeWidth: 2, stroke: "#fff" }} activeDot={{ r: 6 }} />
                </AreaChart>
              </ChartContainer>
            </CardContent>
          </Card>
        </div>
      </section>
    </>
  )
}
