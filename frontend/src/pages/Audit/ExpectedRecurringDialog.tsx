import { useTranslation } from "react-i18next"
import { answerExpected, type Answer } from "@/components/recurring/expected"
import { ExpectedQuestion } from "@/components/recurring/ExpectedQuestion"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { useSubmit } from "@/hooks/useSubmit"
import { isExpectedOperation, type ActionItem } from "./types"

interface Props {
  action: ActionItem
  onAnswered: () => Promise<void>
  onClose: () => void
}

/** Opération de la banque qui réalise peut-être une récurrence : oui, non, ou oui avec un nouveau montant.
 * Fermer la fenêtre ne décide rien. */
export function ExpectedRecurringDialog({ action, onAnswered, onClose }: Props) {
  const { t } = useTranslation("recurring")
  const question = action.metadata
  const [answer, busy] = useSubmit(async (choice: Answer) => {
    if (!isExpectedOperation(question) || !(await answerExpected(question, choice))) return
    onClose()
    await onAnswered()
  })
  if (!isExpectedOperation(question)) return null
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{action.title}</DialogTitle>
          <DialogDescription>{t("expected.hint")}</DialogDescription>
        </DialogHeader>
        <ExpectedQuestion question={question} busy={busy} onAnswer={(choice) => void answer(choice)} />
      </DialogContent>
    </Dialog>
  )
}
