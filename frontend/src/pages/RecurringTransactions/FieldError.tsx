import { useTranslation } from "react-i18next"
import type { FormField } from "./formModel"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

/** Message sous un champ manquant, après une tentative de passer à la suite ou d'enregistrer. */
export function FieldError({ ctx, field }: { ctx: RecurringTransactionsCtx; field: FormField }) {
  const { t } = useTranslation("recurring")
  if (!ctx.showErrors || !ctx.missingFields.includes(field)) return null
  return <p role="alert" className="text-xs font-medium text-rose-600">{t(`formErrors.${field}`)}</p>
}
