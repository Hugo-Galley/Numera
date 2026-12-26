import { format, parseISO } from "date-fns"
import { useTranslation } from "react-i18next"
import { dateLocale } from "@/i18n/locale"
import { formatCurrency } from "@/lib/utils"
import type { ExpectedOperation } from "./expected"

export const formatDay = (iso: string) => format(parseISO(iso), "d MMM yyyy", { locale: dateLocale() })

/** Opération de la banque face à sa récurrence : nom, libellé, date, montant (et montant attendu s'il a changé). */
export function ExpectedOperationLine({ operation }: { operation: ExpectedOperation }) {
  const { t } = useTranslation("recurring")
  return (
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="wrap-break-word text-sm font-semibold text-slate-900">{operation.recurring_name}</p>
        <p className="wrap-break-word text-sm text-slate-600">{operation.label}</p>
        <p className="text-xs text-slate-500">{formatDay(operation.transaction_date)}</p>
      </div>
      <div className="shrink-0 text-right tabular-nums">
        <p className="whitespace-nowrap text-sm font-semibold text-slate-900">{formatCurrency(operation.amount, operation.currency)}</p>
        {operation.amount_changed && (
          <p className="whitespace-nowrap text-xs text-amber-700">{t("expected.insteadOf", { amount: formatCurrency(operation.expected_amount, operation.currency) })}</p>
        )}
      </div>
    </div>
  )
}
