import { ChartContainer } from "@/components/analytics/ChartContainer"
import { CHART_COLORS } from "@/lib/chartPalette"
import { useTranslation } from "react-i18next"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { CartesianGrid, Legend, Line, LineChart, Tooltip, XAxis, YAxis } from "recharts"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import { TrendingUp } from "lucide-react"
import { formatCompactCurrency, formatCurrency } from "@/lib/utils"
import type { WealthForecastView } from "./useWealthForecast"

/** Graphique de la projection. */
export function ForecastChartCard({ ctx }: { ctx: WealthForecastView }) {
  const { t } = useTranslation("tools")
  const { boostedShown, data } = ctx
  return (
    <>
      <Card className="shadow-xs border-slate-100">
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-blue-500" /> {t("forecastChartCard.evolutionPrevue")}
          </CardTitle>
        </CardHeader>
        <CardContent className="h-[16.25rem] px-2 md:h-[22.5rem] md:px-6">
          <ChartContainer label={t("forecastChartCard.evolutionPrevue")} width="100%" height="100%">
            <LineChart data={data.points} margin={{ top: 10, right: 12, left: 0, bottom: 10 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
              <XAxis dataKey="year" tickFormatter={(v) => t("misc.xYears", { count: Number(v) })} tick={{ fontSize: "0.6875rem", fill: CHART_COLORS.axis }} interval="preserveStartEnd" minTickGap={16} />
              <YAxis
                tick={{ fontSize: "0.75rem", fill: CHART_COLORS.axis }}
                tickFormatter={(v) => formatCompactCurrency(v)}
                width={52}
              />
              <Tooltip itemSorter={keepSeriesOrder}
                contentStyle={TOOLTIP_STYLE}
                labelFormatter={(v) => t("misc.inXYears", { count: Number(v) })}
                formatter={numberFormatter((v: number) => formatCurrency(v, "EUR"))}
              />
              <Legend itemSorter={null} />
              <Line type="monotone" dataKey="base" name={t("forecastChartCard.auRythmeActuel")} stroke={CHART_COLORS.primary} strokeWidth={3} dot={false} />
              {boostedShown && (
                <Line type="monotone" dataKey="boosted" name={t("misc.withExtra", { sign: data.extra_monthly > 0 ? "+" : "", amount: formatCurrency(data.extra_monthly) })} stroke={CHART_COLORS.positive} strokeWidth={3} dot={false} />
              )}
            </LineChart>
          </ChartContainer>
        </CardContent>
      </Card>
    </>
  )
}
