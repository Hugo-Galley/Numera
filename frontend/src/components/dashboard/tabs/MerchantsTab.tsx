import { ChartContainer } from "@/components/analytics/ChartContainer"
import { CHART_COLORS } from "@/lib/chartPalette"
import { Users } from "lucide-react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router-dom"
import { 
  Card, 
  CardContent, 
  CardHeader, 
  CardTitle,
  CardDescription
} from "@/components/ui/card"
import { formatAmountWithShare } from "@/lib/utils"
import { formatWorkDuration } from "@/components/ui/work-hours"
import { useIsMobile } from "@/hooks/useIsMobile"
import { useWorkTime } from "@/providers/WorkTimeProvider"
import { useDrilldown, type DrilldownScope } from "@/hooks/useDrilldown"
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip
} from "recharts"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import type { TopMerchants } from "../types"

interface MerchantsTabProps {
  topMerchants: TopMerchants["items"]
  displayCurrency: string
  drilldownScope: DrilldownScope
}

export function MerchantsTab({ topMerchants, displayCurrency, drilldownScope }: MerchantsTabProps) {
  const { t } = useTranslation("dashboard")
  const isMobile = useIsMobile()
  const { openDrilldown } = useDrilldown()
  const { workTime } = useWorkTime()
  const rate = displayCurrency === "EUR" ? workTime?.hourly_rate : null
  const formatTooltip = (v: number) => {
    const amount = formatAmountWithShare(v, topMerchants.reduce((s, m) => s + (m.total || 0), 0), displayCurrency)
    return rate ? `${amount} (${t("workHours.approx", { ns: "common", duration: formatWorkDuration(v / rate, workTime!.work_hours_per_day) })})` : amount
  }

  return (
    <Card className="shadow-xs border-slate-100 overflow-hidden">
      <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
        <div className="flex items-center gap-2">
          <Users className="h-5 w-5 text-slate-400" />
          <CardTitle className="text-lg">{t("merchants.title")}</CardTitle>
          <Link to="/bilan/marchands" className="ml-auto inline-flex min-h-8 items-center text-xs font-medium text-slate-500 hover:text-slate-900 hover:underline">
            {t("merchants.all")}
          </Link>
        </div>
        <CardDescription>{t("merchants.subtitle")}</CardDescription>
      </CardHeader>
      <CardContent className="p-2 pt-4 sm:p-6" style={{ height: isMobile ? Math.max(240, topMerchants.length * 36 + 24) : 500 }}>
        <ChartContainer label={t("merchants.title")} width="100%" height="100%">
          <BarChart data={topMerchants} layout="vertical" margin={isMobile ? { top: 4, right: 12, left: 0, bottom: 4 } : { top: 40, right: 50, left: 50, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
            <XAxis type="number" hide />
            <YAxis dataKey="merchant" type="category" width={isMobile ? 104 : 150} axisLine={false} tickLine={false} tick={{ fontSize: isMobile ? "0.6875rem" : "0.75rem", fontWeight: 500, fill: CHART_COLORS.axis }} tickFormatter={(v: string) => (isMobile && v.length > 16 ? `${v.slice(0, 15)}…` : v)} />
            <Tooltip itemSorter={keepSeriesOrder} cursor={{ fill: CHART_COLORS.hover }} formatter={numberFormatter(formatTooltip)} contentStyle={TOOLTIP_STYLE} />
            <Bar
              dataKey="total"
              fill={CHART_COLORS.ink}
              radius={[0, 4, 4, 0]}
              barSize={isMobile ? 18 : 30}
              className="cursor-pointer"
              onClick={(data) => {
                const merchant = (data?.payload ?? data)?.merchant
                if (merchant) openDrilldown({ ...drilldownScope, label: merchant, merchantName: merchant })
              }}
            />
          </BarChart>
        </ChartContainer>
      </CardContent>
    </Card>
  )
}
