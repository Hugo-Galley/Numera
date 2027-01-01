import { FOCUS_RING, pressableProps } from "@/lib/a11y"
import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { AlertCircle, Clock } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { CompanyLogo } from "@/components/ui/CompanyLogo"
import { PriceChangesNotice } from "@/components/recurring/PriceChangesNotice"
import { AnnualSwitchButton } from "@/components/recurring/AnnualSwitch"
import { DetectedQuestion } from "@/components/recurring/DetectedQuestion"
import { EssentialToggle } from "@/components/recurring/EssentialToggle"
import { EssentialsSummary } from "@/components/recurring/EssentialsSummary"
import { Progress } from "@/components/ui/progress"
import { TabsContent } from "@/components/ui/tabs"
import { formatCurrency, frequencyLabel } from "@/lib/utils"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

/** Onglet analyse : abonnements, investissements et autres flux récurrents. */
export function SubscriptionsTab({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { activeSubs, loadData, annualTotal, monthlyBreakdown, monthlyTotal, potentialSubs, safeFormat, setFlowSub, setSubTab, subTab, subsData } = ctx
  const detected = potentialSubs.flatMap((sub) => sub.detected ?? [])
  const { incoming, outgoing } = subsData?.totals_by_direction ?? {}
  const perYear = (annual = 0) => t("subscriptionsTab.parAn", { amount: formatCurrency(annual) })
  // Onglet « Autres » : entrées et sorties se lisent côte à côte, jamais additionnées
  const summaryCards = subTab === "other" ? [
    { label: t("subscriptionsTab.entrees"), amount: incoming?.monthly ?? 0, hint: perYear(incoming?.annual) },
    { label: t("subscriptionsTab.sorties"), amount: outgoing?.monthly ?? 0, hint: perYear(outgoing?.annual) },
  ] : subTab === "investments" ? [
    { label: t("subscriptionsTab.versementMensuel"), amount: monthlyTotal, hint: t("subscriptionsTab.moyenneMensuelleInvestie") },
    { label: t("subscriptionsTab.totalAnnuelProjete"), amount: annualTotal, hint: t("subscriptionsTab.objectifDInvestissementAnnuel") },
  ] : [
    { label: t("subscriptionsTab.coutMensuelTotal"), amount: monthlyTotal, hint: t("subscriptionsTab.preleveAutomatiquementChaqueMois") },
    { label: t("subscriptionsTab.impactAnnuel"), amount: annualTotal, hint: t("subscriptionsTab.budgetTotalSur12Mois") },
  ]
  return (
    <>
      <TabsContent value="subscriptions" className="space-y-6 md:space-y-8">
         <PriceChangesNotice changes={subsData?.price_changes} />
         <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
           <div className="scroll-fade-x flex max-w-full items-center gap-1 overflow-x-auto p-1 bg-slate-100 rounded-xl w-fit scrollbar-none [&::-webkit-scrollbar]:hidden [&>button]:shrink-0">
             <Button 
              variant={subTab === "subscriptions" ? "white" : "ghost"} 
              size="sm" 
              className={`h-9 rounded-lg font-bold text-xs px-4 ${subTab === "subscriptions" ? "shadow-xs" : "text-slate-500 hover:text-slate-900"}`}
              onClick={() => setSubTab("subscriptions")}
             >
               {t("subscriptionsTab.abonnements")}
             </Button>
             <Button 
              variant={subTab === "investments" ? "white" : "ghost"} 
              size="sm" 
              className={`rounded-lg font-bold text-xs px-4 ${subTab === "investments" ? "shadow-xs" : "text-slate-500 hover:text-slate-900"}`}
              onClick={() => setSubTab("investments")}
             >
               {t("subscriptionsTab.investissements")}
             </Button>
             <Button 
              variant={subTab === "other" ? "white" : "ghost"} 
              size="sm" 
              className={`rounded-lg font-bold text-xs px-4 ${subTab === "other" ? "shadow-xs" : "text-slate-500 hover:text-slate-900"}`}
              onClick={() => setSubTab("other")}
             >
               {t("subscriptionsTab.autresRecurrences")}
             </Button>
           </div>
           <div className="text-[0.6875rem] font-black uppercase tracking-widest text-slate-400">
             {i18n.t("misc.confirmedPotential", { ns: "recurring", active: activeSubs.length, potential: potentialSubs.length })}
           </div>
         </div>

         <div className="grid grid-cols-2 gap-3 md:gap-6 md:grid-cols-3">
           {summaryCards.map((card) => (
             <Card key={card.label} className="shadow-xs border-slate-100">
               <CardHeader className="pb-2">
                 <CardDescription className="font-medium text-slate-500">{card.label}</CardDescription>
               </CardHeader>
               <CardContent>
                 <CardTitle className="text-2xl md:text-3xl font-bold text-slate-900">{formatCurrency(card.amount)}</CardTitle>
                 <p className="text-xs text-slate-500 mt-1">{card.hint}</p>
               </CardContent>
             </Card>
           ))}

           <Card className="shadow-xs border-slate-100 col-span-2 md:col-span-1">
             <CardHeader className="pb-2">
               <CardDescription className="font-medium text-slate-500">
                 {subTab === "subscriptions" ? t("subscriptionsTab.servicesActifs") : subTab === "other" ? t("subscriptionsTab.recurrencesActives") : t("subscriptionsTab.plansDInvestissement")}
               </CardDescription>
             </CardHeader>
             <CardContent>
               <CardTitle className="text-2xl md:text-3xl font-bold text-slate-900">
                 {activeSubs.filter((s) => s.status !== "lapsed").length}
               </CardTitle>
               <p className="text-xs text-slate-400 mt-1">{i18n.t("misc.pendingDetections", { ns: "recurring", count: potentialSubs.length })}</p>
             </CardContent>
           </Card>
         </div>

         {subTab === "subscriptions" && <EssentialsSummary totals={subsData?.totals_by_essential} refreshKey={subsData} />}

         <div className="grid gap-6 lg:gap-8 lg:grid-cols-12">
           <div className={`${subTab === "other" ? "lg:col-span-12" : "lg:col-span-8"} space-y-6`}>
              <Card className="shadow-xs border-slate-100 overflow-hidden">
                <CardHeader className="border-b bg-slate-50/30">
                  <CardTitle className="text-lg">
                    {subTab === "subscriptions" ? t("subscriptionsTab.abonnementsConfirmes") : subTab === "other" ? t("subscriptionsTab.autresRecurrences") : t("subscriptionsTab.investissementsProgrammes")}
                  </CardTitle>
                </CardHeader>
                <CardContent className="p-0">
                  <div className="divide-y">
                    {activeSubs.length === 0 ? (
                      <div className="p-12 text-center">
                        <Clock className="h-8 w-8 text-slate-200 mx-auto mb-3" />
                        <p className="text-sm font-bold text-slate-400 uppercase tracking-widest">{t("subscriptionsTab.aucunElement")}</p>
                      </div>
                    ) : (
                      activeSubs.map((sub) => (
                        <div
                          key={`${sub.name}-${sub.amount}`}
                          className={`p-4 flex items-center justify-between gap-3 hover:bg-slate-50 transition-colors group cursor-pointer ${FOCUS_RING}`}
                          {...pressableProps(() => setFlowSub(sub))}
                        >
                          <div className="flex items-center gap-3 md:gap-4 min-w-0">
                            <CompanyLogo
                              name={sub.name}
                              logo={sub.logo}
                              className="h-10 w-10 md:h-12 md:w-12 rounded-2xl shrink-0 shadow-xs"
                            />
                            <div className="min-w-0">
                              <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                                <p className="font-bold text-slate-900 wrap-break-word">{sub.name}</p>
                                {sub.status === "lapsed" ? (
                                  <Badge title={t("subscriptionsTab.aucunPrelevementDepuisPlusDe")} className="bg-slate-100 text-slate-600 hover:bg-slate-100 border-none text-[0.6875rem] h-5 px-1.5 font-black uppercase">{t("subscriptionsTab.plusPreleve")}</Badge>
                                ) : (
                                  <Badge className="bg-emerald-100 text-emerald-700 hover:bg-emerald-100 border-none text-[0.6875rem] h-5 px-1.5 font-black uppercase">{t("subscriptionsTab.certifie")}</Badge>
                                )}
                              </div>
                              <div className="flex flex-wrap items-center gap-x-2 mt-0.5">
                                <span className="text-[0.6875rem] text-slate-500 font-bold uppercase tracking-wider">{sub.category_name}</span>
                                <span className="text-slate-300">•</span>
                                <span className="text-[0.6875rem] text-slate-500 font-bold uppercase tracking-wider">{frequencyLabel(sub.frequency)}</span>
                              </div>
                              {(subTab === "subscriptions" || (subTab === "other" && sub.flow_type === "Sortie" && sub.in_kind_total)) && (
                                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1.5">
                                  <EssentialToggle sub={sub} onChanged={loadData} />
                                  {subTab === "subscriptions" && <AnnualSwitchButton sub={sub} onSwitched={loadData} />}
                                </div>
                              )}
                            </div>
                          </div>
                          <div className="text-right flex items-center gap-6 shrink-0">
                            <div className="hidden sm:block text-right">
                              <p className="text-[0.6875rem] text-slate-400 font-black uppercase tracking-widest">{t("subscriptionsTab.prochain")}</p>
                              <p className="text-sm font-bold text-slate-700">
                                {safeFormat(sub.next_occurrence, "d MMM")}
                              </p>
                            </div>
                            <div>
                              <p className="text-base md:text-lg font-black text-slate-900 whitespace-nowrap tabular-nums">{formatCurrency(sub.amount)}</p>
                              <p className="text-[0.6875rem] font-bold text-slate-400 text-right whitespace-nowrap">
                                {subTab === "subscriptions" ? i18n.t("misc.perMonth", { ns: "recurring", amount: formatCurrency(sub.monthly_cost) }) : subTab === "other" ? i18n.t("misc.perMonth", { ns: "recurring", amount: formatCurrency(sub.monthly_cost) }) : t("subscriptionsTab.verse")}
                              </p>
                            </div>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </CardContent>
              </Card>

              {detected.length > 0 && (
                <Card className="shadow-xs border-amber-100 bg-amber-50/10">
                  <CardHeader className="border-b border-amber-100/50">
                    <CardTitle className="text-lg flex items-center gap-2 text-amber-900">
                      <AlertCircle className="h-5 w-5 text-amber-500" />
                      {t("subscriptionsTab.detectionsIntelligentes")}
                    </CardTitle>
                    <CardDescription className="text-amber-700/70">
                      {t("subscriptionsTab.abonnementsPotentielsTrouvesDansVotre")} {t("detected.question")}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="p-0">
                    <ul className="divide-y divide-amber-100">
                      {detected.map((item) => (
                        <li key={item.key} className="p-4"><DetectedQuestion detected={item} onAnswered={loadData} /></li>
                      ))}
                    </ul>
                  </CardContent>
                </Card>
              )}
           </div>

           {subTab !== "other" && <div className="lg:col-span-4 space-y-6">
              <Card className="shadow-xs border-slate-100">
                <CardHeader className="border-b pb-4">
                  <CardTitle className="text-lg">{t("subscriptionsTab.repartitionMensuelle")}</CardTitle>
                  {monthlyTotal > 0 && (
                    <CardDescription>
                      {i18n.t("misc.shareInMonthly", { ns: "recurring", label: subTab === "subscriptions" ? t("subscriptionsTab.partDeChaqueAbonnement") : t("subscriptionsTab.partDeChaquePlan"), amount: formatCurrency(monthlyTotal) })}
                    </CardDescription>
                  )}
                </CardHeader>
                <CardContent className="p-4 md:p-6">
                  {monthlyBreakdown.length === 0 || monthlyTotal <= 0 ? (
                    <p className="text-sm text-slate-400">{t("subscriptionsTab.aucunMontantMensuelARepartir")}</p>
                  ) : (
                    <ul className="space-y-4">
                      {monthlyBreakdown.map((sub) => {
                        const share = (sub.monthly_cost / monthlyTotal) * 100
                        return (
                          <li key={sub.name} className="space-y-1.5">
                            <div className="flex items-baseline justify-between gap-3 text-sm">
                              <span className="truncate font-medium text-slate-700">{sub.name}</span>
                              <span className="shrink-0 tabular-nums">
                                <span className="font-semibold text-slate-900">{formatCurrency(sub.monthly_cost)}</span>
                                <span className="ml-2 text-xs text-slate-400">{Math.round(share)} %</span>
                              </span>
                            </div>
                            <Progress value={share} className="h-1.5 bg-slate-100" indicatorClassName={subTab === "subscriptions" ? "bg-blue-500" : "bg-indigo-500"} />
                          </li>
                        )
                      })}
                    </ul>
                  )}
                </CardContent>
              </Card>
           </div>}
         </div>
      </TabsContent>
    </>
  )
}
