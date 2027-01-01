import { ChartContainer } from "@/components/analytics/ChartContainer"
import { CHART_COLORS } from "@/lib/chartPalette"
import { useTranslation } from "react-i18next"
import { Area, AreaChart, CartesianGrid, Legend, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts"
import { Info, LineChart as LucideLineChart } from "lucide-react"
import { Label } from "@/components/ui/label"
import { Switch } from "@/components/ui/switch"
import type { WealthSimulatorCtx } from "./useWealthSimulator"
import { formatCompactCurrency } from "@/lib/utils"

/** Graphique de projection, filtres d'affichage et notes. */
export function SimulatorChart({ ctx }: { ctx: WealthSimulatorCtx }) {
  const { t } = useTranslation("tools")
  const { CustomTooltip, data, isVolatile, params, setShowInflationAdjusted, setShowMonteCarlo, showInflationAdjusted, showMonteCarlo } = ctx
  return (
    <>
      {/* EN-TETE ET FILTRES D'AFFICHAGE DU GRAPHIQUE */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-3">
        <h3 className="text-xs font-bold text-slate-700 flex items-center gap-1">
          <LucideLineChart className="h-3.5 w-3.5 text-slate-500" />
          {t("simulatorChart.courbeDeProjectionPatrimoniale")}
        </h3>

        <div className="flex items-center gap-4">
          {params.inflation_rate_pct !== 0 && (
            <div className="flex items-center gap-1.5">
              <Switch
                id="toggle-inflation"
                checked={showInflationAdjusted}
                onCheckedChange={setShowInflationAdjusted}
                className="scale-75"
              />
              <Label htmlFor="toggle-inflation" className="text-[0.6875rem] font-semibold cursor-pointer text-slate-600">
                {t("simulatorChart.ajusterInflation")}
              </Label>
            </div>
          )}

          {isVolatile && (
            <div className="flex items-center gap-1.5">
              <Switch
                id="toggle-montecarlo"
                checked={showMonteCarlo}
                onCheckedChange={setShowMonteCarlo}
                className="scale-75"
              />
              <Label htmlFor="toggle-montecarlo" className="text-[0.6875rem] font-semibold cursor-pointer text-slate-600">
                {t("simulatorChart.montrerScenarios")}
              </Label>
            </div>
          )}
        </div>
      </div>

      {/* GRAPHIQUE RECHARTS PRINCIPAL */}
      <div className="h-[16.25rem] md:h-[22.5rem] w-full bg-white rounded-xl border border-slate-50 p-2 shadow-inner">
        <ChartContainer label={t("simulatorChart.courbeDeProjectionPatrimoniale")} width="100%" height="100%">
          {isVolatile && showMonteCarlo ? (
            <LineChart data={data?.items || []} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.hover} />
              <XAxis 
                dataKey="year" 
                axisLine={false} 
                tickLine={false} 
                tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.muted }}
              />
              <YAxis 
                axisLine={false} 
                tickLine={false} 
                tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.muted }}
                tickFormatter={(val) => formatCompactCurrency(val)}
              />
              <Tooltip content={<CustomTooltip />} />
              <Legend itemSorter={null} verticalAlign="top" height={36} iconType="circle" wrapperStyle={{ fontSize: "0.6875rem" }} />
              <Line
                type="monotone"
                dataKey={showInflationAdjusted ? "total_value_p90_real" : "total_value_p90"}
                name={t("simulatorChart.optimisteP90")}
                stroke={CHART_COLORS.positive}
                strokeDasharray="4 4"
                strokeWidth={1.5}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey={showInflationAdjusted ? "total_value_p50_real" : "total_value_p50"}
                name={t("simulatorChart.medianP50")}
                stroke={CHART_COLORS.accent}
                strokeWidth={2.5}
                dot={false}
              />
              <Line
                type="monotone"
                dataKey={showInflationAdjusted ? "total_value_p10_real" : "total_value_p10"}
                name={t("simulatorChart.pessimisteP10")}
                stroke={CHART_COLORS.negative}
                strokeDasharray="4 4"
                strokeWidth={1.5}
                dot={false}
              />
            </LineChart>
          ) : (
            <AreaChart data={data?.items || []} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <defs>
                <linearGradient id="colorInterest" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={CHART_COLORS.positive} stopOpacity={0.15}/>
                  <stop offset="95%" stopColor={CHART_COLORS.positive} stopOpacity={0}/>
                </linearGradient>
                <linearGradient id="colorContributions" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={CHART_COLORS.primary} stopOpacity={0.15}/>
                  <stop offset="95%" stopColor={CHART_COLORS.primary} stopOpacity={0}/>
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.hover} />
              <XAxis 
                dataKey="year" 
                axisLine={false} 
                tickLine={false} 
                tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.muted }}
              />
              <YAxis 
                axisLine={false} 
                tickLine={false} 
                tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.muted }}
                tickFormatter={(val) => formatCompactCurrency(val)}
              />
              <Tooltip content={<CustomTooltip />} />
              <Legend itemSorter={null} verticalAlign="top" height={36} iconType="circle" wrapperStyle={{ fontSize: "0.6875rem" }} />
              <Area
                type="monotone"
                dataKey="initial_capital"
                name={t("shared.capitalInitial")}
                stackId="1"
                stroke={CHART_COLORS.muted}
                fill={CHART_COLORS.grid}
                fillOpacity={0.8}
              />
              <Area
                type="monotone"
                dataKey="total_contributions"
                name={t("shared.versements")}
                stackId="1"
                stroke={CHART_COLORS.primary}
                fill="url(#colorContributions)"
              />
              <Area
                type="monotone"
                dataKey="total_interest"
                name={t("shared.interets")}
                stackId="1"
                stroke={CHART_COLORS.positive}
                fill="url(#colorInterest)"
              />
              {showInflationAdjusted && (
                <Line
                  type="monotone"
                  dataKey="total_value_real"
                  name={t("simulatorChart.totalReelInflation")}
                  stroke="#ef4444"
                  strokeWidth={2}
                  strokeDasharray="5 5"
                  dot={false}
                />
              )}
            </AreaChart>
          )}
        </ChartContainer>
      </div>

      {/* PETIT DECHARGE LEGAL / NOTES TECHNIQUE */}
      <div className="flex items-start gap-2 text-[0.6875rem] text-slate-400 bg-slate-50/50 p-2.5 rounded-lg border border-slate-100 border-dashed">
        <Info className="h-3.5 w-3.5 text-slate-400 mt-0.5 shrink-0" />
        <p className="leading-relaxed">
          {t("simulatorChart.calculsFinanciersSousJacentsBases")}
        </p>
      </div>
    </>
  )
}
