import { useTranslation } from "react-i18next"
import { useEffect, useState } from "react"
import { toast } from "sonner"

import { FormSection } from "@/components/forms/FormSection"
import { LearnMore } from "@/components/forms/LearnMore"
import { StepGuide } from "@/components/forms/StepGuide"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { useSubmit } from "@/hooks/useSubmit"
import { errorMessage } from "@/lib/utils"
import { BenefitDeclaration, BenefitExtras, BenefitPayment, BenefitWhat, type AccountOption } from "./BenefitFields"
import { emptyForm, formFrom, missingIn, parseAmount, type BenefitForm, type BenefitStep } from "./benefitForm"
import type { Benefit } from "./BenefitsSection"
import { patchBenefitsById, postBenefits } from "@/lib/api/recurring"

const STEPS: BenefitStep[] = ["what", "payment", "options"]

interface Props {
  open: boolean
  editing: Benefit | null
  accounts: AccountOption[]
  onOpenChange: (open: boolean) => void
  onSaved: () => void
}

/** Aide perçue : trois étapes à la création, sections repliées à la modification. */
export function BenefitDialog({ open, editing, accounts, onOpenChange, onSaved }: Props) {
  const { t } = useTranslation("recurring")
  const { t: tc } = useTranslation("common")
  const [form, setForm] = useState<BenefitForm>(emptyForm)
  /** Étape incomplète au dernier enregistrement : sa section reste ouverte. */
  const [failed, setFailed] = useState<BenefitStep | null>(null)
  const set = (patch: Partial<BenefitForm>) => setForm((f) => ({ ...f, ...patch }))

  useEffect(() => {
    if (!open) return
    setForm(editing ? formFrom(editing) : emptyForm())
    setFailed(null)
  }, [open, editing])

  const check = (step: BenefitStep) => {
    const missing = missingIn(step, form)
    if (missing) toast.error(t(missing))
    return missing === null
  }

  const [save, saving] = useSubmit(async () => {
    const incomplete = STEPS.find((step) => !check(step)) ?? null
    setFailed(incomplete)
    if (incomplete) return
    const hasDeclaration = form.declaration_interval_months !== "none"
    const payload = {
      name: form.name.trim(),
      organization: form.organization.trim(),
      amount: parseAmount(form),
      payment_day: Math.min(31, Math.max(1, Number(form.payment_day) || 5)),
      match_pattern: form.match_pattern.trim(),
      account_id: form.account_id === "none" ? null : Number(form.account_id),
      start_date: form.start_date || null,
      declaration_interval_months: hasDeclaration ? Number(form.declaration_interval_months) : null,
      next_declaration_date: hasDeclaration ? form.next_declaration_date : null,
      note: form.note.trim() || null,
      logo: form.logo,
      auto_generate: form.auto_generate,
    }
    try {
      if (editing) await patchBenefitsById(editing.id, payload)
      else await postBenefits(payload)
      toast.success(editing ? t("benefitDialog.aideMiseAJour") : t("benefitDialog.aideAjoutee"))
      onOpenChange(false)
      onSaved()
    } catch (error) {
      toast.error(errorMessage(error, t("benefitDialog.erreurLorsDeLEnregistrement")))
    }
  })

  const accountName = accounts.find((a) => String(a.id) === form.account_id)?.name ?? t("benefitDialog.tousLesComptes")
  const declarations: Record<string, string> = {
    none: t("benefitDialog.aucune"), "1": t("benefitDialog.mensuelle"), "3": t("benefitDialog.trimestrielle"), "12": t("benefitDialog.annuelle"),
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="rounded-2xl sm:max-w-[540px]">
        <DialogHeader>
          <DialogTitle>{editing ? t("benefitDialog.modifierLAide") : t("benefitDialog.nouvelleAide")}</DialogTitle>
          <LearnMore short={t("benefitDialog.short")} details={t("benefitDialog.rienNEstAjouteA")} />
        </DialogHeader>
        {editing ? (
          <>
            <div className="grid gap-4 py-2">
              <BenefitWhat form={form} set={set} presets={false} />
              <FormSection title={t("benefitDialog.sectionPayment")} summary={`${accountName} · ${t("formSections.day", { day: form.payment_day })}`} forceOpen={failed === "payment"}>
                <BenefitPayment form={form} set={set} accounts={accounts} />
              </FormSection>
              <FormSection title={t("benefitDialog.declaration")} summary={declarations[form.declaration_interval_months]} forceOpen={failed === "options"}>
                <BenefitDeclaration form={form} set={set} />
              </FormSection>
              <FormSection title={tc("disclosure.options")} summary={form.note || t("benefitDialog.optionsHint")}>
                <BenefitExtras form={form} set={set} />
              </FormSection>
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => onOpenChange(false)}>{tc("actions.cancel")}</Button>
              <Button onClick={save} disabled={saving} className="bg-slate-900 text-white">{saving ? tc("actions.saving") : tc("actions.save")}</Button>
            </DialogFooter>
          </>
        ) : (
          <StepGuide
            busy={saving}
            onCancel={() => onOpenChange(false)}
            onSubmit={save}
            steps={[
              { id: "what", title: t("benefitDialog.stepWhat"), check: () => check("what"), content: <BenefitWhat form={form} set={set} presets /> },
              { id: "payment", title: t("benefitDialog.stepPayment"), check: () => check("payment"), content: <BenefitPayment form={form} set={set} accounts={accounts} /> },
              {
                id: "options",
                title: t("benefitDialog.stepDeclaration"),
                content: (
                  <>
                    <BenefitDeclaration form={form} set={set} />
                    <FormSection title={tc("disclosure.options")} summary={t("benefitDialog.optionsHint")}>
                      <BenefitExtras form={form} set={set} />
                    </FormSection>
                  </>
                ),
              },
            ]}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}
