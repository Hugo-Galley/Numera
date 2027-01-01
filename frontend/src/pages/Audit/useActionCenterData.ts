import i18n from "i18next"
import { toast } from "sonner"
import { useEffect, useState } from "react"
import { useNavigate, useSearchParams } from "react-router-dom"
import { Account, ActionCenterData, ActionItem, Category, IssueDetails, Transaction } from "./types"
import type { RuleForm } from "@/components/classement/RulesTab/ruleForm"
import { getAccounts } from "@/lib/api/accounts"
import { getAnalyticsActions, getAnalyticsAuditById, postAnalyticsActionsDismiss } from "@/lib/api/analytics"
import { getCategories } from "@/lib/api/classement"
import { postTransactionsIgnore, postTransactionsIgnoreDuplicate, postTransactionsKeepBoth, postTransactionsLinkById, postTransactionsMergeDuplicate } from "@/lib/api/transactions"

/** Chargement du Centre d'actions, détail d'un problème et actions (masquer, rapprocher, ignorer). */
export function useActionCenterData() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  // ?vue=virements : revue des virements internes (suggestions à lier, virements déjà liés)
  const view = searchParams.get("vue")
  const [data, setData] = useState<ActionCenterData | null>(null)
  const [categories, setCategories] = useState<Category[]>([])
  const [accounts, setAccounts] = useState<Account[]>([])
  const [details, setDetails] = useState<Record<string, IssueDetails>>({})
  const [activeActionId, setActiveActionId] = useState<string | null>(null)
  /** Règle proposée par une action ; `applyOnSave` : regrouper des écritures n'a de sens qu'en touchant les anciennes. */
  const [ruleDraft, setRuleDraft] = useState<{ initial: Partial<RuleForm>; applyOnSave: boolean } | null>(null)
  const [bankDuplicate, setBankDuplicate] = useState<ActionItem | null>(null)
  const [expectedRecurring, setExpectedRecurring] = useState<ActionItem | null>(null)
  const [detectedSubscription, setDetectedSubscription] = useState<ActionItem | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadingIssueId, setLoadingIssueId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function loadActions() {
    setLoading(true)
    setError(null)
    try {
      const [result, categoryRows, accountRows] = await Promise.all([
        getAnalyticsActions<ActionCenterData>(),
        getCategories<Category[]>("?include_archived=false"),
        getAccounts<Account[]>(),
      ])
      setData(result)
      setCategories(categoryRows || [])
      setAccounts(accountRows || [])
    } catch (err) {
      setError(err instanceof Error ? err.message : i18n.t("useActionCenterData.donneesIndisponibles", { ns: "audit" }))
    } finally {
      setLoading(false)
    }
  }

  async function dismissAction(e: React.MouseEvent, actionId: string) {
    e.stopPropagation()
    try {
      await postAnalyticsActionsDismiss({ id: actionId })
      setData(prev => prev ? {
        ...prev,
        actions: prev.actions.filter(a => a.id !== actionId)
      } : null)
      toast.success(i18n.t("useActionCenterData.actionMasquee", { ns: "audit" }))
    } catch {
      toast.error(i18n.t("useActionCenterData.impossibleDeMasquerLAction", { ns: "audit" }))
    }
  }

  async function handleAction(action: ActionItem) {
    const merchant = action.metadata?.merchant ?? ""
    if (action.action_type === "link" && action.action_url) {
      navigate(action.action_url)
      return
    }

    if (action.action_type === "modal_rule") {
      setRuleDraft({ applyOnSave: false, initial: { patterns: merchant ? [merchant] : [], category_id: action.metadata?.suggested_category_id ?? null, direction: action.metadata?.suggested_direction ?? null } })
      return
    }

    if (action.action_type === "modal_bank_duplicate") {
      setBankDuplicate(action)
      return
    }

    if (action.action_type === "modal_expected_recurring") {
      setExpectedRecurring(action)
      return
    }

    if (action.action_type === "modal_detected_subscription") {
      setDetectedSubscription(action)
      return
    }

    if (action.action_type === "modal_merchant") {
      setRuleDraft({ applyOnSave: true, initial: { patterns: action.metadata?.variants ?? (merchant ? [merchant] : []), merchant_name: merchant } })
      return
    }

    if (action.action_type === "modal_categorize") {
      const issueId = action.metadata?.issue_id
      if (!issueId) return
      
      setActiveActionId(action.id)
      if (details[issueId]) return

      setLoadingIssueId(action.id)
      try {
        const result = await getAnalyticsAuditById<IssueDetails>(issueId)
        setDetails((prev) => ({ ...prev, [issueId]: result }))
      } catch (err) {
        toast.error(err instanceof Error ? err.message : i18n.t("useActionCenterData.chargementImpossible", { ns: "audit" }))
      } finally {
        setLoadingIssueId(null)
      }
    }
  }

  const activeAction = data?.actions.find(a => a.id === activeActionId)
  const activeIssueId = activeAction?.metadata?.issue_id
  const detail = activeIssueId ? details[activeIssueId] : null

  async function refreshIssue(issueId: string) {
    const result = await getAnalyticsAuditById<IssueDetails>(issueId)
    setDetails((prev) => ({ ...prev, [issueId]: result }))
    await loadActions()
  }

  function updateTransactionInDetails(issueId: string, saved: Transaction) {
    setDetails((prev) => {
      const detail = prev[issueId]
      if (!detail) return prev
      return {
        ...prev,
        [issueId]: {
          ...detail,
          transactions: detail.transactions?.map((tx) => tx.id === saved.id ? saved : tx),
          duplicate_groups: detail.duplicate_groups?.map((group) => ({
            ...group,
            transactions: group.transactions.map((tx) => tx.id === saved.id ? saved : tx),
          })),
          transfer_pairs: detail.transfer_pairs?.map((pair) => ({
            sortie: pair.sortie.id === saved.id ? saved : pair.sortie,
            entree: pair.entree.id === saved.id ? saved : pair.entree,
          })),
        },
      }
    })
    loadActions()
  }

  function removeTransactionFromDetails(issueId: string, id: number) {
    setDetails((prev) => {
      const detail = prev[issueId]
      if (!detail) return prev
      return {
        ...prev,
        [issueId]: {
          ...detail,
          transactions: detail.transactions?.filter((tx) => tx.id !== id),
          duplicate_groups: detail.duplicate_groups
            ?.map((group) => ({ ...group, transactions: group.transactions.filter((tx) => tx.id !== id) }))
            .filter((group) => group.transactions.length > 1),
          transfer_pairs: detail.transfer_pairs?.filter((pair) => pair.sortie.id !== id && pair.entree.id !== id),
        },
      }
    })
    loadActions()
  }

  async function linkTransfer(sortieId: number, entreeId: number) {
    try {
      await postTransactionsLinkById(sortieId, entreeId, "?type=regular", {})
      toast.success(i18n.t("useActionCenterData.transfertRapproche", { ns: "audit" }))
      if (activeIssueId) await refreshIssue(activeIssueId)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : i18n.t("useActionCenterData.rapprochementImpossible", { ns: "audit" }))
    }
  }

  async function ignoreTransfer(sortieId: number) {
    try {
      await postTransactionsIgnore(sortieId, "", {})
      toast.success(i18n.t("shared.suggestionIgnoree", { ns: "audit" }))
      if (activeIssueId) await refreshIssue(activeIssueId)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : i18n.t("useActionCenterData.actionImpossible", { ns: "audit" }))
    }
  }

  async function ignoreDuplicate(transactions: Transaction[]) {
    try {
      await Promise.all(transactions.map((tx) => postTransactionsIgnoreDuplicate(tx.id, {})))
      toast.success(i18n.t("useActionCenterData.doublonsIgnores", { ns: "audit" }))
      if (activeIssueId) await refreshIssue(activeIssueId)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : i18n.t("useActionCenterData.actionImpossible", { ns: "audit" }))
    }
  }

  /** Doublon possible d'une saisie : `same` → la saisie absorbe l'opération bancaire, sinon les deux restent. */
  async function resolveBankDuplicate(same: boolean) {
    const bankId = bankDuplicate?.metadata?.bank_id
    if (!bankId) return
    try {
      if (same) await postTransactionsMergeDuplicate(bankId)
      else await postTransactionsKeepBoth(bankId)
      toast.success(i18n.t(same ? "bankDuplicate.merged" : "bankDuplicate.kept", { ns: "audit" }))
      setBankDuplicate(null)
      await loadActions()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : i18n.t("useActionCenterData.actionImpossible", { ns: "audit" }))
    }
  }

  useEffect(() => {
    if (!view) loadActions()
  }, [view])
  return { navigate, searchParams, view, data, setData, categories, setCategories, accounts, setAccounts, details, setDetails, activeActionId, setActiveActionId, ruleDraft, setRuleDraft, bankDuplicate, setBankDuplicate, resolveBankDuplicate, expectedRecurring, setExpectedRecurring, detectedSubscription, setDetectedSubscription, loading, setLoading, loadingIssueId, setLoadingIssueId, error, setError, loadActions, dismissAction, handleAction, activeAction, activeIssueId, detail, refreshIssue, updateTransactionInDetails, removeTransactionFromDetails, linkTransfer, ignoreTransfer, ignoreDuplicate }
}
