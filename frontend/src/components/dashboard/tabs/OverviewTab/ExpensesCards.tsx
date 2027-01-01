import { ChartContainer } from "@/components/analytics/ChartContainer"
import { useRemScale } from "@/hooks/useRemScale"
import { CHART_COLORS } from "@/lib/chartPalette"
import { useTranslation } from "react-i18next"
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, Tooltip, XAxis, YAxis } from "recharts"
import { keepSeriesOrder, numberFormatter, TOOLTIP_STYLE } from "@/lib/chartTooltip"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { IconComponent } from "../../IconComponent"
import { formatAmountWithShare, formatRate } from "@/lib/utils"
import { COLORS } from "./types"
import type { OverviewTabCtx } from "./useOverviewTab"

/** Dépenses par catégorie (graphique et liste). */
export function ExpensesCards({ ctx }: { ctx: OverviewTabCtx }) {
  const { t } = useTranslation("dashboard")
  const remScale = useRemScale()
  const { displayCurrency, expensesByCategory, isMobile, openCategory } = ctx
  return (
    <>
      <div className="grid grid-cols-1 gap-5 md:gap-8 lg:grid-cols-12">
        <Card className="lg:col-span-8 shadow-xs border-slate-100 overflow-hidden">
          <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
            <CardTitle className="text-lg">{t("overview.expensesTitle")}</CardTitle>
            <CardDescription>{t("overview.expensesSubtitle")}</CardDescription>
          </CardHeader>
          <CardContent className="p-2 sm:p-6" style={{ height: isMobile ? Math.max(220, expensesByCategory.length * 34 + 30) : 400 }}>
            <ChartContainer label={t("overview.expensesTitle")} width="100%" height="100%">
              <BarChart data={expensesByCategory} layout="vertical" margin={isMobile ? { top: 8, right: 16, left: 0, bottom: 8 } : { top: 40, right: 40, left: 40, bottom: 20 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={CHART_COLORS.grid} />
                <XAxis type="number" hide />
                <YAxis dataKey="category.name" type="category" width={isMobile ? 92 : 100} axisLine={false} tickLine={false} tick={{ fontSize: isMobile ? "0.6875rem" : "0.75rem", fill: CHART_COLORS.axis }} />
                <Tooltip itemSorter={keepSeriesOrder} cursor={{ fill: CHART_COLORS.hover }} contentStyle={TOOLTIP_STYLE} formatter={numberFormatter((v: number) => formatAmountWithShare(v, expensesByCategory.reduce((s, i) => s + (i.total || 0), 0), displayCurrency))} />
                <Bar dataKey="total" radius={[0, 4, 4, 0]} barSize={isMobile ? 16 : 20} className="cursor-pointer" onClick={(data) => openCategory(data?.payload ?? data)}>
                  {expensesByCategory.map((item, i) => (
                    <Cell key={i} fill={item.category.color || COLORS[i % COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ChartContainer>
          </CardContent>
        </Card>

        <Card className="lg:col-span-4 shadow-xs border-slate-100 overflow-hidden">
          <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
            <CardTitle className="text-lg">{t("overview.splitTitle")}</CardTitle>
            <CardDescription>{t("overview.splitSubtitle")}</CardDescription>
          </CardHeader>
          <CardContent className="p-4 md:p-6 flex flex-col items-center">
            <div className="h-[13.75rem] md:h-[15.625rem] w-full">
              <ChartContainer label={t("overview.splitTitle")} width="100%" height="100%">
                <PieChart margin={{ top: 20, right: 20, left: 20, bottom: 20 }}>
                  <Pie data={expensesByCategory} cx="50%" cy="50%" innerRadius={60 * remScale} outerRadius={80 * remScale} paddingAngle={4} dataKey="total" nameKey="category.name">
                    {expensesByCategory.map((item, i) => <Cell key={i} fill={item.category.color || COLORS[i % COLORS.length]} />)}
                  </Pie>
                  <Tooltip itemSorter={keepSeriesOrder} contentStyle={TOOLTIP_STYLE} formatter={numberFormatter((v: number) => formatAmountWithShare(v, expensesByCategory.reduce((s, i) => s + (i.total || 0), 0), displayCurrency))} />
                </PieChart>
              </ChartContainer>
            </div>
            {/* Toutes les catégories (la liste s'arrêtait à 4 sur 9) */}
            <ul className="w-full space-y-3 mt-2 md:mt-4" aria-label={t("overview.splitTitle")}>
               {expensesByCategory.map((item, i) => (
                 <li key={i} className="flex justify-between gap-2 text-sm">
                   <span className="min-w-0 truncate text-slate-500 flex items-center gap-2">
                     <div className="h-4 w-4 shrink-0 rounded-lg flex items-center justify-center" style={{ backgroundColor: item.category.color || COLORS[i % COLORS.length] }}>
                       <IconComponent name={item.category.icon} className="h-2 w-2 text-white" />
                     </div>
                     {item.category.name}
                   </span>
                   <span className="font-bold">
                     <span className="amount-blur">{formatRate(item.percentage, 1)}</span>
                   </span>
                 </li>
               ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </>
  )
}
