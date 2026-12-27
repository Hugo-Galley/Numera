import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { AlertTriangle, CalendarClock, PiggyBank, Plus } from "lucide-react"
import { FormSection } from "@/components/forms/FormSection"
import { LearnMore } from "@/components/forms/LearnMore"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { ErrorState } from "@/components/layout/ErrorState"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { errorMessage, formatCurrency } from "@/lib/utils"
import { toast } from "sonner"
import { todayLocal } from "@/lib/dates"
import { useCallback, useEffect, useState } from "react"
import { useConfirm } from "@/providers/ConfirmProvider"
import { useSubmit } from "@/hooks/useSubmit"
import { intervals, Provision, ProvisionCard } from "./ProvisionCard"
import { getAccounts } from "@/lib/api/accounts"
import { getCategories } from "@/lib/api/classement"
import { deleteProvisionsById, getProvisions, getProvisionsSummary, patchProvisionsById, postProvisions } from "@/lib/api/savings"

interface ProvisionSummary {
  monthly_total: number
  target_now_total: number
  behind_count: number
  accounts: { account_id: number; account_name: string; balance: number; target_now: number; gap: number }[]
}

interface Option {
  id: number
  name: string
  type?: string
  active?: boolean
}

const emptyForm = () => ({
  name: "",
  amount: "",
  interval_months: "12",
  due_date: todayLocal(),
  category_id: "none",
  account_id: "none",
  note: "",
})

export function ProvisionsSection() {
  const { t } = useTranslation("savings")
  const { t: tc } = useTranslation("common")
  const confirm = useConfirm()
  const [provisions, setProvisions] = useState<Provision[]>([])
  const [summary, setSummary] = useState<ProvisionSummary | null>(null)
  const [categories, setCategories] = useState<Option[]>([])
  const [accounts, setAccounts] = useState<Option[]>([])
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [dialogOpen, setDialogOpen] = useState(false)
  const [editing, setEditing] = useState<Provision | null>(null)
  const [form, setForm] = useState(emptyForm)

  const load = useCallback(async () => {
    try {
      const [list, sum] = await Promise.all([
        getProvisions<Provision[]>(),
        getProvisionsSummary<ProvisionSummary>(),
      ])
      setProvisions(list)
      setSummary(sum)
      setFailed(false)
    } catch {
      setFailed(true)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
    Promise.all([getCategories<Option[]>("?include_archived=false"), getAccounts<Option[]>()])
      .then(([cats, accs]) => {
        setCategories(cats.filter((c) => c.type !== "revenu"))
        setAccounts(accs.filter((a) => a.active !== false))
      })
      .catch(() => undefined)
  }, [load])

  const openCreate = () => {
    setEditing(null)
    setForm(emptyForm())
    setDialogOpen(true)
  }

  const openEdit = (p: Provision) => {
    setEditing(p)
    setForm({
      name: p.name,
      amount: String(p.amount),
      interval_months: String(p.interval_months),
      due_date: p.next_due,
      category_id: p.category_id ? String(p.category_id) : "none",
      account_id: p.account_id ? String(p.account_id) : "none",
      note: p.note ?? "",
    })
    setDialogOpen(true)
  }

  const [save, saving] = useSubmit(async () => {
    const amount = parseFloat(form.amount.replace(",", "."))
    if (!form.name.trim() || !(amount > 0) || !form.due_date) {
      toast.error(t("provisionsSection.nomMontantEtDateD"))
      return
    }
    const payload = {
      name: form.name.trim(),
      amount,
      interval_months: Number(form.interval_months),
      due_date: form.due_date,
      category_id: form.category_id === "none" ? null : Number(form.category_id),
      account_id: form.account_id === "none" ? null : Number(form.account_id),
      note: form.note.trim() || null,
    }
    try {
      if (editing) await patchProvisionsById(editing.id, payload)
      else await postProvisions(payload)
      toast.success(editing ? t("provisionsSection.provisionMiseAJour") : t("provisionsSection.provisionCreee"))
      setDialogOpen(false)
      load()
    } catch (error) {
      toast.error(errorMessage(error, t("provisionsSection.erreurLorsDeLEnregistrement")))
    }
  })

  const remove = async (p: Provision) => {
    if (!(await confirm(i18n.t("misc.deleteProvision", { ns: "savings", name: p.name })))) return
    try {
      await deleteProvisionsById(p.id)
      toast.success(t("provisionsSection.provisionSupprimee"))
      load()
    } catch (error) {
      toast.error(errorMessage(error, t("provisionsSection.erreurLorsDeLaSuppression")))
    }
  }

  const toggleActive = async (p: Provision) => {
    try {
      await patchProvisionsById(p.id, { active: !p.active })
      load()
    } catch (error) {
      toast.error(errorMessage(error, t("provisionsSection.erreurLorsDeLaMise")))
    }
  }

  const options = [
    categories.find((c) => String(c.id) === form.category_id)?.name,
    accounts.find((a) => String(a.id) === form.account_id)?.name,
    form.note,
  ].filter(Boolean).join(" · ")

  return (
    <section className="space-y-4 md:space-y-6">
      <div className="flex flex-col justify-between gap-3 border-b pb-3 sm:flex-row sm:items-center md:pb-2">
        <div className="flex items-center gap-2">
          <CalendarClock className="h-5 w-5 text-slate-400" />
          <h2 className="text-xl font-bold text-slate-900">{t("provisionsSection.provisions")}</h2>
          {summary && summary.monthly_total > 0 && (
            <span className="text-sm text-slate-500">{i18n.t("misc.monthlyToSet", { ns: "savings", amount: formatCurrency(summary.monthly_total) })}</span>
          )}
        </div>
        <Button className="h-11 w-full rounded-xl shadow-xs sm:h-10 sm:w-auto" onClick={openCreate}>
          <Plus className="mr-2 h-4 w-4" />
          {t("provisionsSection.nouvelleProvision")}
        </Button>
      </div>

      {failed ? (
        <ErrorState message={i18n.t("misc.provisionsLoadFailed", { ns: "savings" })} onRetry={load} />
      ) : loading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => <Skeleton key={i} className="h-40 rounded-2xl" />)}
        </div>
      ) : provisions.length === 0 ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
            <PiggyBank className="h-10 w-10 text-slate-300" />
            <p className="max-w-md text-sm text-slate-500">
              {t("provisionsSection.taxeFonciereAssuranceVacancesDeclarez")}
            </p>
            <Button variant="outline" onClick={openCreate}>
              <Plus className="mr-2 h-4 w-4" />
              {t("provisionsSection.ajouterUneProvision")}
            </Button>
          </CardContent>
        </Card>
      ) : (
        <>
          {summary?.accounts.filter((a) => a.gap > 0).map((a) => (
            <div key={a.account_id} className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                {i18n.t("misc.gapWarning", { ns: "savings", account: a.account_name, balance: formatCurrency(a.balance), target: formatCurrency(a.target_now), gap: formatCurrency(a.gap) })}
              </span>
            </div>
          ))}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {provisions.map((p) => (
              <ProvisionCard key={p.id} provision={p} onEdit={() => openEdit(p)} onDelete={() => remove(p)} onToggle={() => toggleActive(p)} />
            ))}
          </div>
        </>
      )}

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent className="rounded-2xl sm:max-w-[500px]">
          <DialogHeader>
            <DialogTitle>{editing ? t("provisionsSection.modifierLaProvision") : t("provisionsSection.nouvelleProvision")}</DialogTitle>
            <LearnMore short={t("provisionsSection.short")} details={t("provisionsSection.rienNEstAjouteA")} />
          </DialogHeader>
          <div className="grid gap-4 py-2">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="grid gap-2">
                <Label htmlFor="prov-name">{t("provisionsSection.nom")}</Label>
                <Input id="prov-name" placeholder={t("provisionsSection.exTaxeFonciere")} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="prov-amount">{t("provisionsSection.montantParEcheance")}</Label>
                <Input id="prov-amount" inputMode="decimal" placeholder="1200" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} />
              </div>
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="grid gap-2">
                <Label htmlFor="provisions-section-1">{t("provisionsSection.periodicite")}</Label>
                <Select value={form.interval_months} onValueChange={(v) => setForm({ ...form, interval_months: v })}>
                  <SelectTrigger id="provisions-section-1"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {intervals().map((i) => <SelectItem key={i.value} value={i.value}>{i.label}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div className="grid gap-2">
                <Label htmlFor="prov-due">{t("provisionsSection.prochaineEcheance")}</Label>
                <Input id="prov-due" type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
              </div>
            </div>
            <FormSection title={tc("disclosure.options")} summary={options || t("provisionsSection.optionsHint")}>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="grid gap-2">
                  <Label htmlFor="provisions-section-2">{t("provisionsSection.categorieDeLaDepense")}</Label>
                  <Select value={form.category_id} onValueChange={(v) => setForm({ ...form, category_id: v })}>
                    <SelectTrigger id="provisions-section-2"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">{t("provisionsSection.aucune")}</SelectItem>
                      {categories.map((c) => <SelectItem key={c.id} value={String(c.id)}>{c.name}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </div>
                <div className="grid gap-2">
                  <Label htmlFor="provisions-section-3">{t("provisionsSection.compteDeMiseDeCote")}</Label>
                  <Select value={form.account_id} onValueChange={(v) => setForm({ ...form, account_id: v })}>
                    <SelectTrigger id="provisions-section-3"><SelectValue /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">{t("provisionsSection.aucunNonSuivi")}</SelectItem>
                      {accounts.map((a) => <SelectItem key={a.id} value={String(a.id)}>{a.name}</SelectItem>)}
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <div className="grid gap-2">
                <Label htmlFor="prov-note">{t("provisionsSection.note")}</Label>
                <Input id="prov-note" placeholder={t("provisionsSection.facultatif")} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
              </div>
            </FormSection>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDialogOpen(false)}>{t("provisionsSection.annuler")}</Button>
            <Button onClick={save} disabled={saving} className="bg-slate-900 text-white">{t("provisionsSection.enregistrer")}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  )
}
