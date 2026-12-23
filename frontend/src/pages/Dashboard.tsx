import { safeStorage } from "@/lib/storage"
import { useState, useCallback, useEffect } from "react"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { toast } from "sonner"
import { useTranslation } from "react-i18next"
import type { DashboardAccount } from "@/components/dashboard/types"
import { useDashboardData } from "@/components/dashboard/useDashboardData"
import { DashboardHeader } from "@/components/dashboard/DashboardHeader"
import { DashboardKPIs } from "@/components/dashboard/DashboardKPIs"
import { OverviewTab } from "@/components/dashboard/tabs/OverviewTab"
import { InsightsTab } from "@/components/dashboard/tabs/InsightsTab"
import { ProjectionsTab } from "@/components/dashboard/tabs/ProjectionsTab"
import { BudgetsTab } from "@/components/dashboard/tabs/BudgetsTab"
import { MerchantsTab } from "@/components/dashboard/tabs/MerchantsTab"
import { SubscriptionsTab } from "@/components/dashboard/tabs/SubscriptionsTab"
import { HistoryTab } from "@/components/dashboard/tabs/HistoryTab"
import { ErrorState } from "@/components/layout/ErrorState"
import { AccountVerificationBanner } from "@/components/dashboard/AccountVerificationBanner"
import { MonthReviewReminder } from "@/components/month-review/MonthReviewReminder"
import type { DrilldownScope } from "@/hooks/useDrilldown"
import { fetchCurrentBudgetMonth, formatPeriodRange, periodProgress, useBudgetPeriod } from "@/lib/budgetPeriod"
import { getAccounts } from "@/lib/api/accounts"
import { logger } from "@/lib/logger"

export default function Dashboard() {
  const { t } = useTranslation("dashboard")
  const [month, setMonth] = useState(new Date().getMonth() + 1)
  const [year, setYear] = useState(new Date().getFullYear())
  const [accounts, setAccounts] = useState<DashboardAccount[]>([])
  const period = useBudgetPeriod(year, month)
  const progress = periodProgress(period)
  // Le premier chargement attend le mois budgétaire (sinon deux lots de requêtes : mois civil, puis mois de paie)
  const [monthResolved, setMonthResolved] = useState(false)

  // Mois de paie : le mois affiché au départ est celui du dernier salaire reçu, pas le mois civil.
  useEffect(() => {
    fetchCurrentBudgetMonth()
      .then(current => {
        if (current) {
          setMonth(current.month)
          setYear(current.year)
        }
      })
      .finally(() => setMonthResolved(true))
  }, [])
  // Vue globale par défaut, puis le dernier choix de l'utilisateur. (Basculer d'office sur le compte
  // principal rechargeait tout le tableau de bord et empêchait de rester sur « Tous les comptes ».)
  const [selectedAccountId, setSelectedAccountIdState] = useState<string>(() => {
    try {
      return safeStorage.getItem("dashboard-account") || "all"
    } catch {
      return "all"
    }
  })
  const setSelectedAccountId = useCallback((id: string) => {
    setSelectedAccountIdState(id)
    try {
      safeStorage.setItem("dashboard-account", id)
    } catch {
      // stockage indisponible (navigation privée) : le choix vaut pour la session
    }
  }, [])

  const fetchAccounts = useCallback(async () => {
    try {
      const accs = await getAccounts()
      const list = Array.isArray(accs) ? accs : []
      setAccounts(list)
      // Compte mémorisé supprimé ou désactivé depuis : retour à la vue globale
      setSelectedAccountIdState(current =>
        current === "all" || list.some(a => String(a.id) === current && a.active) ? current : "all"
      )
    } catch (error) {
      logger.error("Failed to load accounts", error)
      toast.error(t("accountsLoadError"))
    }
  }, [t])

  useEffect(() => {
    fetchAccounts()
  }, [fetchAccounts])

  const {
    analytics,
    expensesByCategory,
    kpiHistory,
    milestones,
    events,
    reloadEvents,
    topMerchants,
    subscriptions,
    salarySeries,
    patrimoineAllocation,
    burnRateSeries,
    budgetAlerts,
    insights,
    sankeyData,
    projection,
    tagTotals,
    failedCount,
    reload,
  } = useDashboardData(selectedAccountId, month, year, monthResolved)

  const selectedAccount = accounts.find(a => String(a.id) === selectedAccountId)
  const drilldownScope: DrilldownScope = { month, year, accountId: selectedAccountId === "all" ? null : Number(selectedAccountId) }
  // Devise annoncée par le backend : euros en vue globale, devise du compte sinon. Avant la réponse, celle du compte choisi.
  const displayCurrency = analytics?.base_currency ?? selectedAccount?.currency ?? "EUR"

  return (
    <div className="space-y-5 md:space-y-10 pb-6 md:pb-10">
      <DashboardHeader 
        accounts={accounts}
        selectedAccountId={selectedAccountId}
        setSelectedAccountId={setSelectedAccountId}
        month={month}
        setMonth={setMonth}
        year={year}
        setYear={setYear}
        periodRange={formatPeriodRange(period)}
        progress={progress}
      />

      <MonthReviewReminder />

      <AccountVerificationBanner 
        accounts={accounts} 
        onAccountVerified={fetchAccounts} 
      />

      {failedCount > 0 && (
        <ErrorState
          message={t("failedBlocks", { count: failedCount })}
          onRetry={reload}
        />
      )}

      <DashboardKPIs 
        selectedAccountId={selectedAccountId}
        displayCurrency={displayCurrency}
        analytics={analytics}
        kpiHistory={kpiHistory}
        progress={progress}
      />

      {/* 5 onglets (au lieu de 8) : l'onglet Investissements doublonnait la page du même nom */}
      <Tabs
        defaultValue="overview"
        className="space-y-5 md:space-y-8"
        onValueChange={() =>
          // Liste d'onglets scrollable sur mobile : centrer l'onglet actif sans bouger la page
          requestAnimationFrame(() => {
            const tab = document.querySelector<HTMLElement>("[role=tab][data-state=active]")
            const box = tab?.closest<HTMLElement>(".overflow-x-auto")
            if (!tab || !box) return
            const t = tab.getBoundingClientRect()
            const c = box.getBoundingClientRect()
            box.scrollTo({ left: box.scrollLeft + (t.left - c.left) - (c.width - t.width) / 2, behavior: "smooth" })
          })
        }
      >
        <div className="scroll-fade-x -mx-4 px-4 md:mx-0 md:px-0 overflow-x-auto pb-2 [ms-overflow-style:none] scrollbar-none [&::-webkit-scrollbar]:hidden">
          <TabsList className="bg-slate-50/50 border border-slate-100 p-1 rounded-xl inline-flex w-max">
            <TabsTrigger value="overview" className="rounded-lg whitespace-nowrap h-9 px-4 md:h-auto md:px-3">{t("tabs.overview")}</TabsTrigger>
            <TabsTrigger value="budgets" className="rounded-lg whitespace-nowrap h-9 px-4 md:h-auto md:px-3">{t("tabs.budgets")}</TabsTrigger>
            <TabsTrigger value="spending" className="rounded-lg whitespace-nowrap h-9 px-4 md:h-auto md:px-3">{t("tabs.spending")}</TabsTrigger>
            <TabsTrigger value="analysis" className="rounded-lg whitespace-nowrap h-9 px-4 md:h-auto md:px-3">{t("tabs.analysis")}</TabsTrigger>
            <TabsTrigger value="projections" className="rounded-lg whitespace-nowrap h-9 px-4 md:h-auto md:px-3">{t("tabs.projections")}</TabsTrigger>
          </TabsList>
        </div>

        <TabsContent value="overview">
          <OverviewTab 
            sankeyData={sankeyData}
            expensesByCategory={expensesByCategory}
            displayCurrency={displayCurrency}
            tagTotals={tagTotals}
            patrimoineAllocation={patrimoineAllocation}
            drilldownScope={drilldownScope}
            incomePending={!!progress && !!analytics && analytics.revenus_totaux === 0}
          />
        </TabsContent>

        <TabsContent value="budgets">
          <BudgetsTab budgetAlerts={budgetAlerts} drilldownScope={drilldownScope} />
        </TabsContent>

        <TabsContent value="spending" className="space-y-5 md:space-y-8">
          <MerchantsTab topMerchants={topMerchants} displayCurrency={displayCurrency} drilldownScope={drilldownScope} />
          <SubscriptionsTab subscriptions={subscriptions} />
        </TabsContent>

        <TabsContent value="analysis" className="space-y-5 md:space-y-8">
          <InsightsTab insights={insights} displayCurrency={displayCurrency} />
          <HistoryTab 
            kpiHistory={kpiHistory}
            milestones={milestones}
            events={events}
            onEventsChanged={reloadEvents}
            accounts={accounts}
            burnRateSeries={burnRateSeries}
            salarySeries={salarySeries}
            displayCurrency={displayCurrency}
          />
        </TabsContent>

        <TabsContent value="projections">
          <ProjectionsTab projection={projection} displayCurrency={displayCurrency} allAccounts={selectedAccountId === "all"} />
        </TabsContent>
      </Tabs>
    </div>
  )
}
