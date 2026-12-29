import i18n from "i18next"
import { ArrowRightLeft, HandCoins, Info, MoreHorizontal, Pencil, Split, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { WorkHours } from "@/components/ui/work-hours"
import { endOfDayParam, startOfDayParam } from "@/lib/dates"
import { useEffect, useMemo } from "react"
import { Transaction } from "./types"
import type { useAccountDetailState } from "./useAccountDetailState"
import type { useAccountForms } from "./useAccountForms"
import type { useAccountDetailData } from "./useAccountDetailData"
import type { useTransactionActions } from "./useTransactionActions"
import type { useInvestmentActions } from "./useInvestmentActions"
import { getAnalyticsAccountFlowSummary } from "@/lib/api/analytics"

/** Vue de la liste : filtres locaux, tri, statistiques et menu d'actions d'une ligne. */
export function useTransactionView(p: ReturnType<typeof useAccountDetailState> & ReturnType<typeof useAccountForms> & ReturnType<typeof useAccountDetailData> & ReturnType<typeof useTransactionActions> & ReturnType<typeof useInvestmentActions>) {
  const { id, account, setReimbursementTx, setSplitTx, setDetailsTx, transactions, txVersion, flowSummary, setFlowSummary, debouncedSearch, dateStart, dateEnd, sortField, sortOrder, openTransferDialog, handleEditTransaction, handleDeleteTransaction } = p
  const filteredTransactions = useMemo(() => {
    return transactions
      .filter(tx => {
        const txDate = new Date(tx.date)

        let matchesDate = true
        if (dateStart) {
          const start = new Date(dateStart)
          start.setHours(0, 0, 0, 0)
          matchesDate = matchesDate && txDate >= start
        }
        if (dateEnd) {
          const end = new Date(dateEnd)
          end.setHours(23, 59, 59, 999)
          matchesDate = matchesDate && txDate <= end
        }

        return matchesDate
      })
      .sort((a, b) => {
        let comparison = 0
        switch (sortField) {
          case "date":
            comparison = new Date(a.date).getTime() - new Date(b.date).getTime()
            break
          case "merchant":
            comparison = a.merchant.localeCompare(b.merchant)
            break
          case "amount":
            comparison = a.amount - b.amount
            break
          case "category": {
            const getDisplayCategory = (tx: Transaction) => {
              if (tx.type === "Solde Initial") return i18n.t("txTypes.initial", { ns: "common" })
              if (tx.type === "Interets") return i18n.t("txTypes.Interets", { ns: "common" })
              return tx.category?.name || i18n.t("txTypes.uncategorized", { ns: "common" })
            }
            comparison = getDisplayCategory(a).localeCompare(getDisplayCategory(b))
            break
          }
          case "type":
            comparison = a.type.localeCompare(b.type)
            break
          case "running_balance":
            comparison = a.running_balance - b.running_balance
            break
        }
        
        // Secondary sort by ID for stability
        if (comparison === 0) {
          comparison = a.id - b.id
        }
        
        return sortOrder === "asc" ? comparison : -comparison
      })
  }, [transactions, dateStart, dateEnd, sortField, sortOrder])

  // KPI calculés par le backend (tout l'historique du compte, virements exclus) :
  // la liste chargée ici est paginée et ne suffit pas à les calculer correctement.
  // Relancés quand la période change ou quand la liste est rechargée en entier (après une écriture),
  // pas au « Charger plus » ; une réponse arrivée après un nouveau filtre est ignorée.
  useEffect(() => {
    if (!id) return
    let cancelled = false
    const params = new URLSearchParams({ account_id: id })
    if (dateStart) params.append("start_date", startOfDayParam(dateStart))
    if (dateEnd) params.append("end_date", endOfDayParam(dateEnd))
    // Recherche texte : même filtre que la liste, appliqué par le backend à toute l'historique (pas à la page chargée)
    if (debouncedSearch) params.append("search", debouncedSearch)
    getAnalyticsAccountFlowSummary<typeof flowSummary>(`?${params.toString()}`)
      .then((data) => { if (!cancelled) setFlowSummary(data) })
      .catch(() => { if (!cancelled) setFlowSummary(null) })
    return () => { cancelled = true }
  }, [id, dateStart, dateEnd, debouncedSearch, txVersion, setFlowSummary])

  const stats = useMemo(() => {
    const source = (debouncedSearch || dateStart || dateEnd) ? filteredTransactions : transactions
    if (source.length === 0 || !flowSummary) return null
    return {
      monthlyNetFlow: flowSummary.monthly_net_flow,
      monthlyVariation: flowSummary.monthly_variation,
      prevMonthlyNetFlow: flowSummary.prev_monthly_net_flow,
      count: source.length,
      avgTx: flowSummary.avg_expense,
    }
  }, [transactions, filteredTransactions, flowSummary, debouncedSearch, dateStart, dateEnd])

  const renderTxMenu = (tx: Transaction) => (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="sm" className="h-10 w-10 p-0 md:h-8 md:w-8" title="Actions">
            <MoreHorizontal className="h-4 w-4 text-slate-500" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" collisionPadding={12} className="w-56 max-md:**:[[role=menuitem]]:min-h-11">
          {tx.type === "Sortie" && !tx.is_transfer && account?.currency === "EUR" && (
            <>
              <DropdownMenuLabel className="py-1">
                <WorkHours amount={tx.amount - (tx.reimbursement_offset ?? 0)} className="text-xs text-slate-500" />
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
            </>
          )}
          {(tx.type === "Sortie" || tx.type === "Entree") && !tx.is_transfer && (
            <DropdownMenuItem onClick={() => setReimbursementTx(tx)}>
              <HandCoins className="mr-2 h-4 w-4" />
              {tx.type === "Sortie" ? i18n.t("tx.menu.owedToMe", { ns: "accountDetail" }) : i18n.t("tx.menu.assignClaim", { ns: "accountDetail" })}
            </DropdownMenuItem>
          )}
          {tx.type === "Sortie" && !tx.is_transfer && (
            <DropdownMenuItem onClick={() => setSplitTx(tx)}>
              <Split className="mr-2 h-4 w-4" />
              {tx.splits?.length ? i18n.t("tx.menu.editSplit", { ns: "accountDetail" }) : i18n.t("tx.menu.split", { ns: "accountDetail" })}
            </DropdownMenuItem>
          )}
          {(tx.type === "Sortie" || tx.type === "Entree") && (
            <DropdownMenuItem onClick={() => openTransferDialog(tx)}>
              <ArrowRightLeft className="mr-2 h-4 w-4" />
              {tx.is_transfer ? i18n.t("tx.menu.transferLinked", { ns: "accountDetail" }) : i18n.t("tx.menu.transfer", { ns: "accountDetail" })}
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onClick={() => setDetailsTx(tx)}>
            <Info className="mr-2 h-4 w-4" />
            {i18n.t("tx.menu.details", { ns: "accountDetail" })}
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => handleEditTransaction(tx)}>
            <Pencil className="mr-2 h-4 w-4" />
            {i18n.t("actions.edit", { ns: "common" })}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={() => handleDeleteTransaction(tx.id)} className="text-rose-600 focus:text-rose-600">
            <Trash2 className="mr-2 h-4 w-4" />
            {i18n.t("actions.delete", { ns: "common" })}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
  )

  return { filteredTransactions, stats, renderTxMenu }
}
