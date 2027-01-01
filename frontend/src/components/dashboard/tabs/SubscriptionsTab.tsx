import { ChartContainer } from "@/components/analytics/ChartContainer"
import { useRemScale } from "@/hooks/useRemScale"
import { categoryColor } from "@/lib/chartPalette"
import { Briefcase } from "lucide-react"
import { useTranslation } from "react-i18next"
import { PriceChangesNotice } from "@/components/recurring/PriceChangesNotice"
import { 
  Card, 
  CardContent, 
  CardHeader, 
  CardTitle,
  CardDescription
} from "@/components/ui/card"
import { formatCurrency, formatAmountWithShare } from "@/lib/utils"
import { useIsMobile } from "@/hooks/useIsMobile"
import { CompanyLogo } from "@/components/ui/CompanyLogo"
import { WorkHours } from "@/components/ui/work-hours"
import {
  PieChart,
  Pie,
  Cell,
  Tooltip
} from "recharts"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import type { SubscriptionsData } from "../types"


interface SubscriptionsTabProps {
  subscriptions: SubscriptionsData | null
}

/** Coûts toujours en euros (`/analytics/subscriptions` convertit), quel que soit le compte choisi. */
export function SubscriptionsTab({ subscriptions }: SubscriptionsTabProps) {
  const { t } = useTranslation("dashboard")
  const remScale = useRemScale()
  const isMobile = useIsMobile()
  // Filter out investments & savings, and only show active or potential subscriptions
  const items = (subscriptions?.subscriptions || []).filter((sub) => {
    const isInv = sub.category_role === "investissement" || sub.category_role === "epargne"
    return !isInv && sub.status !== "paused"
  })

  // Total du backend (récurrences encore prélevées, hors pause, épargne et virements)
  const total: number = subscriptions?.total_monthly ?? 0
  const annualTotal: number = subscriptions?.total_annual ?? 0

  return (
    <div className="grid grid-cols-1 gap-5 md:gap-8 lg:grid-cols-2">
      <Card className="shadow-xs border-slate-100 overflow-hidden">
        <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
          <div className="flex items-center gap-2">
            <Briefcase className="h-5 w-5 text-slate-400" />
            <CardTitle className="text-lg">{t("subscriptions.monthlyTitle")}</CardTitle>
          </div>
          <CardDescription>{t("subscriptions.averageCost")} <span className="text-slate-900 font-bold amount-blur">{formatCurrency(total)}</span></CardDescription>
          <div className="flex flex-wrap gap-x-3 text-xs text-slate-500">
            <WorkHours amount={total} className="text-xs" />
            <span className="inline-flex items-center gap-1">{t("subscriptions.perYear")} <WorkHours amount={annualTotal} className="text-xs" showIcon={false} /></span>
          </div>
        </CardHeader>
        <CardContent className="p-3 md:p-6">
          <PriceChangesNotice changes={subscriptions?.price_changes} className="mb-4" />
          <div className="space-y-2 md:space-y-4">
            {items.map((sub, i: number) => (
              <div key={i} className="flex min-h-14 items-center justify-between gap-3 p-3 md:p-4 border rounded-xl hover:bg-slate-50 transition-colors">
                <div className="flex min-w-0 items-center gap-3">
                  <CompanyLogo name={sub.name} logo={sub.logo} className="h-10 w-10 rounded-lg" />
                  <div className="min-w-0">
                    <span className="block truncate font-medium text-slate-900">{sub.name}</span>
                    {sub.status === "potential" && (
                      <span className="text-[0.6875rem] bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded-full font-bold uppercase tracking-wider">
                        {t("subscriptions.detected")}
                      </span>
                    )}
                    {sub.status === "lapsed" && (
                      <span className="text-[0.6875rem] bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded-full font-bold uppercase tracking-wider">
                        {t("subscriptions.lapsed")}
                      </span>
                    )}
                  </div>
                </div>
                <span className="shrink-0 whitespace-nowrap tabular-nums font-bold text-slate-900 amount-blur">{formatCurrency(sub.monthly_cost)}</span>
              </div>
            ))}
            {items.length === 0 && <p className="text-center text-slate-400 py-10">{t("subscriptions.empty")}</p>}
          </div>
        </CardContent>
      </Card>

      <Card className="shadow-xs border-slate-100 overflow-hidden">
        <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
          <CardTitle className="text-lg">{t("subscriptions.splitTitle")}</CardTitle>
          <CardDescription>{t("subscriptions.splitSubtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="p-3 md:p-6 md:h-[25rem]">
          <div className="h-[13.75rem] md:h-full">
          <ChartContainer label={t("subscriptions.splitTitle")} width="100%" height="100%">
            <PieChart margin={{ top: 20, right: 20, left: 20, bottom: 20 }}>
              <Pie data={items} cx="50%" cy="50%" innerRadius={(isMobile ? 60 : 80) * remScale} outerRadius={(isMobile ? 85 : 110) * remScale} paddingAngle={4} dataKey="monthly_cost" nameKey="name">
                {items.map((item, i: number) => <Cell key={i} fill={categoryColor(i, item.name)} />)}
              </Pie>
              <Tooltip itemSorter={keepSeriesOrder} contentStyle={TOOLTIP_STYLE} formatter={numberFormatter((v: number) => formatAmountWithShare(v, items.reduce((s, i) => s + (i.monthly_cost || 0), 0)))} />
            </PieChart>
          </ChartContainer>
          </div>
          <ul className="mt-3 space-y-1.5 md:hidden">
            {items.map((sub, i: number) => (
              <li key={i} className="flex items-center gap-2 text-sm">
                <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: categoryColor(i) }} />
                <span className="min-w-0 flex-1 truncate text-slate-600">{sub.name}</span>
                <span className="shrink-0 whitespace-nowrap tabular-nums font-medium text-slate-900 amount-blur">{formatCurrency(sub.monthly_cost)}</span>
              </li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  )
}
