import i18n from "i18next"
import { toast } from "sonner"
import type { ApiResponse } from "@/lib/api/types"
import { postRecurringTransactionsExpectedAnswer } from "@/lib/api/recurring"
import { errorMessage } from "@/lib/utils"

/** Récurrences d'un compte relié à une banque : reconnues dans les opérations reçues, jamais générées. */
export type ExpectedRecurring = ApiResponse<"/recurring-transactions/expected", "get">
export type ExpectedOperation = ExpectedRecurring["questions"][number]

export type Answer = "yes" | "yesNewAmount" | "no"

const NOTED = { yes: "expected.accepted", yesNewAmount: "expected.amountUpdated", no: "expected.refused" } as const

/** Envoie la réponse et l'annonce. Renvoie l'état à jour, ou `null` si le serveur l'a refusée (message affiché). */
export async function answerExpected(question: ExpectedOperation, answer: Answer): Promise<ExpectedRecurring | null> {
  try {
    const updated = await postRecurringTransactionsExpectedAnswer(question.recurring_id, {
      transaction_id: question.transaction_id,
      accepted: answer !== "no",
      update_amount: answer === "yesNewAmount",
    })
    toast.success(i18n.t(NOTED[answer], { ns: "recurring" }))
    return updated
  } catch (error) {
    toast.error(errorMessage(error, i18n.t("expected.actionFailed", { ns: "recurring" })))
    return null
  }
}
