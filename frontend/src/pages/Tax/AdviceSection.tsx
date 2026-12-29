import { useTranslation } from "react-i18next"
import { Link } from "react-router-dom"
import { appLocale } from "@/i18n/locale"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { KIND_LABELS } from "./types"
import type { TaxCtx } from "./useTax"

/** Ordre de versement conseillé, en complément de la liste des enveloppes. */
export function AdviceSection({ ctx }: { ctx: TaxCtx }) {
  const { t } = useTranslation("tax")
  const { advice, overview } = ctx
  if (!overview || advice.length === 0) return null
  const months = overview.precaution_months
  return (
    <Card>
      <CardHeader className="p-4 md:p-6">
        <CardTitle>{t("advice.title")}</CardTitle>
        <CardDescription>
          {months == null ? t("advice.description")
            : t("advice.descriptionMonths", { months: months.toLocaleString(appLocale(), { maximumFractionDigits: 1 }) })}
        </CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-4 md:px-6 md:pb-6">
        <ol className="divide-y text-sm">
          {advice.map((step) => (
            <li key={step.rank} className="flex gap-4 py-3 first:pt-0 last:pb-0">
              <span className="w-3 shrink-0 tabular-nums text-slate-500">{step.rank}</span>
              <div className="min-w-0">
                <p className="font-semibold text-slate-900">
                  {step.account_id ? (
                    <Link to={`/accounts/${step.account_id}`} className="underline-offset-4 hover:underline">{step.account_name}</Link>
                  ) : (step.account_name ?? KIND_LABELS[step.kind])}
                </p>
                <p className="mt-0.5 text-slate-600">{step.reason}</p>
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  )
}
