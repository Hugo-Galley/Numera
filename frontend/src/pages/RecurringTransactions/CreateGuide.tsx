import { useEffect, useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import { ArrowLeft, ArrowRight } from "lucide-react"
import { Button } from "@/components/ui/button"
import { DialogFooter } from "@/components/ui/dialog"
import { cn } from "@/lib/utils"
import { FormAccountFields } from "./FormAccountFields"
import { FormMainFields } from "./FormMainFields"
import { FormOptionsFields } from "./FormOptionsFields"
import { FormScheduleFields } from "./FormScheduleFields"
import { FormSection } from "./FormSection"
import { FormSecurityFields } from "./FormSecurityFields"
import type { FormField } from "./formModel"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

const STEPS: { id: "what" | "where" | "when"; fields: FormField[] }[] = [
  { id: "what", fields: ["name", "amount"] },
  { id: "where", fields: ["account"] },
  { id: "when", fields: ["day"] },
]

/** Création d'une récurrence en trois étapes : quoi, d'où, quand. */
export function CreateGuide({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { formView, handleSubmit, handleSubmitBusy, missingFields, setShowErrors } = ctx
  const [index, setIndex] = useState(0)
  const heading = useRef<HTMLHeadingElement>(null)
  const moved = useRef(false)
  const step = STEPS[index]

  // Clavier et lecteur d'écran : la nouvelle étape est annoncée, le focus ne reste pas sur un bouton disparu
  useEffect(() => {
    if (moved.current) heading.current?.focus()
  }, [index])

  const go = (target: number) => {
    moved.current = true
    setShowErrors(false)
    setIndex(target)
  }
  const next = () => {
    if (step.fields.some((field) => missingFields.includes(field))) setShowErrors(true)
    else go(index + 1)
  }

  return (
    <>
      <div className="grid gap-4 py-2">
        <div className="space-y-2">
          <div aria-hidden className="flex gap-1.5">
            {STEPS.map(({ id }, i) => (
              <span key={id} className={cn("h-1 flex-1 rounded-full", i <= index ? "bg-slate-900" : "bg-slate-200")} />
            ))}
          </div>
          <p className="text-xs text-slate-500">{t("guide.progress", { step: index + 1, total: STEPS.length })}</p>
          <h3 ref={heading} tabIndex={-1} className="text-base font-semibold text-slate-900 outline-none">{t(`guide.${step.id}`)}</h3>
        </div>

        {step.id === "what" && <FormMainFields ctx={ctx} />}
        {step.id === "where" && (
          <>
            <FormAccountFields ctx={ctx} />
            {formView.showSecurities && <FormSecurityFields ctx={ctx} />}
          </>
        )}
        {step.id === "when" && (
          <>
            <FormScheduleFields ctx={ctx} />
            <FormSection title={t("formSections.options")} summary={t("formSections.optionsHint")}>
              <FormOptionsFields ctx={ctx} />
            </FormSection>
          </>
        )}
      </div>

      <DialogFooter className="gap-2 sm:justify-between">
        {index > 0 ? (
          <Button variant="outline" className="h-11 sm:h-10" onClick={() => go(index - 1)} disabled={handleSubmitBusy}>
            <ArrowLeft className="h-4 w-4" /> {t("guide.previous")}
          </Button>
        ) : (
          <Button variant="outline" className="h-11 sm:h-10" onClick={() => ctx.setIsFormOpen(false)}>{t("recurringFormDialog.annuler")}</Button>
        )}
        {index < STEPS.length - 1 ? (
          <Button className="h-11 sm:h-10" onClick={next}>
            {t("guide.next")} <ArrowRight className="h-4 w-4" />
          </Button>
        ) : (
          <Button className="h-11 sm:h-10" onClick={() => handleSubmit()} disabled={handleSubmitBusy}>
            {handleSubmitBusy ? t("recurringFormDialog.enregistrement") : t("recurringFormDialog.enregistrer")}
          </Button>
        )}
      </DialogFooter>
    </>
  )
}
