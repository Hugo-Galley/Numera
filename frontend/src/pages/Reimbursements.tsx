import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { useCallback, useEffect, useState } from "react"
import { HandCoins, Link, Pencil, Trash2, X } from "lucide-react"
import { format } from "date-fns"
import { toast } from "sonner"

import { ClaimCandidatesDialog } from "@/components/reimbursements/ClaimCandidatesDialog"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { ErrorState } from "@/components/layout/ErrorState"
import { resetApiCache } from "@/lib/apiCache"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ApiError } from "@/lib/api"
import { formatCurrency, parsePositiveAmount } from "@/lib/utils"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import type { Claim, CurrencyDue, ReimbursementSummary } from "@/types/reimbursements"
import type { AccountLite } from "@/types/transfers"
import { useConfirm } from "@/providers/ConfirmProvider"
import { getAccounts } from "@/lib/api/accounts"
import { deleteReimbursementsClaimsById, getReimbursementsClaims, getReimbursementsSummary, patchReimbursementsClaimsById } from "@/lib/api/reimbursements"

/** « 100,00 € + 108,00 $US » : un montant par devise. */
const formatDues = (dues: CurrencyDue[] | undefined) =>
  dues?.length ? dues.map((d) => formatCurrency(d.amount, d.currency)).join(" + ") : formatCurrency(0)

export default function Reimbursements() {
  const { t } = useTranslation("reimbursements")
  const confirm = useConfirm()
  const [status, setStatus] = useState<"open" | "settled">("open")
  const [debtor, setDebtor] = useState<string | null>(null)
  const [claims, setClaims] = useState<Claim[]>([])
  const [summary, setSummary] = useState<ReimbursementSummary | null>(null)
  const [accounts, setAccounts] = useState<AccountLite[]>([])
  const [loading, setLoading] = useState(true)
  const [loadFailed, setLoadFailed] = useState(false)
  const [linking, setLinking] = useState<Claim | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams({ status })
      if (debtor) params.set("debtor", debtor)
      const [c, s, a] = await Promise.all([
        getReimbursementsClaims<Claim[]>(`?${params}`),
        getReimbursementsSummary<ReimbursementSummary>(),
        getAccounts<AccountLite[]>(),
      ])
      setClaims(c)
      setSummary(s)
      setAccounts(a)
      setLoadFailed(false)
    } catch {
      setLoadFailed(true)
    } finally {
      setLoading(false)
    }
  }, [status, debtor])

  useEffect(() => {
    load()
  }, [load])

  const accountName = (id: number) => accounts.find((a) => a.id === id)?.name ?? "Compte inconnu"

  // Édition du montant attendu : un dialogue (jamais window.prompt, bloquant et sans formatage)
  const [editingClaim, setEditingClaim] = useState<Claim | null>(null)
  const [editValue, setEditValue] = useState("")

  function editExpected(claim: Claim) {
    setEditingClaim(claim)
    setEditValue(String(claim.expected_amount))
  }

  async function saveExpected() {
    if (!editingClaim) return
    const amount = parsePositiveAmount(editValue)
    if (amount === null) {
      toast.error(t("reimbursements.leMontantDoitEtreUn"))
      return
    }
    try {
      await patchReimbursementsClaimsById(editingClaim.id, { expected_amount: amount })
      toast.success(t("reimbursements.creanceModifiee"))
      setEditingClaim(null)
      load()
    } catch (e) {
      toast.error(e instanceof ApiError && e.message ? e.message : t("reimbursements.echecDeLaModification"))
    }
  }

  async function remove(claim: Claim) {
    if (!(await confirm(i18n.t("misc.deleteClaimFull", { ns: "reimbursements", debtor: claim.debtor })))) return
    try {
      await deleteReimbursementsClaimsById(claim.id)
      toast.success(t("reimbursements.creanceSupprimee"))
      load()
    } catch {
      toast.error(t("reimbursements.echecDeLaSuppression"))
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-2xl md:text-3xl font-bold tracking-tight">
          <HandCoins className="h-7 w-7 text-emerald-600" />
          {t("reimbursements.remboursements")}
        </h1>
        <p className="text-slate-500">
          {t("reimbursements.depensesAvanceesPourDAutres")}
        </p>
      </div>

      <div className="grid grid-cols-2 gap-3 md:gap-4 lg:grid-cols-4">
        <Card className="col-span-2 border-slate-100 shadow-xs lg:col-span-1">
          <CardContent className="p-4">
            <p className="text-xs font-bold uppercase tracking-wider text-slate-500">{t("reimbursements.onMeDoit")}</p>
            <p className="mt-1 text-2xl font-black text-emerald-600 amount-blur">{formatDues(summary?.total_due)}</p>
          </CardContent>
        </Card>
        {summary?.debtors.map((d) => (
          <button
            key={d.debtor}
            type="button"
            onClick={() => setDebtor(debtor === d.debtor ? null : d.debtor)}
            className={`min-h-11 min-w-0 rounded-xl border p-3 text-left shadow-xs transition-colors md:p-4 ${
              debtor === d.debtor
                ? "border-emerald-300 bg-emerald-50"
                : "border-slate-100 bg-white hover:border-emerald-200"
            }`}
          >
            <p className="wrap-break-word font-bold text-slate-900 md:truncate">{d.debtor}</p>
            <p className="text-sm text-slate-500">
              {i18n.t("misc.debtorClaims", { ns: "reimbursements", amount: formatDues(d.due), count: d.claims })}
            </p>
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <Tabs className="max-sm:w-full" value={status} onValueChange={(v) => setStatus(v as "open" | "settled")}>
          <TabsList className="max-sm:grid max-sm:w-full max-sm:grid-cols-2 max-sm:h-11">
            <TabsTrigger value="open">{t("reimbursements.aRecevoir")}</TabsTrigger>
            <TabsTrigger value="settled">{t("reimbursements.soldees")}</TabsTrigger>
          </TabsList>
        </Tabs>
        {debtor && (
          <Button variant="outline" size="sm" className="h-10 gap-2 md:h-9" onClick={() => setDebtor(null)}>
            {debtor}
            <X className="h-3.5 w-3.5" />
            <span className="sr-only">{t("reimbursements.retirerLeFiltre")}</span>
          </Button>
        )}
      </div>

      {loadFailed ? (
        <ErrorState message={t("reimbursements.erreurLorsDuChargementDes")} onRetry={() => { resetApiCache(); void load() }} />
      ) : loading ? (
        <div className="space-y-3">
          {[0, 1, 2].map((i) => <Skeleton key={i} className="h-20 w-full rounded-xl" />)}
        </div>
      ) : claims.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-6 md:p-12 text-center text-sm text-slate-400">
          <HandCoins className="mx-auto mb-3 h-8 w-8 text-slate-300" />
          {status === "open"
            ? t("reimbursements.personneNeVousDoitRien")
            : t("reimbursements.aucuneCreanceSoldee")}
        </div>
      ) : (
        <div className="grid gap-3">
          {claims.map((c) => {
            const pct = c.expected_amount > 0 ? Math.min(100, (c.received / c.expected_amount) * 100) : 0
            return (
              <Card key={c.id} className="border-slate-100 shadow-xs">
                <CardContent className="flex flex-col gap-3 p-4 md:flex-row md:items-center md:justify-between">
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="font-bold text-slate-900">{c.debtor}</p>
                    <p className="wrap-break-word text-xs text-slate-500 md:truncate">
                      {format(new Date(c.expense.date), "dd/MM/yyyy")} · {c.expense.label} · {accountName(c.expense.account_id)} ·{" "}
                      <span className="amount-blur">{formatCurrency(c.expense.amount, c.currency)}</span>
                    </p>
                    <div className="h-1.5 w-full max-w-sm overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full bg-emerald-500" style={{ width: `${pct}%` }} />
                    </div>
                    <p className="text-xs text-slate-500">
                      {i18n.t("misc.receivedOf", { ns: "reimbursements", received: formatCurrency(c.received, c.currency), expected: formatCurrency(c.expected_amount, c.currency) })}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 md:gap-3">
                    <span className="order-first w-full whitespace-nowrap md:w-auto text-left text-lg font-black tabular-nums text-slate-900 amount-blur md:order-0 md:text-right">{formatCurrency(c.remaining, c.currency)}</span>
                    {c.remaining > 0 && (
                      <Button size="sm" className="h-10 flex-1 gap-2 md:h-9 md:flex-none" onClick={() => setLinking(c)}>
                        <Link className="h-4 w-4" />
                        {t("reimbursements.lierUnRemboursement")}
                      </Button>
                    )}
                    <Button variant="ghost" size="sm" className="h-10 w-10 p-0 text-slate-400 hover:text-indigo-600 md:h-8 md:w-8" onClick={() => editExpected(c)} aria-label={t("reimbursements.modifierLeMontantAttendu")}>
                      <Pencil className="h-4 w-4" />
                    </Button>
                    <Button variant="ghost" size="sm" className="h-10 w-10 p-0 text-slate-400 hover:text-red-600 md:h-8 md:w-8" onClick={() => remove(c)} aria-label={t("reimbursements.supprimerLaCreance")}>
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}

      <Dialog open={editingClaim !== null} onOpenChange={(open) => !open && setEditingClaim(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Montant attendu de {editingClaim?.debtor}</DialogTitle>
            <DialogDescription>
              Déjà reçu : {formatCurrency(editingClaim?.received ?? 0, editingClaim?.currency)}. Le montant attendu ne peut pas être inférieur.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="expected-amount">{t("reimbursements.montantAttendu")}</Label>
            <Input
              id="expected-amount"
              inputMode="decimal"
              value={editValue}
              onChange={(e) => setEditValue(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && saveExpected()}
              autoFocus
            />
          </div>
          <DialogFooter className="gap-2 sm:gap-0">
            <Button variant="ghost" onClick={() => setEditingClaim(null)}>{t("reimbursements.annuler")}</Button>
            <Button onClick={saveExpected}>{t("reimbursements.enregistrer")}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <ClaimCandidatesDialog
        claim={linking}
        accountName={accountName}
        onOpenChange={(o) => !o && setLinking(null)}
        onDone={() => {
          setLinking(null)
          load()
        }}
      />
    </div>
  )
}
