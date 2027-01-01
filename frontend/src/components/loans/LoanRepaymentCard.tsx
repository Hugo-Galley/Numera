import { useMemo } from "react"
import { useTranslation } from "react-i18next"
import { Area, AreaChart, CartesianGrid, Tooltip, XAxis, YAxis } from "recharts"
import { ChartContainer } from "@/components/analytics/ChartContainer"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { keepSeriesOrder, numberFormatter } from "@/lib/chartTooltip"
import { formatCompactCurrency, formatCurrency, formatRate } from "@/lib/utils"
import type { ScheduleRow } from "./types"

/** Part remboursée d'un crédit et courbe du capital restant dû (un point par trimestre). */
export function LoanRepaymentCard({ schedule, repaidPct }: { schedule: ScheduleRow[]; repaidPct: number }) {
  const { t } = useTranslation("loans")
  const chartData = useMemo(
    () => schedule.filter((row, i) => i % 3 === 0 || i === schedule.length - 1).map((row) => ({ date: row.date.slice(0, 7), remaining: row.remaining })),
    [schedule],
  )
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-base">{t("loanView.repaid", { pct: formatRate(repaidPct, 1) })}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <Progress value={repaidPct} className="h-2" />
        <div className="h-56">
          <ChartContainer label={t("loanView.remainingChart")} width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
              <XAxis dataKey="date" tick={{ fontSize: "0.6875rem" }} minTickGap={40} />
              <YAxis tick={{ fontSize: "0.6875rem" }} width={70} tickFormatter={(v) => formatCompactCurrency(v)} />
              <Tooltip itemSorter={keepSeriesOrder} formatter={numberFormatter((v: number) => [formatCurrency(v), t("shared.remaining")])} labelFormatter={(l) => t("loanView.paymentLabel", { label: l })} />
              <Area type="monotone" dataKey="remaining" name={t("shared.remaining")} stroke="#e11d48" fill="#fecdd3" strokeWidth={2} />
            </AreaChart>
          </ChartContainer>
        </div>
      </CardContent>
    </Card>
  )
}
