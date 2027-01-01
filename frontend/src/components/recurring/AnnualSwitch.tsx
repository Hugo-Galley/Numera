import { CalendarClock } from "lucide-react"
import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { FormSection } from "@/components/forms/FormSection"
import { LearnMore } from "@/components/forms/LearnMore"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { useSubmit } from "@/hooks/useSubmit"
import { appLocale } from "@/i18n/locale"
import { getRecurringTransactionsAnnualSwitch, postRecurringTransactionsAnnualSwitch } from "@/lib/api/recurring"
import type { ApiResponse } from "@/lib/api/types"
import { todayLocal, toNaiveLocal } from "@/lib/dates"
import { cn, errorMessage, formatCurrency, formatRate, parseDecimal, parsePositiveAmount } from "@/lib/utils"

type Simulation = ApiResponse<"/recurring-transactions/{recurring_tx_id}/annual-switch", "get">

interface SwitchableSub {
  name: string
  recurring_id?: number | null
  frequency: string
}

const VERDICT_STYLE: Record<Simulation["verdict"], string> = {
  worth_it: "bg-emerald-50 text-emerald-800 border-emerald-100",
  worth_it_later: "bg-amber-50 text-amber-800 border-amber-100",
  neutral: "bg-slate-50 text-slate-700 border-slate-200",
  not_worth_it: "bg-rose-50 text-rose-800 border-rose-100",
}

/** Bouton « Passer en annuel » d'un abonnement mensuel : ouvre le micro-simulateur. */
export function AnnualSwitchButton({ sub, onSwitched, compact = false }: { sub: SwitchableSub; onSwitched: () => void; compact?: boolean }) {
  const { t } = useTranslation("recurring")
  const [open, setOpen] = useState(false)
  if (sub.recurring_id == null || sub.frequency !== "monthly") return null
  return (
    // La ligne entière ouvre le détail du flux : le bouton et sa fenêtre ne doivent pas le déclencher
    <div onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
      {compact ? (
        <Button type="button" variant="ghost" size="icon" className="h-8 w-8 text-slate-400 hover:text-slate-900" title={t("annualSwitch.button")} aria-label={`${t("annualSwitch.button")} : ${sub.name}`} onClick={() => setOpen(true)}>
          <CalendarClock className="h-4 w-4" />
        </Button>
      ) : (
        <Button type="button" variant="ghost" size="sm" className="h-8 gap-1.5 rounded-full px-2 text-xs font-bold text-slate-500 hover:text-slate-900" onClick={() => setOpen(true)}>
          <CalendarClock className="h-3.5 w-3.5" />
          {t("annualSwitch.button")}
        </Button>
      )}
      {open && (
        <AnnualSwitchDialog
          id={sub.recurring_id}
          name={sub.name}
          onClose={() => setOpen(false)}
          onSwitched={() => { setOpen(false); onSwitched() }}
        />
      )}
    </div>
  )
}

interface DialogProps {
  id: number
  name: string
  onClose: () => void
  onSwitched: () => void
}

function AnnualSwitchDialog({ id, name, onClose, onSwitched }: DialogProps) {
  const { t } = useTranslation("recurring")
  const { t: tc } = useTranslation("common")
  const [annual, setAnnual] = useState("")
  const [remaining, setRemaining] = useState("")
  const [switchDate, setSwitchDate] = useState(todayLocal())
  const [sim, setSim] = useState<Simulation | null>(null)

  const annualAmount = parsePositiveAmount(annual)
  const remainingAmount = remaining === "" ? 0 : parseDecimal(remaining)
  const remainingValid = Number.isFinite(remainingAmount) && remainingAmount >= 0

  // Simulation par le backend (seule source du calcul), relancée à chaque saisie après une courte pause
  useEffect(() => {
    if (annualAmount === null || !remainingValid) return
    let cancelled = false
    const timer = setTimeout(() => {
      const query = `?${new URLSearchParams({ annual_amount: String(annualAmount), remaining_amount: String(remainingAmount) })}`
      getRecurringTransactionsAnnualSwitch(id, query)
        .then((result) => { if (!cancelled) setSim(result) })
        .catch(() => { if (!cancelled) setSim(null) })
    }, 300)
    return () => { cancelled = true; clearTimeout(timer) }
  }, [id, annualAmount, remainingAmount, remainingValid])

  const shown = annualAmount !== null && remainingValid ? sim : null

  const [submit, busy] = useSubmit(async () => {
    if (annualAmount === null || !switchDate) return
    try {
      await postRecurringTransactionsAnnualSwitch(id, { annual_amount: annualAmount, switch_date: toNaiveLocal(switchDate) })
      toast.success(t("annualSwitch.done", { name }))
      onSwitched()
    } catch (error) {
      toast.error(errorMessage(error, t("annualSwitch.error")))
    }
  })

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose() }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto rounded-2xl sm:max-w-[30rem]">
        <DialogHeader>
          <DialogTitle>{t("annualSwitch.title", { name })}</DialogTitle>
          <LearnMore short={t("annualSwitch.short")} details={t("annualSwitch.description")} />
        </DialogHeader>
        <div className="grid gap-4 py-2">
          <div className="grid gap-2">
            <Label htmlFor="annual-switch-amount">{t("annualSwitch.annualPrice")}</Label>
            <Input id="annual-switch-amount" inputMode="decimal" autoFocus value={annual} onChange={(e) => setAnnual(e.target.value)} />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="annual-switch-date">{t("annualSwitch.switchDate")}</Label>
            <Input id="annual-switch-date" type="date" value={switchDate} onChange={(e) => setSwitchDate(e.target.value)} />
          </div>
          <FormSection
            title={t("annualSwitch.sectionRemaining")}
            summary={remaining && remainingValid ? formatCurrency(remainingAmount) : tc("actions.none")}
            forceOpen={!remainingValid}
          >
            <div className="grid gap-2">
              <Label htmlFor="annual-switch-remaining">{t("annualSwitch.remaining")}</Label>
              <Input id="annual-switch-remaining" inputMode="decimal" placeholder="0" value={remaining} onChange={(e) => setRemaining(e.target.value)} />
              <p className="text-xs text-slate-500">{t("annualSwitch.remainingHint")}</p>
            </div>
          </FormSection>
          {shown && <SimulationResult sim={shown} />}
        </div>
        <DialogFooter className="gap-2">
          <Button type="button" variant="outline" onClick={onClose}>{tc("actions.cancel")}</Button>
          <Button type="button" onClick={() => submit()} disabled={busy || !shown || !switchDate}>
            {t("annualSwitch.confirm")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function SimulationResult({ sim }: { sim: Simulation }) {
  const { t } = useTranslation("recurring")
  const money = (value: number) => formatCurrency(value, sim.currency)
  const months = new Intl.NumberFormat(appLocale(), { maximumFractionDigits: 1 }).format(sim.free_months)
  const tone = (value: number) => (value > 0 ? "text-emerald-700" : value < 0 ? "text-rose-700" : "text-slate-700")
  return (
    <div className="grid gap-3" aria-live="polite">
      <dl className="grid grid-cols-2 gap-3 rounded-xl border border-slate-200 p-3 text-sm">
        <div>
          <dt className="text-[0.6875rem] font-bold uppercase tracking-wider text-slate-500">{t("annualSwitch.billedMonths", { count: sim.billed_months })}</dt>
          <dd className="font-black tabular-nums text-slate-900">{money(sim.current_annual_cost)}</dd>
          <dd className="text-xs text-slate-500">{t("annualSwitch.perMonth", { amount: money(sim.monthly_amount) })}</dd>
        </div>
        <div>
          <dt className="text-[0.6875rem] font-bold uppercase tracking-wider text-slate-500">{t("annualSwitch.annual")}</dt>
          <dd className="font-black tabular-nums text-slate-900">{money(sim.annual_amount)}</dd>
          <dd className="text-xs text-slate-500">{t("annualSwitch.perMonth", { amount: money(sim.annual_monthly_equivalent) })}</dd>
        </div>
        <div>
          <dt className="text-[0.6875rem] font-bold uppercase tracking-wider text-slate-500">{t("annualSwitch.savingPerYear")}</dt>
          <dd className={cn("font-black tabular-nums", tone(sim.annual_saving))}>{money(sim.annual_saving)}</dd>
          <dd className="text-xs text-slate-500 amount-blur">{formatRate(sim.saving_pct, 1, true)}</dd>
        </div>
        {sim.remaining_amount > 0 ? (
          <div>
            <dt className="text-[0.6875rem] font-bold uppercase tracking-wider text-slate-500">{t("annualSwitch.savingFirstYear")}</dt>
            <dd className={cn("font-black tabular-nums", tone(sim.first_year_saving))}>{money(sim.first_year_saving)}</dd>
            <dd className="text-xs text-slate-500">{t("annualSwitch.firstYearCost", { amount: money(sim.first_year_cost) })}</dd>
          </div>
        ) : sim.free_months > 0 ? (
          <div>
            <dt className="text-[0.6875rem] font-bold uppercase tracking-wider text-slate-500">{t("annualSwitch.freeMonthsLabel")}</dt>
            <dd className="font-black tabular-nums text-emerald-700 amount-blur">{t("annualSwitch.freeMonths", { months })}</dd>
          </div>
        ) : null}
      </dl>
      <p className={cn("rounded-xl border px-3 py-2 text-sm font-bold", VERDICT_STYLE[sim.verdict])}>
        {t(`annualSwitch.verdict.${sim.verdict}`)}
      </p>
    </div>
  )
}
