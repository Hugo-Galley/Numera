import { nowLocalInput, toInputValue, toNaiveLocal } from "@/lib/dates"
import { errorMessage, parseDecimal, parsePositiveAmount } from "@/lib/utils"
import i18n from "i18next"
import { toast } from "sonner"
import { useEffect, useEffectEvent } from "react"
import { useLocation, useNavigate, useSearchParams } from "react-router-dom"
import { useSubmit } from "@/hooks/useSubmit"
import { Transaction } from "./types"
import type { useAccountDetailState } from "./useAccountDetailState"
import type { useAccountForms } from "./useAccountForms"
import type { useAccountDetailData } from "./useAccountDetailData"
import { deleteTransactionsById, getTransactionsBankMatch, patchTransactionsById, postTransactions, postTransactionsUnmerge } from "@/lib/api/transactions"
import { appLocale } from "@/i18n/locale"
import type { ApiBody } from "@/lib/api/types"

/** Date courte d'une opération (« 12/06/2026 » en français). */
const shortDate = (iso: string) => new Date(iso).toLocaleDateString(appLocale())

/** Création, modification et suppression des transactions du compte. */
export function useTransactionActions(p: ReturnType<typeof useAccountDetailState> & ReturnType<typeof useAccountForms> & ReturnType<typeof useAccountDetailData>) {
  const { confirm, id, account, transactions, formatCurrency, setTxOpen, editTxId, setEditTxId, txDate, setTxDate, txType, setTxType, txMerchant, setTxMerchant, txAmount, setTxAmount, txCurrency, setTxCurrency, txCategoryId, setTxCategoryId, txTagIds, setTxTagIds, txNote, setTxNote, txIsRecurring, setTxIsRecurring, txIsExceptional, setTxIsExceptional, loadData } = p
  const resetTxForm = () => {
    setEditTxId(null)
    setTxDate(nowLocalInput())
    setTxType("Sortie")
    setTxMerchant("")
    setTxAmount("")
    setTxCurrency(account?.currency || "EUR")
    setTxCategoryId("none")
    setTxTagIds([])
    setTxNote("")
    setTxIsRecurring(false)
    setTxIsExceptional(false)
  }

  /** Opération bancaire déjà reçue que la saisie recouvre : la ligne à compléter, `false` si l'utilisateur dit que ce
   * n'est pas la même (doute), `null` s'il n'y en a pas. Sûr → sans question ; doute → on demande. */
  const bankMatchFor = async (payload: { date: string; type: string; amount: number; merchant: string }): Promise<{ id: number; date: string } | false | null> => {
    if (txType === "Solde Initial") return null
    const query = new URLSearchParams({ account_id: String(id), date: payload.date, type: payload.type, amount: String(payload.amount), merchant: payload.merchant })
    const { confidence, candidate: bank } = await getTransactionsBankMatch(`?${query}`)
    if (!bank || confidence === "none") return null
    if (confidence === "sure") return bank
    const same = await confirm(
      i18n.t("tx.bank.question", { ns: "accountDetail", merchant: bank.merchant, amount: formatCurrency(bank.amount), date: shortDate(bank.date) }),
      { title: i18n.t("tx.bank.questionTitle", { ns: "accountDetail" }), confirmLabel: i18n.t("tx.bank.same", { ns: "accountDetail" }), cancelLabel: i18n.t("tx.bank.notSame", { ns: "accountDetail" }), destructive: false },
    )
    return same ? bank : false
  }

  /** Sépare une saisie et l'opération bancaire rapprochée (les deux lignes reviennent). */
  const unmerge = async (transactionId: number) => {
    try {
      await postTransactionsUnmerge(transactionId)
      toast.success(i18n.t("tx.bank.unmerged", { ns: "accountDetail" }))
      await loadData({ quiet: true })
    } catch (error) {
      toast.error(errorMessage(error, i18n.t("tx.bank.unmergeError", { ns: "accountDetail" })))
    }
  }

  const handleUnmergeTransaction = async () => {
    if (!editTxId) return
    setTxOpen(false)
    resetTxForm()
    await unmerge(editTxId)
  }

  const [handleCreateTransaction, handleCreateTransactionBusy] = useSubmit(async () => {
    let merchant = txMerchant
    if (txType === "Solde Initial" && !merchant) {
      merchant = "Solde Initial"
    }

    if (!merchant) {
      toast.error(i18n.t("tx.toast.needMerchant", { ns: "accountDetail" }))
      return
    }
    // Un Solde Initial peut valoir 0 ; toute autre opération doit avoir un montant strictement positif
    if (parsePositiveAmount(txAmount) === null && !(txType === "Solde Initial" && parseDecimal(txAmount) === 0)) {
      toast.error(i18n.t("tx.toast.needAmount", { ns: "accountDetail" }))
      return
    }

    try {
      const payload = {
        account_id: Number(id),
        date: toNaiveLocal(txDate),
        type: txType,
        merchant: merchant,
        category_id: txCategoryId && txCategoryId !== "none" ? Number(txCategoryId) : null,
        tag_ids: txTagIds,
        amount: parseDecimal(txAmount),
        currency: txCurrency,
        note: txNote || null,
        is_recurring: txIsRecurring,
        is_exceptional: txType === "Sortie" && txIsExceptional,
      }
      const match = await bankMatchFor(payload)
      if (match) {
        await postTransactions({ ...payload, merge_into_id: match.id })
        const bankId = match.id
        toast.success(i18n.t("tx.bank.mergedToast", { ns: "accountDetail", date: shortDate(match.date) }), {
          action: { label: i18n.t("tx.bank.undo", { ns: "accountDetail" }), onClick: () => void unmerge(bankId) },
        })
      } else {
        await postTransactions(match === false ? { ...payload, ignore_bank_match: true } : payload)
        toast.success(i18n.t("tx.toast.added", { ns: "accountDetail" }))
      }
      setTxOpen(false)
      resetTxForm()
      await loadData({ quiet: true })
    } catch (error) {
      toast.error(errorMessage(error, i18n.t("tx.toast.addError", { ns: "accountDetail" })))
    }
  })

  const [handleUpdateTransaction, handleUpdateTransactionBusy] = useSubmit(async () => {
    if (!editTxId) return
    
    let merchant = txMerchant
    if (txType === "Solde Initial" && !merchant) {
      merchant = "Solde Initial"
    }

    if (!merchant) {
      toast.error(i18n.t("tx.toast.needMerchant", { ns: "accountDetail" }))
      return
    }
    // Un Solde Initial peut valoir 0 ; toute autre opération doit avoir un montant strictement positif
    if (parsePositiveAmount(txAmount) === null && !(txType === "Solde Initial" && parseDecimal(txAmount) === 0)) {
      toast.error(i18n.t("tx.toast.needAmount", { ns: "accountDetail" }))
      return
    }

    try {
      const payload: ApiBody<"/transactions/{transaction_id}", "patch"> = {
        date: toNaiveLocal(txDate),
        type: txType,
        merchant: merchant,
        category_id: txCategoryId && txCategoryId !== "none" ? Number(txCategoryId) : null,
        tag_ids: txTagIds,
        amount: parseDecimal(txAmount),
        currency: txCurrency,
        note: txNote || null,
        is_recurring: txIsRecurring,
        is_exceptional: txType === "Sortie" && txIsExceptional,
      }
      await patchTransactionsById(editTxId, payload)
      toast.success(i18n.t("tx.toast.updated", { ns: "accountDetail" }))
      setTxOpen(false)
      resetTxForm()
      await loadData({ quiet: true })
    } catch (error) {
      toast.error(errorMessage(error, i18n.t("tx.toast.updateError", { ns: "accountDetail" })))
    }
  })

  const handleEditTransaction = (tx: Transaction) => {
    setEditTxId(tx.id)
    setTxDate(toInputValue(tx.date))
    setTxType(tx.type)
    setTxMerchant(tx.merchant)
    setTxAmount(String(tx.original_amount || tx.amount).replace(".", ","))
    setTxCurrency(tx.currency || account?.currency || "EUR")
    setTxCategoryId(tx.category_id ? String(tx.category_id) : "none")
    setTxTagIds(tx.tags?.map(t => t.id) || [])
    setTxNote(tx.note || "")
    setTxIsRecurring(tx.is_recurring)
    setTxIsExceptional(!!tx.is_exceptional)
    setTxOpen(true)
  }

  // Ouverture depuis ⌘K : saisie rapide (?new=tx&type=&amount=&merchant=) ou transaction trouvée (state)
  const location = useLocation()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  // Lancé quand le compte chargé ou l'entrée d'historique change ; les formulaires et l'URL sont lus au moment de l'appel
  const openFromLocation = useEffectEvent(() => {
    if (!account) return
    const openTransaction = (location.state as { openTransaction?: Transaction } | null)?.openTransaction
    if (openTransaction && openTransaction.account_id === account.id) {
      handleEditTransaction(openTransaction)
    } else if (searchParams.get("new") === "tx") {
      resetTxForm()
      const type = searchParams.get("type")
      if (type === "Sortie" || type === "Entree") setTxType(type)
      setTxAmount(searchParams.get("amount") ?? "")
      setTxMerchant(searchParams.get("merchant") ?? "")
      setTxCurrency(account.currency || "EUR")
      setTxOpen(true)
    } else {
      return
    }
    navigate(location.pathname, { replace: true, state: null })
  })
  useEffect(() => {
    openFromLocation()
  }, [account?.id, location.key])

  const handleDeleteTransaction = async (txId: number) => {
    const target = transactions.find((t) => t.id === txId)
    const detail = target ? i18n.t("tx.toast.deleteDetail", { ns: "accountDetail", merchant: target.merchant, amount: formatCurrency(target.amount), date: toInputValue(target.date).slice(0, 10).split("-").reverse().join("/") }) : ""
    if (!(await confirm(i18n.t("tx.toast.confirmDelete", { ns: "accountDetail", detail })))) return
    try {
      await deleteTransactionsById(txId)
      toast.success(i18n.t("tx.toast.deleted", { ns: "accountDetail" }))
      await loadData({ quiet: true })
    } catch (error) {
      toast.error(errorMessage(error, i18n.t("tx.toast.deleteError", { ns: "accountDetail" })))
    }
  }

  // -- Handlers (Investment Flux) --
  return { resetTxForm, handleUnmergeTransaction, handleCreateTransaction, handleCreateTransactionBusy, handleUpdateTransaction, handleUpdateTransactionBusy, handleEditTransaction, location, navigate, searchParams, handleDeleteTransaction }
}
