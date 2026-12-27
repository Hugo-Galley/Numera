import { useTranslation } from "react-i18next"
import { FormSection } from "@/components/forms/FormSection"
import { StepGuide } from "@/components/forms/StepGuide"
import { FormAccountFields } from "./FormAccountFields"
import { FormMainFields } from "./FormMainFields"
import { FormOptionsFields } from "./FormOptionsFields"
import { FormScheduleFields } from "./FormScheduleFields"
import { FormSecurityFields } from "./FormSecurityFields"
import type { FormField } from "./formModel"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

/** Création d'une récurrence en trois étapes : quoi, d'où, quand. */
export function CreateGuide({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { formView, handleSubmit, handleSubmitBusy, missingFields, setIsFormOpen, setShowErrors } = ctx

  const complete = (...fields: FormField[]) => () => {
    const missing = fields.some((field) => missingFields.includes(field))
    if (missing) setShowErrors(true)
    return !missing
  }

  return (
    <StepGuide
      busy={handleSubmitBusy}
      onCancel={() => setIsFormOpen(false)}
      onSubmit={() => handleSubmit()}
      onStep={() => setShowErrors(false)}
      steps={[
        { id: "what", title: t("guide.what"), check: complete("name", "amount"), content: <FormMainFields ctx={ctx} /> },
        {
          id: "where",
          title: t("guide.where"),
          check: complete("account"),
          content: (
            <>
              <FormAccountFields ctx={ctx} />
              {formView.showSecurities && <FormSecurityFields ctx={ctx} />}
            </>
          ),
        },
        {
          id: "when",
          title: t("guide.when"),
          content: (
            <>
              <FormScheduleFields ctx={ctx} />
              <FormSection title={t("formSections.options")} summary={t("formSections.optionsHint")}>
                <FormOptionsFields ctx={ctx} />
              </FormSection>
            </>
          ),
        },
      ]}
    />
  )
}
