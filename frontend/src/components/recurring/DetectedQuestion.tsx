import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { CompanyLogo } from "@/components/ui/CompanyLogo"
import { useSubmit } from "@/hooks/useSubmit"
import { formatCurrency, frequencyLabel } from "@/lib/utils"
import { answerDetected, type DetectedAnswer, type DetectedSubscription } from "./detected"
import { formatDay } from "./ExpectedOperationLine"

interface Props {
  detected: DetectedSubscription
  onAnswered: () => Promise<void> | void
}

/** « C'est un abonnement ? » : détections des Échéances et fenêtre du Centre d'Actions, mêmes réponses. */
export function DetectedQuestion({ detected, onAnswered }: Props) {
  const { t } = useTranslation("recurring")
  const [answer, busy] = useSubmit(async (choice: DetectedAnswer) => {
    if (await answerDetected(detected, choice)) await onAnswered()
  })
  const amount = formatCurrency(detected.amount, detected.currency)
  const button = "h-11 md:h-9"
  return (
    <div role="group" aria-label={detected.name} className="space-y-3">
      <div className="flex items-start gap-3">
        <CompanyLogo name={detected.name} className="h-10 w-10 shrink-0 rounded-xl" />
        <div className="min-w-0 flex-1">
          <p className="wrap-break-word text-sm font-semibold text-slate-900">{detected.name}</p>
          <p className="text-xs text-slate-500">{t("detected.seen", { count: detected.occurrences, date: formatDay(detected.last_date) })}</p>
          <p className="wrap-break-word text-xs text-slate-500">{detected.account_name}</p>
        </div>
        <div className="shrink-0 text-right">
          <p className="whitespace-nowrap text-sm font-semibold tabular-nums text-slate-900">{detected.amount_varies ? t("detected.about", { amount }) : amount}</p>
          <p className="text-xs text-slate-500">{frequencyLabel(detected.frequency)}</p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
        <Button className={button} disabled={busy} onClick={() => void answer("subscription")}>{t("detected.yes")}</Button>
        <Button variant="outline" className={`${button} sm:order-last`} disabled={busy} onClick={() => void answer("no")}>{t("detected.no")}</Button>
        <Button variant="outline" className={`${button} col-span-2`} disabled={busy} onClick={() => void answer("recurring")}>{t("detected.recurring")}</Button>
      </div>
    </div>
  )
}
