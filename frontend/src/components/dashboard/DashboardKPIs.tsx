import { ChartContainer } from "@/components/analytics/ChartContainer"
import { CHART_COLORS } from "@/lib/chartPalette"
import { 
  ArrowUpRight,
  ArrowDownRight,
  Wallet
} from "lucide-react"
import { 
  Card, 
  CardContent, 
  CardHeader, 
  CardTitle,
  CardDescription
} from "@/components/ui/card"
import { useTranslation } from "react-i18next"
import { formatCurrency } from "@/lib/utils"
import { AreaChart, Area } from "recharts"
import type { BudgetOverview, KpiHistoryPoint } from "./types"

const Sparkline = ({ data, dataKey, color }: { data: object[], dataKey: string, color: string }) => (
  <div className="h-8 sm:h-10 w-full mt-1.5 sm:mt-2">
    <ChartContainer decorative width="100%" height="100%">
      <AreaChart data={data} margin={{ top: 5, right: 0, left: 0, bottom: 0 }}>
        <Area 
          type="monotone" 
          dataKey={dataKey} 
          stroke={color} 
          fill={color} 
          fillOpacity={0.1} 
          strokeWidth={2}
        />
      </AreaChart>
    </ChartContainer>
  </div>
)

interface DashboardKPIsProps {
  selectedAccountId: string
  displayCurrency: string
  analytics: BudgetOverview | null
  kpiHistory: KpiHistoryPoint[]
  /** Période en cours (« J23/30 ») : le solde du mois n'est pas encore une épargne réalisée. */
  progress?: { day: number; total: number } | null
}

export function DashboardKPIs({
  selectedAccountId,
  displayCurrency,
  analytics,
  kpiHistory,
  progress = null,
}: DashboardKPIsProps) {
  const { t } = useTranslation("dashboard")
  // Vue globale : « Solde du mois » (revenus − dépenses, `solde_du_mois`), distinct du montant mis de côté (`mis_de_cote`)
  const global = selectedAccountId === "all"
  const balanceLabel = !global
    ? t("kpi.currentBalance")
    : progress ? t("kpi.monthBalanceToDate") : t("kpi.monthBalance")
  const setAside = global && analytics ? t("kpi.setAside", { amount: formatCurrency(analytics.mis_de_cote, displayCurrency) }) : null
  return (
    <div className="grid gap-3 md:gap-6 grid-cols-2 md:grid-cols-3">
      <Card className="shadow-xs border-slate-100 hover:border-emerald-200 transition-colors cursor-pointer group">
        <CardHeader className="p-3 pb-1 sm:p-6 sm:pb-2 flex flex-row items-center justify-between gap-2 space-y-0">
          <CardDescription className="text-xs sm:text-sm font-medium group-hover:text-emerald-600 transition-colors">
            {selectedAccountId === "all" ? t("kpi.monthlyIncome") : t("kpi.moneyIn")}
          </CardDescription>
          <div className="hidden sm:flex h-8 w-8 bg-emerald-50 rounded-full items-center justify-center group-hover:bg-emerald-100 transition-colors">
            <ArrowUpRight className="h-4 w-4 text-emerald-600" />
          </div>
        </CardHeader>
        <CardContent className="p-3 pt-0 sm:p-6 sm:pt-0">
          <CardTitle className="text-xl sm:text-2xl font-bold whitespace-nowrap tabular-nums">
            <span className="amount-blur">{formatCurrency(analytics?.revenus_totaux || 0, displayCurrency)}</span>
          </CardTitle>
          <Sparkline data={kpiHistory} dataKey="revenus" color={CHART_COLORS.positive} />
          <p className="hidden sm:block text-[0.6875rem] text-slate-400 mt-2 uppercase tracking-wider font-bold">{t("kpi.trend")}</p>
        </CardContent>
      </Card>

      <Card className="shadow-xs border-slate-100 hover:border-rose-200 transition-colors cursor-pointer group">
        <CardHeader className="p-3 pb-1 sm:p-6 sm:pb-2 flex flex-row items-center justify-between gap-2 space-y-0">
          <CardDescription className="text-xs sm:text-sm font-medium group-hover:text-rose-600 transition-colors">
            {selectedAccountId === "all" ? t("kpi.monthlyExpenses") : t("kpi.moneyOut")}
          </CardDescription>
          <div className="hidden sm:flex h-8 w-8 bg-rose-50 rounded-full items-center justify-center group-hover:bg-rose-100 transition-colors">
            <ArrowDownRight className="h-4 w-4 text-rose-600" />
          </div>
        </CardHeader>
        <CardContent className="p-3 pt-0 sm:p-6 sm:pt-0">
          <CardTitle className="text-xl sm:text-2xl font-bold whitespace-nowrap tabular-nums">
            <span className="amount-blur">{formatCurrency((selectedAccountId === "all" ? analytics?.depenses_reelles : analytics?.depenses_totales) || 0, displayCurrency)}</span>
          </CardTitle>
          <Sparkline data={kpiHistory} dataKey={selectedAccountId === "all" ? "depenses_reelles" : "depenses"} color={CHART_COLORS.negative} />
          <p className="hidden sm:block text-[0.6875rem] text-slate-400 mt-2 uppercase tracking-wider font-bold">{t("kpi.trend")}</p>
        </CardContent>
      </Card>

      <Card className="col-span-2 md:col-span-1 shadow-xs border-slate-100 hover:border-blue-200 transition-colors cursor-pointer group">
        <CardHeader className="p-3 pb-1 sm:p-6 sm:pb-2 flex flex-row items-center justify-between gap-2 space-y-0">
          <CardDescription className="text-xs sm:text-sm font-medium group-hover:text-blue-600 transition-colors">
            {balanceLabel}
          </CardDescription>
          <div className="hidden sm:flex h-8 w-8 bg-blue-50 rounded-full items-center justify-center group-hover:bg-blue-100 transition-colors">
            <Wallet className="h-4 w-4 text-blue-600" />
          </div>
        </CardHeader>
        <CardContent className="p-3 pt-0 sm:p-6 sm:pt-0">
          <CardTitle className="text-xl sm:text-2xl font-bold whitespace-nowrap tabular-nums">
            <span className="amount-blur">
              {formatCurrency(global ? analytics?.solde_du_mois : analytics?.solde_actuel, displayCurrency)}
            </span>
          </CardTitle>
          <Sparkline data={kpiHistory} dataKey="epargne_flow" color={CHART_COLORS.primary} />
          {global ? (
            <p className="text-[0.6875rem] text-slate-500 mt-1.5 sm:mt-2 font-medium">
              {progress && <>{t("kpi.toDate", { day: progress.day, total: progress.total })} · </>}
              {setAside && <span className="amount-blur">{setAside}</span>}
            </p>
          ) : (
            <p className="hidden sm:block text-[0.6875rem] text-slate-400 mt-2 uppercase tracking-wider font-bold">{t("kpi.trend")}</p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}

