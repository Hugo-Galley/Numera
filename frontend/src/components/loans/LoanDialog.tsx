import { isOneOf } from "@/lib/guards"
import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"

import { FormSection } from "@/components/forms/FormSection"
import { StepGuide } from "@/components/forms/StepGuide"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LogoPicker } from "@/components/ui/LogoPicker"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useSubmit } from "@/hooks/useSubmit"
import { todayLocal } from "@/lib/dates"
import { errorMessage, formatCurrency, formatRate } from "@/lib/utils"

import { loanKindLabel, type LoanKind, type LoanSummary } from "./types"
import { patchLoansById, postLoans } from "@/lib/api/loans"

const LOAN_KINDS: LoanKind[] = ["immobilier", "auto", "consommation", "etudiant", "autre"]

interface LoanDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Crédit à modifier ; absent = création */
  loan?: LoanSummary | null
  onSaved: (loan: LoanSummary) => void
}

interface FormState {
  name: string
  institution: string
  logo: string | null
  kind: LoanKind
  principal: string
  annual_rate_pct: string
  duration_years: string
  start_date: string
  insurance_monthly: string
}

const EMPTY: FormState = {
  name: "",
  institution: "",
  logo: null,
  kind: "immobilier",
  principal: "",
  annual_rate_pct: "",
  duration_years: "",
  start_date: "",
  insurance_monthly: "",
}

function fromLoan(loan: LoanSummary): FormState {
  return {
    name: loan.name,
    institution: loan.institution ?? "",
    logo: loan.logo,
    kind: loan.kind,
    principal: String(loan.principal).replace(".", ","),
    annual_rate_pct: String(loan.annual_rate_pct).replace(".", ","),
    duration_years: String(Math.round((loan.duration_months / 12) * 100) / 100).replace(".", ","),
    start_date: loan.start_date,
    insurance_monthly: loan.insurance_monthly ? String(loan.insurance_monthly).replace(".", ",") : "",
  }
}

const toNumber = (value: string) => Number(value.replace(",", ".").replace(/\s/g, ""))

export function LoanDialog({ open, onOpenChange, loan, onSaved }: LoanDialogProps) {
  const { t } = useTranslation("loans")
  const { t: tc } = useTranslation("common")
  const [form, setForm] = useState<FormState>(EMPTY)

  useEffect(() => {
    if (open) setForm(loan ? fromLoan(loan) : { ...EMPTY, start_date: todayLocal() })
  }, [open, loan])

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }))

  // Conditions incomplètes ou incohérentes : en modification, la section se déplie d'elle-même
  const invalidTerms =
    !(toNumber(form.principal) > 0) || !(Math.round(toNumber(form.duration_years) * 12) >= 1)
    || !(toNumber(form.annual_rate_pct || "0") >= 0) || !form.start_date

  const [handleSave, saving] = useSubmit(async () => {
    const principal = toNumber(form.principal)
    const rate = toNumber(form.annual_rate_pct || "0")
    const months = Math.round(toNumber(form.duration_years) * 12)
    if (!form.name.trim() || invalidTerms) {
      toast.error(t("dialog.missingFields"))
      return
    }
    const payload = {
      name: form.name.trim(),
      institution: form.institution.trim() || null,
      logo: form.logo,
      kind: form.kind,
      principal,
      annual_rate_pct: rate,
      duration_months: months,
      start_date: form.start_date,
      insurance_monthly: toNumber(form.insurance_monthly || "0") || 0,
    }
    try {
      const saved = loan
        ? await patchLoansById<LoanSummary>(loan.id, payload)
        : await postLoans<LoanSummary>(payload)
      toast.success(loan ? t("dialog.updated") : t("dialog.added"))
      onSaved(saved)
      onOpenChange(false)
    } catch (error) {
      toast.error(errorMessage(error, t("dialog.saveError")))
    }
  })

  const input = (key: "name" | "institution" | "principal" | "annual_rate_pct" | "duration_years" | "start_date" | "insurance_monthly", id: string, label: string, props: React.ComponentProps<typeof Input>) => (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} value={form[key]} onChange={(e) => set(key, e.target.value)} {...props} />
    </div>
  )

  const identity = (
    <>
      {input("name", "loan-name", t("dialog.name"), { placeholder: t("dialog.namePlaceholder") })}
      <div className="grid gap-4 sm:grid-cols-2">
        {input("institution", "loan-institution", t("dialog.bank"), { placeholder: t("dialog.bankPlaceholder") })}
        <div className="grid gap-2">
          <Label htmlFor="loan-dialog-1">{t("dialog.type")}</Label>
          <Select value={form.kind} onValueChange={(v) => { if (isOneOf(LOAN_KINDS, v)) set("kind", v) }}>
            <SelectTrigger id="loan-dialog-1"><SelectValue /></SelectTrigger>
            <SelectContent>
              {LOAN_KINDS.map((kind) => (
                <SelectItem key={kind} value={kind}>{loanKindLabel(kind)}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>
    </>
  )
  const terms = (
    <div className="grid gap-4 sm:grid-cols-2">
      {input("principal", "loan-principal", t("dialog.principal"), { inputMode: "decimal", placeholder: "200000" })}
      {input("annual_rate_pct", "loan-rate", t("dialog.rate"), { inputMode: "decimal", placeholder: "3,6" })}
      {input("duration_years", "loan-duration", t("dialog.duration"), { inputMode: "decimal", placeholder: "25" })}
      {input("start_date", "loan-start", t("dialog.firstPayment"), { type: "date" })}
    </div>
  )
  const options = (
    <FormSection
      title={tc("disclosure.options")}
      summary={toNumber(form.insurance_monthly) > 0 ? t("dialog.insuranceSummary", { amount: formatCurrency(toNumber(form.insurance_monthly)) }) : t("dialog.optionsHint")}
    >
      {input("insurance_monthly", "loan-insurance", t("dialog.insurance"), { inputMode: "decimal", placeholder: "0" })}
      <div className="grid gap-2">
        <Label>{t("dialog.logo")}</Label>
        <LogoPicker value={form.logo} onChange={(logo) => set("logo", logo)} suggestFor={form.institution || form.name} />
      </div>
    </FormSection>
  )
  const termsSummary = [
    formatCurrency(toNumber(form.principal)),
    formatRate(toNumber(form.annual_rate_pct || "0")),
    t("dialog.years", { count: toNumber(form.duration_years) }),
  ].join(" · ")

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{loan ? t("dialog.editTitle") : t("dialog.newTitle")}</DialogTitle>
          <DialogDescription>
            {t("dialog.hint")}
          </DialogDescription>
        </DialogHeader>
        {loan ? (
          <>
            <div className="grid gap-4 py-2">
              {identity}
              <FormSection title={t("dialog.terms")} summary={termsSummary} forceOpen={invalidTerms}>{terms}</FormSection>
              {options}
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => onOpenChange(false)}>{tc("actions.cancel")}</Button>
              <Button onClick={() => handleSave()} disabled={saving} className="bg-slate-900 text-white hover:bg-slate-800">
                {saving ? tc("actions.saving") : tc("actions.save")}
              </Button>
            </DialogFooter>
          </>
        ) : (
          <StepGuide
            busy={saving}
            onCancel={() => onOpenChange(false)}
            onSubmit={() => handleSave()}
            steps={[
              {
                id: "identity",
                title: t("dialog.identity"),
                content: identity,
                check: () => {
                  if (!form.name.trim()) toast.error(t("dialog.missingName"))
                  return !!form.name.trim()
                },
              },
              { id: "terms", title: t("dialog.terms"), content: <>{terms}{options}</> },
            ]}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}
