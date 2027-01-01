import { ChartContainer } from "@/components/analytics/ChartContainer"
import { CHART_COLORS } from "@/lib/chartPalette"
import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { monthShort } from "@/i18n/locale"
import { History as HistoryIcon, Activity, Layers, Flag } from "lucide-react"
import type { FinancialEvent, Milestone } from "@/components/dashboard/useDashboardData"
import { DecisionJournal } from "@/components/dashboard/DecisionJournal"
import { 
  Card, 
  CardContent, 
  CardHeader, 
  CardTitle,
  CardDescription
} from "@/components/ui/card"
import { formatCompactCurrency, formatCurrency } from "@/lib/utils"
import { useIsMobile } from "@/hooks/useIsMobile"
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  LineChart,
  Line,
  ReferenceLine
} from "recharts"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import type { KpiHistoryPoint, Timeseries } from "../types"

interface HistoryTabProps {
  kpiHistory: KpiHistoryPoint[]
  burnRateSeries: NonNullable<Timeseries["monthly_flows"]>
  salarySeries: NonNullable<Timeseries["salary_series"]>
  displayCurrency: string
  milestones: Milestone[]
  events: FinancialEvent[]
  onEventsChanged: () => void
  accounts: { id: number; name: string; active?: boolean }[]
}

interface Marker {
  key: string
  label: string  // « m/aaaa », comme les points de kpi-history
  sortKey: string
  period: string
  text: string
}

// Largeur d'axe Y toujours explicite : `width={undefined}` fait calculer des <rect>/<line> en NaN à Recharts (erreurs console).
const Y_AXIS_WIDTH = 60

export function HistoryTab({
  kpiHistory,
  burnRateSeries,
  salarySeries,
  displayCurrency,
  milestones,
  events,
  onEventsChanged,
  accounts
}: HistoryTabProps) {
  const { t } = useTranslation("dashboard")
  // Jalons visibles : faits marquants des mois clôturés + journal des décisions, sur les mois présents
  // sur la courbe (libellé « m/aaaa » de kpi-history ; une décision est rangée dans son mois civil)
  const shownLabels = new Set(kpiHistory.map((p) => p.label))
  const markers: Marker[] = [
    ...milestones.map((m) => ({
      key: `closure-${m.year}-${m.month}`,
      label: `${m.month}/${m.year}`,
      sortKey: `${m.year}-${String(m.month).padStart(2, "0")}-00`,
      period: `${monthShort(m.month)} ${m.year}`,
      text: m.highlight ?? "",
    })),
    ...events.map((e) => {
      const [y, mo, d] = e.date.split("-").map(Number)
      return {
        key: `event-${e.id}`,
        label: `${mo}/${y}`,
        sortKey: e.date,
        period: `${d} ${monthShort(mo)} ${y}`,
        text: e.title,
      }
    }),
  ]
  const visibleMilestones = markers
    .filter((m) => shownLabels.has(m.label))
    .sort((a, b) => a.sortKey.localeCompare(b.sortKey))
  const markerLabels = Array.from(new Set(visibleMilestones.map((m) => m.label)))
  const isMobile = useIsMobile()
  const margin = isMobile ? { top: 8, right: 12, left: 0, bottom: 4 } : { top: 40, right: 30, left: 20, bottom: 20 }
  const yWidth = isMobile ? 48 : Y_AXIS_WIDTH
  const axisFont = isMobile ? "0.6875rem" : "0.75rem"
  return (
    <div className="grid grid-cols-1 gap-5 md:gap-8 lg:grid-cols-2">
      <Card className="shadow-xs border-slate-100 overflow-hidden">
        <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
          <div className="flex items-center gap-2">
            <HistoryIcon className="h-5 w-5 text-slate-400" />
            <CardTitle className="text-lg">{t("history.cashFlowTitle")}</CardTitle>
          </div>
          <CardDescription>{t("history.cashFlowSubtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="p-2 pt-4 sm:p-6 h-[17.5rem] md:h-[25rem]">
          <ChartContainer label={t("history.cashFlowTitle")} width="100%" height="100%">
            <AreaChart data={kpiHistory} margin={margin}>
              <defs>
                <linearGradient id="colorRev" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor={CHART_COLORS.positive} stopOpacity={0.1}/><stop offset="95%" stopColor={CHART_COLORS.positive} stopOpacity={0}/></linearGradient>
                <linearGradient id="colorDep" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor={CHART_COLORS.negative} stopOpacity={0.1}/><stop offset="95%" stopColor={CHART_COLORS.negative} stopOpacity={0}/></linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
              <XAxis dataKey="label" interval="preserveStartEnd" axisLine={false} tickLine={false} tick={{ fontSize: axisFont, fill: CHART_COLORS.axis }} dy={10} />
              <YAxis width={yWidth} axisLine={false} tickLine={false} tick={{ fontSize: axisFont, fill: CHART_COLORS.axis }} tickFormatter={(v) => formatCompactCurrency(v, displayCurrency)} />
              <Tooltip itemSorter={keepSeriesOrder} contentStyle={TOOLTIP_STYLE} />
              <Legend itemSorter={null} verticalAlign={isMobile ? "bottom" : "top"} height={36} wrapperStyle={isMobile ? { fontSize: "0.75rem" } : undefined}/>
              <Area type="monotone" dataKey="revenus" name={t("history.revenues")} stroke={CHART_COLORS.positive} fill="url(#colorRev)" strokeWidth={3} />
              <Area type="monotone" dataKey="depenses_reelles" name={t("history.realExpenses")} stroke={CHART_COLORS.negative} fill="url(#colorDep)" strokeWidth={3} />
              {markerLabels.map((label) => (
                <ReferenceLine
                  key={label}
                  x={label}
                  stroke={CHART_COLORS.warning}
                  strokeDasharray="4 3"
                  label={{ value: "⚑", position: "top", fill: "#d97706", fontSize: "0.875rem" }}
                />
              ))}
            </AreaChart>
          </ChartContainer>
        </CardContent>
        {visibleMilestones.length > 0 && (
          <ul className="space-y-1.5 border-t px-4 py-3 md:px-6">
            {visibleMilestones.map((m) => (
              <li key={m.key} className="flex gap-2 text-sm">
                <Flag className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
                <span className="shrink-0 font-semibold tabular-nums text-slate-700">{m.period}</span>
                <span className="text-slate-500">{m.text}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card className="shadow-xs border-slate-100 overflow-hidden">
        <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
          <div className="flex items-center gap-2">
            <Activity className="h-5 w-5 text-slate-400" />
            <CardTitle className="text-lg">{t("history.burnTitle")}</CardTitle>
          </div>
          <CardDescription>{t("history.burnSubtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="p-2 pt-4 sm:p-6 h-[17.5rem] md:h-[25rem]">
          <ChartContainer label={t("history.burnTitle")} width="100%" height="100%">
            <LineChart data={burnRateSeries} margin={margin}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
              <XAxis 
                dataKey="month" 
                axisLine={false} 
                tickLine={false} 
                tickFormatter={(v) => monthShort(v) || v} 
                tick={{ fontSize: axisFont, fill: CHART_COLORS.axis }} 
              />
              <YAxis width={yWidth} axisLine={false} tickLine={false} tick={{ fontSize: axisFont, fill: CHART_COLORS.axis }} tickFormatter={(v) => formatCompactCurrency(v, displayCurrency)} />
              <Tooltip itemSorter={keepSeriesOrder} contentStyle={TOOLTIP_STYLE} formatter={numberFormatter((v: number) => i18n.t("misc.perDay", { ns: "dashboard", amount: formatCurrency(v, displayCurrency) }))} />
              <Line type="monotone" dataKey="burn_rate" name={t("history.burnName")} stroke={CHART_COLORS.ink} strokeWidth={isMobile ? 3 : 4} dot={{ r: isMobile ? 3 : 4, fill: CHART_COLORS.ink }} />
            </LineChart>
          </ChartContainer>
        </CardContent>
      </Card>

      <Card className="shadow-xs border-slate-100 overflow-hidden">
        <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
          <div className="flex items-center gap-2">
            <Layers className="h-5 w-5 text-slate-400" />
            <CardTitle className="text-lg">{t("history.salaryTitle")}</CardTitle>
          </div>
          <CardDescription>{t("history.salarySubtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="p-2 pt-4 sm:p-6 h-[17.5rem] md:h-[25rem]">
          <ChartContainer label={t("history.salaryTitle")} width="100%" height="100%">
            <LineChart data={salarySeries} margin={margin}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
              <XAxis 
                dataKey="month" 
                axisLine={false} 
                tickLine={false} 
                tickFormatter={(v) => monthShort(v) || v} 
                tick={{ fontSize: axisFont, fill: CHART_COLORS.axis }} 
              />
              <YAxis width={yWidth} axisLine={false} tickLine={false} tick={{ fontSize: axisFont, fill: CHART_COLORS.axis }} tickFormatter={(v) => formatCompactCurrency(v, displayCurrency)} />
              <Tooltip itemSorter={keepSeriesOrder} contentStyle={TOOLTIP_STYLE} formatter={numberFormatter((v: number) => formatCurrency(v, displayCurrency))} />
              <Line type="stepAfter" dataKey="salary" name={t("history.salaryName")} stroke={CHART_COLORS.ink} strokeWidth={isMobile ? 3 : 4} dot={{ r: isMobile ? 3 : 4, fill: CHART_COLORS.ink }} />
            </LineChart>
          </ChartContainer>
        </CardContent>
      </Card>
      <DecisionJournal events={events} accounts={accounts} onChanged={onEventsChanged} />
    </div>
  )
}
