import { ChevronDown, Landmark } from "lucide-react"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { ExpectedOperationLine, formatDay } from "@/components/recurring/ExpectedOperationLine"
import { ExpectedQuestion } from "@/components/recurring/ExpectedQuestion"
import { ErrorState } from "@/components/layout/ErrorState"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { formatCurrency } from "@/lib/utils"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

/** Récurrences suivies par la banque : questions, échéances non reçues, opérations reconnues. Absente s'il n'y a rien. */
export function ExpectedCard({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { answerQuestion, dismissMissing, expected, expectedBusy, expectedFailed, retryExpected } = ctx
  if (expectedFailed) return <ErrorState message={t("expected.loadFailed")} onRetry={retryExpected} />
  if (!expected) return null
  const { questions, missing, recognized } = expected
  const toConfirm = questions.length > 0 || missing.length > 0
  if (!toConfirm && recognized.length === 0) return null
  return (
    <section aria-labelledby="expected-title">
      <Card className="border-slate-100 shadow-xs">
        <CardHeader className="pb-3">
          <h2 id="expected-title" className="flex items-center gap-2 text-lg font-semibold tracking-tight text-slate-900">
            <Landmark className="h-5 w-5 text-slate-400" />
            {toConfirm ? t("expected.toConfirm") : t("expected.recognizedTitle")}
          </h2>
          {(questions.length > 0 || !toConfirm) && (
            <p className="text-sm text-slate-500">{toConfirm ? t("expected.hint") : t("expected.nothingToDo")}</p>
          )}
        </CardHeader>
        <CardContent className="space-y-5">
          {questions.length > 0 && (
            <ul aria-label={t("expected.questions")} className="divide-y divide-slate-100">
              {questions.map((question) => (
                <li key={`${question.recurring_id}-${question.transaction_id}`} className="py-4 first:pt-0 last:pb-0">
                  <ExpectedQuestion question={question} busy={expectedBusy} onAnswer={(answer) => void answerQuestion(question, answer)} />
                </li>
              ))}
            </ul>
          )}
          {missing.length > 0 && (
            <div className="space-y-2">
              <h3 className="text-sm font-semibold text-slate-700">{t("expected.missing")}</h3>
              <ul aria-label={t("expected.missing")} className="space-y-2">
                {missing.map((item) => (
                  <li key={item.action_id} className="flex items-center gap-3 rounded-xl bg-amber-50 p-3">
                    <div className="min-w-0 flex-1">
                      <p className="wrap-break-word text-sm font-semibold text-slate-900">{item.recurring_name}</p>
                      <p className="text-xs text-slate-600">{t("expected.missingLine", { date: formatDay(item.due_date) })}</p>
                    </div>
                    <p className="whitespace-nowrap text-sm font-semibold tabular-nums text-slate-900">{formatCurrency(item.expected_amount, item.currency)}</p>
                    <Button variant="outline" size="sm" className="h-10 bg-white md:h-8" disabled={expectedBusy}
                      aria-label={t("expected.dismissNamed", { name: item.recurring_name })} onClick={() => void dismissMissing(item.action_id)}>
                      {t("expected.dismiss")}
                    </Button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {recognized.length > 0 && <RecognizedOperations ctx={ctx} recognized={recognized} />}
        </CardContent>
      </Card>
    </section>
  )
}

type Recognized = NonNullable<RecurringTransactionsCtx["expected"]>["recognized"]

/** Partie repliée : ce qui a été rattaché tout seul, avec de quoi corriger une erreur. */
function RecognizedOperations({ ctx, recognized }: { ctx: RecurringTransactionsCtx; recognized: Recognized }) {
  const { t } = useTranslation("recurring")
  const [open, setOpen] = useState(false)
  const label = t("expected.recognized", { count: recognized.length })
  return (
    <div>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        className="flex min-h-11 w-full items-center justify-between gap-2 rounded-md text-left text-sm font-medium text-slate-600 hover:text-slate-900 md:min-h-9">
        {label}
        <ChevronDown className={`h-4 w-4 shrink-0 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && (
        <ul aria-label={label} className="mt-2 divide-y divide-slate-100">
          {recognized.map((operation) => (
            <li key={operation.transaction_id} className="space-y-1 py-3 last:pb-0">
              <ExpectedOperationLine operation={operation} />
              <Button variant="ghost" size="sm" className="-ml-3 h-10 text-slate-500 md:h-8" disabled={ctx.expectedBusy}
                aria-label={t("expected.notItNamed", { name: operation.recurring_name })} onClick={() => void ctx.detachOperation(operation)}>
                {t("expected.notIt")}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
