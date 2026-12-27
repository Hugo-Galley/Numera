import { useTranslation } from "react-i18next"
import { appLocale } from "@/i18n/locale"
import { AlertTriangle, ArrowRight, ArrowRightLeft, CheckCircle2, Database, LayoutList, RefreshCw } from "lucide-react"
import { Button } from "@/components/ui/button"
import { resetApiCache } from "@/lib/apiCache"
import { TransferReview } from "@/components/audit/TransferReview"
import { BankDuplicateDialog } from "./BankDuplicateDialog"
import { DetectedSubscriptionDialog } from "./DetectedSubscriptionDialog"
import { ExpectedRecurringDialog } from "./ExpectedRecurringDialog"
import { MerchantCreatorModal, RuleCreatorModal } from "./CreatorModals"
import { useAudit } from "./useAudit"
import { ActionDetail } from "./ActionDetail"
import { ActionList } from "./ActionList"

export default function ActionCenter() {
  const { t } = useTranslation("audit")
  const ctx = useAudit()
  const { activeAction, activeActionId, bankDuplicate, resolveBankDuplicate, setBankDuplicate, categories, data, error, expectedRecurring, setExpectedRecurring, detectedSubscription, setDetectedSubscription, loadActions, loading, navigate, normMerchant, ruleMerchant, setNormMerchant, setRuleMerchant, view } = ctx
  // Analyse relancée à la demande : on contourne le cache de lecture
  const reanalyze = () => {
    resetApiCache()
    loadActions()
  }

  if (view === "virements") {
    return (
      <div className="space-y-6">
        <Button variant="ghost" size="sm" onClick={() => navigate("/audit")} className="-ml-2 h-10 px-2 text-slate-500 md:h-8">
          <ArrowRight className="mr-2 h-4 w-4 rotate-180" />
          {t("shared.retourAuCentreDActions")}
        </Button>
        <div>
          <div className="mb-1 flex items-center gap-2">
            <ArrowRightLeft className="h-5 w-5 text-slate-700" />
            <h1 className="text-xl font-semibold text-slate-900">{t("index.virementsInternes")}</h1>
          </div>
          <p className="text-sm text-slate-500">
            {t("index.rapprocheLesMouvementsEntreTes")}
          </p>
        </div>
        <TransferReview />
      </div>
    )
  }

  if (loading) {
    return (
      <div className="flex h-[60vh] items-center justify-center">
        <div className="flex items-center gap-3 text-slate-500">
          <RefreshCw className="h-5 w-5 animate-spin" />
          <span className="text-sm font-medium">{t("index.analyseDesActions")}</span>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="rounded-md border border-rose-200 bg-white p-6">
        <div className="mb-2 flex items-center gap-2 text-rose-600">
          <AlertTriangle className="h-5 w-5" />
          <h2 className="text-sm font-semibold">{t("index.centreDActionsIndisponible")}</h2>
        </div>
        <p className="mb-4 text-sm text-slate-600">{error}</p>
        <Button onClick={reanalyze} variant="outline" size="sm">{t("index.relancerLAnalyse")}</Button>
      </div>
    )
  }

  if (!data) return null

  if (activeActionId && activeAction) {
    return (
      <ActionDetail ctx={ctx} />
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <div className="mb-1 flex items-center gap-2">
            <LayoutList className="h-5 w-5 text-slate-700" />
            <h1 className="text-xl font-semibold text-slate-900">{t("index.centreDActions")}</h1>
          </div>
          <p className="text-sm text-slate-500">
            {t("index.uneListeCentraliseeDesTaches")}
          </p>
        </div>
        <div className="grid grid-cols-2 gap-2 md:flex">
          <Button onClick={() => navigate("/audit?vue=virements")} variant="outline" className="h-11 gap-2 md:h-10">
            <ArrowRightLeft className="h-4 w-4" />
            {t("index.virementsInternes")}
          </Button>
          <Button onClick={reanalyze} variant="outline" className="h-11 gap-2 md:h-10">
            <RefreshCw className="h-4 w-4" />
            {t("index.actualiser")}
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-3 gap-2 sm:flex sm:flex-wrap sm:gap-4">
        <div className="flex min-w-0 flex-col gap-1 rounded-md border border-slate-200 bg-white p-3 sm:min-w-[140px]">
          <p className="text-xs font-medium text-slate-500">{t("shared.severityHigh")}</p>
          <p className="text-xl font-semibold text-rose-600">{data.summary.high_priority}</p>
        </div>
        <div className="flex min-w-0 flex-col gap-1 rounded-md border border-slate-200 bg-white p-3 sm:min-w-[140px]">
          <p className="text-xs font-medium text-slate-500">{t("shared.severityMedium")}</p>
          <p className="text-xl font-semibold text-amber-600">{data.summary.medium_priority}</p>
        </div>
        <div className="flex min-w-0 flex-col gap-1 rounded-md border border-slate-200 bg-white p-3 sm:min-w-[140px]">
          <p className="text-xs font-medium text-slate-500">{t("index.suggestions")}</p>
          <p className="text-xl font-semibold text-slate-700">{data.summary.low_priority}</p>
        </div>
      </div>

      {data.actions.length === 0 ? (
        <div className="rounded-md border border-slate-200 bg-white p-6 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50">
            <CheckCircle2 className="h-6 w-6 text-emerald-500" />
          </div>
          <h2 className="text-sm font-semibold text-slate-900">{t("index.toutEstAJour")}</h2>
          <p className="mt-1 text-sm text-slate-500">
            {t("index.felicitationsAucuneActionRequisePour")}
          </p>
        </div>
      ) : (
        <ActionList ctx={ctx} />
      )}

      {ruleMerchant && (
        <RuleCreatorModal 
          merchant={ruleMerchant.merchant}
          suggestedCategoryId={ruleMerchant.catId}
          suggestedDirection={ruleMerchant.direction}
          categories={categories}
          onCreated={loadActions}
          onClose={() => setRuleMerchant(null)}
        />
      )}

      {bankDuplicate && (
        <BankDuplicateDialog action={bankDuplicate} onResolve={(same) => void resolveBankDuplicate(same)} onClose={() => setBankDuplicate(null)} />
      )}

      {expectedRecurring && (
        <ExpectedRecurringDialog action={expectedRecurring} onAnswered={loadActions} onClose={() => setExpectedRecurring(null)} />
      )}

      {detectedSubscription && (
        <DetectedSubscriptionDialog action={detectedSubscription} onAnswered={loadActions} onClose={() => setDetectedSubscription(null)} />
      )}

      {normMerchant && (
        <MerchantCreatorModal 
          merchant={normMerchant.merchant}
          variants={normMerchant.variants}
          categories={categories}
          onCreated={loadActions}
          onClose={() => setNormMerchant(null)}
        />
      )}

      <div className="flex items-center gap-2 text-xs text-slate-400">
        <Database className="h-3.5 w-3.5" />
        {t("misc.lastAnalysis", { date: new Date(data.summary.checked_at).toLocaleString(appLocale()) })}
      </div>
    </div>
  )
}
