import i18n from "i18next"
import { toast } from "sonner"
import type { ApiBody, ApiResponse } from "@/lib/api/types"
import { postRecurringTransactionsDetectedAnswer } from "@/lib/api/recurring"
import { errorMessage } from "@/lib/utils"

/** Dépense récurrente repérée par le backend, pas encore confirmée. */
export type DetectedSubscription = NonNullable<ApiResponse<"/analytics/subscriptions", "get">["subscriptions"][number]["detected"]>
export type DetectedAnswer = ApiBody<"/recurring-transactions/detected/answer", "post">["answer"]

const NOTED = { subscription: "detected.yesDone", recurring: "detected.recurringDone", no: "detected.noDone" } as const

/** Envoie la réponse et l'annonce. Renvoie `false` si le serveur l'a refusée (message affiché). */
export async function answerDetected({ account_id, key }: DetectedSubscription, answer: DetectedAnswer): Promise<boolean> {
  try {
    await postRecurringTransactionsDetectedAnswer({ account_id, key, answer })
    toast.success(i18n.t(NOTED[answer], { ns: "recurring" }))
    return true
  } catch (error) {
    toast.error(errorMessage(error, i18n.t("detected.actionFailed", { ns: "recurring" })))
    return false
  }
}
