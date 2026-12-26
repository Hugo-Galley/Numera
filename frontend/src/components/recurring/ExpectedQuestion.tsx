import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import type { Answer, ExpectedOperation } from "./expected"
import { ExpectedOperationLine } from "./ExpectedOperationLine"

interface Props {
  question: ExpectedOperation
  busy: boolean
  onAnswer: (answer: Answer) => void
}

/** « C'est bien cette opération ? » : carte « À confirmer » des Échéances et fenêtre du Centre d'Actions. */
export function ExpectedQuestion({ question, busy, onAnswer }: Props) {
  const { t } = useTranslation("recurring")
  const button = "h-11 md:h-9"
  return (
    <div role="group" aria-label={question.recurring_name} className="space-y-3">
      <ExpectedOperationLine operation={question} />
      <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
        <Button className={button} disabled={busy} onClick={() => onAnswer("yes")}>{t("expected.yes")}</Button>
        <Button variant="outline" className={button} disabled={busy} onClick={() => onAnswer("no")}>{t("expected.no")}</Button>
        {question.amount_changed && question.can_update_amount && (
          <Button variant="outline" className={`${button} col-span-2`} disabled={busy} onClick={() => onAnswer("yesNewAmount")}>{t("expected.yesNewAmount")}</Button>
        )}
      </div>
    </div>
  )
}
