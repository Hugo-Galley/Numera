import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { DialogFooter } from "@/components/ui/dialog"
import { frequencyLabel } from "@/lib/utils"
import { FormAccountFields } from "./FormAccountFields"
import { FormMainFields } from "./FormMainFields"
import { FormOptionsFields } from "./FormOptionsFields"
import { FormScheduleFields } from "./FormScheduleFields"
import { FormSection } from "@/components/forms/FormSection"
import { FormSecurityFields } from "./FormSecurityFields"
import type { FormField } from "./formModel"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

/** Modification d'une récurrence : l'essentiel visible, le reste en sections repliées qui se résument. */
export function EditSections({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { categories, formData, formView, handleSubmit, handleSubmitBusy, missingFields, setIsFormOpen, showErrors } = ctx
  const failed = (field: FormField) => showErrors && missingFields.includes(field)
  const category = categories.find((c) => c.id.toString() === formData.category_id)
  const excluded = formData.excluded_months.length
  const schedule = t("formSections.scheduleSummary", { frequency: frequencyLabel(formData.frequency), day: formData.day_of_month })

  return (
    <>
      <div className="grid gap-4 py-2">
        <FormMainFields ctx={ctx} />
        <FormSection
          title={t("formSections.account")}
          summary={[formView.account?.name, category?.name].filter(Boolean).join(" · ")}
          forceOpen={failed("account")}
        >
          <FormAccountFields ctx={ctx} />
        </FormSection>
        {formView.showSecurities && (
          <FormSection title={t("formSections.security")} summary={formData.ticker || t("formSections.none")}>
            <FormSecurityFields ctx={ctx} />
          </FormSection>
        )}
        <FormSection title={t("formSections.schedule")} summary={schedule} forceOpen={failed("day")}>
          <FormScheduleFields ctx={ctx} />
        </FormSection>
        <FormSection
          title={t("formSections.options")}
          summary={[excluded > 0 && t("misc.excludedMonths", { count: excluded }), formData.note].filter(Boolean).join(" · ") || t("formSections.optionsHint")}
        >
          <FormOptionsFields ctx={ctx} />
        </FormSection>
      </div>

      <DialogFooter>
        <Button variant="outline" className="h-11 sm:h-10" onClick={() => setIsFormOpen(false)}>{t("recurringFormDialog.annuler")}</Button>
        <Button className="h-11 sm:h-10" onClick={() => handleSubmit()} disabled={handleSubmitBusy}>
          {handleSubmitBusy ? t("recurringFormDialog.enregistrement") : t("recurringFormDialog.enregistrer")}
        </Button>
      </DialogFooter>
    </>
  )
}
