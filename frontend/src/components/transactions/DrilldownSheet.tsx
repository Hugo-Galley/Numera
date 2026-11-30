import { useTranslation } from "react-i18next"
import { dateLocale, monthName } from "@/i18n/locale"
import { useEffect, useEffectEvent, useMemo, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { format, parseISO } from "date-fns"
import { ArrowRight, ListFilter, Split } from "lucide-react"

import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { ErrorState } from "@/components/layout/ErrorState"
import { readDrilldown, useDrilldown } from "@/hooks/useDrilldown"
import { formatCurrency } from "@/lib/utils"
import { getAccounts } from "@/lib/api/accounts"
import { getTransactions, getTransactionsTotal } from "@/lib/api/transactions"

interface DrilldownTransaction {
  id: number
  account_id: number
  date: string
  merchant: string
  amount: number
  reimbursement_offset?: number
  note: string | null
  category: { id: number; name: string } | null
  merchant_obj?: { name: string } | null
  splits?: { category_id: number | null; amount: number; category?: { name: string } | null }[]
}

interface AccountOption {
  id: number
  name: string
  currency: string
}

// Taille de page demandée au backend : au-delà, la liste est tronquée et le total n'est pas affiché
const DRILLDOWN_LIMIT = 500

/** Panneau « transactions derrière ce chiffre », ouvert par `useDrilldown().openDrilldown`. */
export function DrilldownSheet() {
  const { t } = useTranslation("transactions")
  const [searchParams] = useSearchParams()
  const filters = useMemo(() => readDrilldown(searchParams), [searchParams])
  const { closeDrilldown } = useDrilldown()
  const [rows, setRows] = useState<DrilldownTransaction[]>([])
  // Nombre et total net calculés par le backend sur toute la sélection (la liste, elle, est tronquée)
  const [summary, setSummary] = useState<{ count: number; total: number } | null>(null)
  const [accounts, setAccounts] = useState<Record<number, AccountOption>>({})
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const [reload, setReload] = useState(0)

  const key = filters ? JSON.stringify(filters) : ""

  // Rechargé quand la sélection (`key`) ou le bouton « Réessayer » (`reload`) change : `filters` est lu au moment de
  // l'appel, sans être une dépendance (objet recréé à chaque lecture de l'URL)
  const fetchDrilldown = useEffectEvent((isCancelled: () => boolean) => {
    if (!filters) return
    setRows([])
    setSummary(null)
    setLoading(true)
    setFailed(false)
    const params = new URLSearchParams({
      month: String(filters.month),
      year: String(filters.year),
      period: "true",
      type: "Sortie",
      is_transfer: "false",
    })
    if (filters.categoryId === null) params.set("uncategorized", "true")
    else if (filters.categoryId !== undefined) params.set("category_id", String(filters.categoryId))
    if (filters.merchantName) params.set("merchant_name", filters.merchantName)
    if (filters.accountId) params.set("account_id", String(filters.accountId))
    else params.set("budget_scope", "true")

    const totalParams = new URLSearchParams(params)
    params.set("limit", String(DRILLDOWN_LIMIT))

    Promise.all([
      getTransactions<DrilldownTransaction[]>(`?${params.toString()}`),
      getTransactionsTotal(`?${totalParams.toString()}`),
      getAccounts<AccountOption[]>(),
    ])
      .then(([txs, totals, accs]) => {
        if (isCancelled()) return
        setRows(txs)
        setSummary(totals)
        setAccounts(Object.fromEntries(accs.map((a) => [a.id, a])))
      })
      .catch(() => !isCancelled() && setFailed(true))
      .finally(() => !isCancelled() && setLoading(false))
  })

  useEffect(() => {
    let cancelled = false
    fetchDrilldown(() => cancelled)
    return () => {
      cancelled = true
    }
  }, [key, reload])

  // Part affichée sur chaque ligne : la part de la catégorie filtrée pour une dépense découpée, nette des remboursements
  // (le total de la sélection, lui, vient du backend : `GET /transactions/total`)
  const shareOf = (tx: DrilldownTransaction) => {
    const net = tx.amount - (tx.reimbursement_offset ?? 0)
    if (filters?.categoryId && tx.splits?.length) {
      const part = tx.splits.filter((s) => s.category_id === filters.categoryId).reduce((sum, s) => sum + s.amount, 0)
      return tx.amount ? (net * part) / tx.amount : 0
    }
    return net
  }

  const currencyOf = (tx: DrilldownTransaction) => accounts[tx.account_id]?.currency ?? "EUR"
  const sameCurrency = rows.every((tx) => currencyOf(tx) === "EUR")

  return (
    <Sheet open={filters !== null} onOpenChange={(open) => !open && closeDrilldown()}>
      <SheetContent side="right" className="flex w-full flex-col gap-4 overflow-y-auto sm:max-w-lg">
        <SheetHeader>
          <SheetTitle className="flex items-center gap-2 pr-6">
            <ListFilter className="h-5 w-5 text-slate-400" />
            {filters?.label}
          </SheetTitle>
          <SheetDescription>
            {t("drilldownSheet.expensesOf", { period: filters ? `${monthName(filters.month).toLowerCase()} ${filters.year}` : "" })}
            {filters?.accountId && accounts[filters.accountId] ? ` · ${accounts[filters.accountId].name}` : ""}
            {!loading && summary && rows.length > 0 && sameCurrency && <> · {summary.count} opérations · {formatCurrency(summary.total)}</>}
          </SheetDescription>
        </SheetHeader>

        {failed ? (
          <ErrorState message={t("drilldownSheet.loadFailed")} onRetry={() => setReload((n) => n + 1)} />
        ) : loading ? (
          <div className="space-y-2">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-14 rounded-xl" />)}</div>
        ) : rows.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-500">{t("drilldownSheet.aucuneDepenseNeCorrespondLes")}</p>
        ) : (
          <ul className="divide-y rounded-xl border">
            {rows.map((tx) => {
              const share = shareOf(tx)
              const isPart = filters?.categoryId && (tx.splits?.length ?? 0) > 0
              return (
                <li key={tx.id}>
                  <Link
                    to={`/accounts/${tx.account_id}`}
                    className="flex min-h-14 items-center gap-3 px-3 py-2 hover:bg-slate-50"
                    onClick={closeDrilldown}
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-slate-900">{tx.merchant_obj?.name ?? tx.merchant}</p>
                      <p className="truncate text-xs text-slate-500">
                        {format(parseISO(tx.date), "d MMM", { locale: dateLocale() })}
                        {accounts[tx.account_id] ? ` · ${accounts[tx.account_id].name}` : ""}
                        {!filters?.categoryId && tx.category ? ` · ${tx.category.name}` : ""}
                        {tx.note ? ` · ${tx.note}` : ""}
                      </p>
                    </div>
                    <div className="shrink-0 text-right">
                      <p className="text-sm font-semibold tabular-nums text-slate-900">{formatCurrency(share, currencyOf(tx))}</p>
                      {isPart && (
                        <p className="flex items-center justify-end gap-1 text-[11px] text-slate-400">
                          <Split className="h-3 w-3" />sur {formatCurrency(tx.amount, currencyOf(tx))}
                        </p>
                      )}
                    </div>
                    <ArrowRight className="h-4 w-4 shrink-0 text-slate-300" />
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </SheetContent>
    </Sheet>
  )
}
