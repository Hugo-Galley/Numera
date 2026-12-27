import i18n from "i18next"
import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import { answerExpected, type Answer, type ExpectedOperation, type ExpectedRecurring } from "@/components/recurring/expected"
import { useSubmit } from "@/hooks/useSubmit"
import { postAnalyticsActionsDismiss } from "@/lib/api/analytics"
import { getBankingLinks } from "@/lib/api/banking"
import { deleteRecurringTransactionsExpectedById, getRecurringTransactionsExpected } from "@/lib/api/recurring"
import { resetApiCache } from "@/lib/apiCache"
import { logger } from "@/lib/logger"
import { errorMessage } from "@/lib/utils"
import { useConfirm } from "@/providers/ConfirmProvider"

/** Ce que la banque a reçu face aux récurrences suivies : lu à part de la liste, qui reste utilisable en cas d'échec. */
export function useExpectedData() {
  const [expected, setExpected] = useState<ExpectedRecurring | null>(null)
  const [expectedFailed, setExpectedFailed] = useState(false)
  /** Change à chaque réponse : le calendrier et le salaire, s'ils sont ouverts, se relisent. */
  const [expectedVersion, setExpectedVersion] = useState(0)
  // Une lecture partie avant une réponse ne doit pas faire revenir la question
  const lastRead = useRef(0)

  const loadExpected = async () => {
    const read = ++lastRead.current
    try {
      const result = await getRecurringTransactionsExpected()
      if (read !== lastRead.current) return
      setExpected(result)
      setExpectedFailed(false)
    } catch {
      if (read === lastRead.current) setExpectedFailed(true)
    }
  }

  const retryExpected = () => {
    resetApiCache()
    void loadExpected()
  }

  /** État renvoyé par une écriture. */
  const applyExpected = (updated: ExpectedRecurring) => {
    lastRead.current += 1
    setExpected(updated)
    setExpectedFailed(false)
    setExpectedVersion((version) => version + 1)
  }

  return { expected, expectedFailed, expectedVersion, loadExpected, retryExpected, applyExpected }
}

/** Comptes reliés à une banque : leurs récurrences ne sont pas générées. Lecture en échec : aucun, l'affichage reste l'habituel. */
export function useLinkedAccounts() {
  const [linkedAccountIds, setLinkedAccountIds] = useState<number[]>([])
  useEffect(() => {
    let current = true
    getBankingLinks()
      .then((links) => { if (current) setLinkedAccountIds(links.map((link) => link.account_id)) })
      .catch((error: unknown) => logger.error("Error loading bank links:", error))
    return () => { current = false }
  }, [])
  return { linkedAccountIds }
}

/** Réponses aux questions, échéances écartées, opérations détachées ; `reload` relit la page (montants, dernière date). */
export function useExpectedActions({ applyExpected, loadExpected }: ReturnType<typeof useExpectedData>, reload: () => Promise<void>) {
  const confirm = useConfirm()
  const failed = (error: unknown) => toast.error(errorMessage(error, i18n.t("expected.actionFailed", { ns: "recurring" })))

  const [answerQuestion, answering] = useSubmit(async (question: ExpectedOperation, answer: Answer) => {
    const updated = await answerExpected(question, answer)
    if (updated) applyExpected(updated)
    await reload()
  })

  const [dismissMissing, dismissing] = useSubmit(async (actionId: string) => {
    try {
      await postAnalyticsActionsDismiss({ id: actionId })
      toast.success(i18n.t("expected.dismissed", { ns: "recurring" }))
      await loadExpected()
    } catch (error) {
      failed(error)
    }
  })

  const [detachOperation, detaching] = useSubmit(async (operation: ExpectedOperation) => {
    const confirmed = await confirm(i18n.t("expected.detachConfirm", { ns: "recurring", label: operation.label, name: operation.recurring_name }), {
      title: i18n.t("expected.detachTitle", { ns: "recurring" }),
      confirmLabel: i18n.t("expected.detach", { ns: "recurring" }),
      cancelLabel: i18n.t("expected.cancel", { ns: "recurring" }),
      destructive: false,
    })
    if (!confirmed) return
    try {
      applyExpected(await deleteRecurringTransactionsExpectedById(operation.transaction_id))
      toast.success(i18n.t("expected.detached", { ns: "recurring" }))
      await reload()
    } catch (error) {
      failed(error)
    }
  })

  return { answerQuestion, dismissMissing, detachOperation, expectedBusy: answering || dismissing || detaching }
}
