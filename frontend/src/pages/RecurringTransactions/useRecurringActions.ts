import i18n from "i18next"
import { dateLocale } from "@/i18n/locale"
import { format } from "date-fns"
import { errorMessage, formatCurrency } from "@/lib/utils"
import { toNaiveLocal } from "@/lib/dates"
import { toast } from "sonner"
import { useEffect, useEffectEvent } from "react"
import { useSubmit } from "@/hooks/useSubmit"
import { Category, Account, RecurringFrequency, RecurringTransaction, RecurringType, Subscription } from "./types"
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
  const { confirm, loadExpected, setRecurringTxs, accounts, setAccounts, categories, setCategories, setSubsData, setSuggestions, setLoading, setLoadFailed, setIsFormOpen, editingTx, setEditingTx, setIsIrregularSubmenuOpen, setIsManualQuantityOpen, formData, setFormData, showSecurities } = p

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

  const handleOpenCreate = () => {
    setEditingTx(null)
    setIsIrregularSubmenuOpen(false)
    setIsManualQuantityOpen(false)
    const firstAccount = accounts[0]
    setFormData({
      account_id: firstAccount?.id.toString() || "",
      name: "",
      type: firstAccount?.type === "investissement" ? "versement" : "Sortie",
      amount: "",
      currency: firstAccount?.currency || "EUR",
      category_id: "none",
      frequency: "monthly",
      day_of_month: "1",
      excluded_months: [],
      start_date: format(new Date(), "yyyy-MM-dd"),
      is_active: true,
      auto_generate: false,
      transfer_to_account_id: "none",
      transfer_credit_day: "",
      note: "",
      asset_class: "",
      sector: "",
      geographic_zone: "",
      ticker: "",
      isin: "",
      quantity: "",
      unit_price: "",
      whole_shares: false,
      etf_profile_id: null,
      logo: null,
    })
    setIsFormOpen(true)
  }

  const handleOpenEdit = (tx: RecurringTransaction) => {
    setEditingTx(tx)
    setIsIrregularSubmenuOpen(Boolean(tx.excluded_months && tx.excluded_months.length > 0))
    setIsManualQuantityOpen(Boolean(tx.quantity && tx.quantity > 0))
    setFormData({
      account_id: tx.account_id.toString(),
      name: tx.name,
      type: tx.type,
      amount: tx.amount.toString(),
      currency: tx.currency,
      category_id: tx.category_id?.toString() || "none",
      frequency: tx.frequency,
      day_of_month: tx.day_of_month?.toString() || "1",
      excluded_months: tx.excluded_months || [],
      start_date: format(new Date(tx.start_date), "yyyy-MM-dd"),
      is_active: tx.is_active,
      auto_generate: tx.auto_generate,
      transfer_to_account_id: tx.transfer_to_account_id?.toString() || "none",
      transfer_credit_day: tx.transfer_credit_day?.toString() || "",
      note: tx.note || "",
      asset_class: tx.asset_class || "",
      sector: tx.sector || "",
      geographic_zone: tx.geographic_zone || "",
      ticker: tx.ticker || "",
      isin: tx.isin || "",
      quantity: tx.quantity != null ? tx.quantity.toString() : "",
      unit_price: tx.unit_price != null ? tx.unit_price.toString() : "",
      whole_shares: Boolean(tx.whole_shares),
      etf_profile_id: tx.etf_profile_id || null,
      logo: tx.logo || null,
    })
    setIsFormOpen(true)
  }

  const [handleSubmit, handleSubmitBusy] = useSubmit(async () => {
    if (!formData.name || !formData.amount || !formData.account_id) {
      toast.error(i18n.t("useRecurringActions.veuillezRemplirLesChampsObligatoires", { ns: "recurring" }))
      return
    }

    const hasTransfer = formData.type === "Sortie" && formData.transfer_to_account_id !== "none"
    const payload = {
      ...formData,
      // Les sélecteurs n'offrent que des valeurs connues de l'API
      type: formData.type as RecurringType,
      frequency: formData.frequency as RecurringFrequency,
      account_id: parseInt(formData.account_id),
      amount: parseFloat(formData.amount),
      category_id: formData.category_id === "none" ? null : parseInt(formData.category_id),
      transfer_to_account_id: hasTransfer ? parseInt(formData.transfer_to_account_id) : null,
      transfer_credit_day: hasTransfer && formData.transfer_credit_day ? parseInt(formData.transfer_credit_day) : null,
      day_of_month: parseInt(formData.day_of_month),
      excluded_months: formData.frequency === "monthly" && formData.excluded_months.length > 0 ? formData.excluded_months : null,
      start_date: toNaiveLocal(formData.start_date),
      asset_class: formData.asset_class || null,
      sector: formData.sector || null,
      geographic_zone: formData.geographic_zone || null,
      ticker: showSecurities && formData.ticker ? formData.ticker.trim().toUpperCase() : null,
      isin: formData.isin ? formData.isin.trim().toUpperCase() : null,
      quantity: formData.quantity ? parseFloat(formData.quantity) : null,
      unit_price: formData.unit_price ? parseFloat(formData.unit_price) : null,
      whole_shares: Boolean(formData.ticker) && !formData.quantity && formData.whole_shares,
      etf_profile_id: formData.etf_profile_id || null,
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
    setEditingTx(null)
    setIsIrregularSubmenuOpen(false)
    let acc = accounts[0]
    if (isInvest) {
      const invAcc = accounts.find(a => a.type === "investissement")
      if (invAcc) acc = invAcc
    }

    setFormData({
      account_id: acc?.id.toString() || "",
      name: potential.name,
      type: isInvest ? "versement" : "Sortie",
      amount: potential.amount.toString(),
      currency: acc?.currency || "EUR",
      category_id: categories.find(c => c.name === potential.category_name)?.id.toString() || "none",
      frequency: "monthly",
      day_of_month: "1",
      excluded_months: [],
      start_date: format(new Date(), "yyyy-MM-dd"),
      is_active: true,
      auto_generate: false,
      transfer_to_account_id: "none",
      transfer_credit_day: "",
      note: isInvest ? "Validé comme investissement" : "Validé depuis détection automatique",
      asset_class: "",
      sector: "",
      geographic_zone: "",
      ticker: "",
      isin: "",
      quantity: "",
      unit_price: "",
      whole_shares: false,
      etf_profile_id: null,
      logo: null,
    })
    setIsFormOpen(true)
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
