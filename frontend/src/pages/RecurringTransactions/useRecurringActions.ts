import i18n from "i18next"
import { dateLocale } from "@/i18n/locale"
import { format } from "date-fns"
import { errorMessage, formatCurrency } from "@/lib/utils"
import { toNaiveLocal } from "@/lib/dates"
import { toast } from "sonner"
import { useEffect, useEffectEvent } from "react"
import { useSubmit } from "@/hooks/useSubmit"
import { Category, Account, RecurringFrequency, RecurringTransaction, RecurringType, Subscription } from "./types"
import { emptyForm, formFrom, type RecurringForm } from "./formModel"
import type { useRecurringState } from "./useRecurringState"
import type { useRecurringForm } from "./useRecurringForm"
import { getAccounts } from "@/lib/api/accounts"
import { getAnalyticsAssetAllocationSuggestions, getAnalyticsSubscriptions, postAnalyticsSubscriptionsIgnore } from "@/lib/api/analytics"
import { getCategories } from "@/lib/api/classement"
import { resetApiCache } from "@/lib/apiCache"
import { deleteRecurringTransactionsById, getRecurringTransactions, patchRecurringTransactionsById, postRecurringTransactions, postRecurringTransactionsTrigger } from "@/lib/api/recurring"
import { logger } from "@/lib/logger"

/** Chargement et actions : création, modification, suppression, déclenchement, validation des détections. */
export function useRecurringActions(p: ReturnType<typeof useRecurringState> & ReturnType<typeof useRecurringForm> & { loadExpected: () => Promise<void> }) {
  const { confirm, loadExpected, setRecurringTxs, accounts, setAccounts, categories, setCategories, setSubsData, setSuggestions, setLoading, setLoadFailed, setIsFormOpen, editingTx, setEditingTx, setIsManualQuantityOpen, formData, setFormData, formView, missingFields, setShowErrors } = p

  const loadData = async () => {
    setLoading(true)
    // À part : son échec ne masque pas la liste
    void loadExpected()
    try {
      const [txsData, accountsData, categoriesData, sData, suggestionsData] = await Promise.all([
        getRecurringTransactions<RecurringTransaction[]>(),
        getAccounts<Account[]>(),
        getCategories<Category[]>("?include_archived=false"),
        getAnalyticsSubscriptions("?include_other=true"),
        getAnalyticsAssetAllocationSuggestions()
      ])
      setRecurringTxs(txsData || [])
      setAccounts(accountsData?.filter(a => a) || [])
      setCategories(categoriesData || [])
      setSubsData(sData)
      if (suggestionsData) setSuggestions(suggestionsData)
      setLoadFailed(false)
    } catch {
      setLoadFailed(true)
    } finally {
      setLoading(false)
    }
  }

  /** « Réessayer » : relit sans resservir la réponse en cache. */
  const retryLoad = () => {
    resetApiCache()
    void loadData()
  }

  const loadOnMount = useEffectEvent(() => { loadData() })
  useEffect(() => {
    loadOnMount()
  }, [])

  const openForm = (form: RecurringForm, tx: RecurringTransaction | null) => {
    setEditingTx(tx)
    setShowErrors(false)
    setIsManualQuantityOpen(Number(form.quantity) > 0)
    setFormData(form)
    setIsFormOpen(true)
  }

  const handleOpenCreate = () => openForm(emptyForm(accounts), null)

  const handleOpenEdit = (tx: RecurringTransaction) => openForm(formFrom(tx), tx)

  const [handleSubmit, handleSubmitBusy] = useSubmit(async () => {
    if (missingFields.length > 0) {
      setShowErrors(true)
      toast.error(i18n.t("useRecurringActions.veuillezRemplirLesChampsObligatoires", { ns: "recurring" }))
      return
    }

    // Un titre masqué par le type choisi n'est pas enregistré (en automatique, les anciennes valeurs sont gardées)
    const keepSecurity = formView.showSecurities || formData.kind === "auto"
    const creditDay = formView.destination && formData.transfer_credit_day
    const payload = {
      ...formData,
      kind: formData.kind === "auto" ? null : formData.kind,
      // Les sélecteurs n'offrent que des valeurs connues de l'API
      type: formView.type as RecurringType,
      frequency: formData.frequency as RecurringFrequency,
      account_id: parseInt(formData.account_id),
      amount: parseFloat(formData.amount),
      category_id: formData.category_id === "none" ? null : parseInt(formData.category_id),
      transfer_to_account_id: formView.destination?.id ?? null,
      transfer_credit_day: creditDay ? parseInt(creditDay) : null,
      day_of_month: parseInt(formData.day_of_month),
      excluded_months: formData.frequency === "monthly" && formData.excluded_months.length > 0 ? formData.excluded_months : null,
      start_date: toNaiveLocal(formData.start_date),
      asset_class: (keepSecurity && formData.asset_class) || null,
      sector: (keepSecurity && formData.sector) || null,
      geographic_zone: (keepSecurity && formData.geographic_zone) || null,
      ticker: formView.showSecurities && formData.ticker ? formData.ticker.trim().toUpperCase() : null,
      isin: keepSecurity && formData.isin ? formData.isin.trim().toUpperCase() : null,
      quantity: keepSecurity && formData.quantity ? parseFloat(formData.quantity) : null,
      unit_price: keepSecurity && formData.unit_price ? parseFloat(formData.unit_price) : null,
      whole_shares: keepSecurity && Boolean(formData.ticker) && !formData.quantity && formData.whole_shares,
      etf_profile_id: keepSecurity ? formData.etf_profile_id : null,
      logo: formData.logo || null,
    }

    try {
      if (editingTx) {
        await patchRecurringTransactionsById(editingTx.id, payload)
        toast.success(i18n.t("useRecurringActions.transactionRecurrenteMiseAJour", { ns: "recurring" }))
      } else {
        await postRecurringTransactions(payload)
        toast.success(i18n.t("useRecurringActions.transactionRecurrenteCreee", { ns: "recurring" }))
      }
      setIsFormOpen(false)
      loadData()
    } catch (error) {
      logger.error("Error saving recurring tx:", error)
      toast.error(errorMessage(error, i18n.t("useRecurringActions.erreurLorsDeLEnregistrement", { ns: "recurring" })))
    }
  })

  const handleDelete = async (id: number) => {
    if (!(await confirm(i18n.t("useRecurringActions.etesVousSurDeVouloir", { ns: "recurring" })))) return
    try {
      await deleteRecurringTransactionsById(id)
      toast.success(i18n.t("useRecurringActions.transactionRecurrenteSupprimee", { ns: "recurring" }))
      loadData()
    } catch (error) {
      logger.error("Error deleting recurring tx:", error)
      toast.error(i18n.t("useRecurringActions.erreurLorsDeLaSuppression", { ns: "recurring" }))
    }
  }

  const [handleTrigger, handleTriggerBusy] = useSubmit(async () => {
    try {
      const count = await postRecurringTransactionsTrigger<number>({})
      toast.success(i18n.t("misc.generated", { ns: "recurring", count: count }))
      loadData()
    } catch (error) {
      logger.error("Error triggering generation:", error)
      toast.error(i18n.t("useRecurringActions.erreurLorsDeLaGeneration", { ns: "recurring" }))
    }
  })

  const toggleActive = async (tx: RecurringTransaction) => {
    try {
      await patchRecurringTransactionsById(tx.id, { is_active: !tx.is_active })
      loadData()
    } catch {
      toast.error(i18n.t("useRecurringActions.erreurLorsDeLaModification", { ns: "recurring" }))
    }
  }

  const handleOpenValidate = (potential: Subscription, isInvest: boolean = false) => {
    const form = emptyForm(accounts, isInvest ? "investments" : "subscriptions")
    const securities = isInvest ? accounts.find(a => a.type === "investissement") : undefined
    openForm({
      ...form,
      ...(securities && { account_id: securities.id.toString(), currency: securities.currency, type: "versement" }),
      name: potential.name,
      amount: potential.amount.toString(),
      category_id: categories.find(c => c.name === potential.category_name)?.id.toString() || "none",
      note: isInvest ? "Validé comme investissement" : "Validé depuis détection automatique",
    }, null)
  }

  const handleIgnoreDetection = async (potential: Subscription) => {
    if (!(await confirm(i18n.t("misc.ignoreConfirm", { ns: "recurring", name: potential.name, amount: formatCurrency(potential.amount) }), { title: i18n.t("misc.ignoreTitle", { ns: "recurring" }), confirmLabel: i18n.t("misc.ignoreLabel", { ns: "recurring" }), destructive: false }))) return
    try {
      await postAnalyticsSubscriptionsIgnore({
        merchant: potential.name,
        amount: potential.amount
      })
      toast.success(i18n.t("useRecurringActions.suggestionIgnoree", { ns: "recurring" }))
      loadData()
    } catch (error) {
      logger.error("Error ignoring detection:", error)
      toast.error(i18n.t("useRecurringActions.erreurLorsDeLOperation", { ns: "recurring" }))
    }
  }

  const safeFormat = (dateStr: string | null | undefined, formatStr: string) => {
    if (!dateStr) return "-"
    try {
      const d = new Date(dateStr)
      if (isNaN(d.getTime())) return "-"
      return format(d, formatStr, { locale: dateLocale() })
    } catch {
      return "-"
    }
  }
  return { loadData, retryLoad, handleOpenCreate, handleOpenEdit, handleSubmit, handleSubmitBusy, handleDelete, handleTrigger, handleTriggerBusy, toggleActive, handleOpenValidate, handleIgnoreDetection, safeFormat }
}
