import { useTranslation } from "react-i18next"
import { Landmark } from "lucide-react"
import { Link } from "react-router-dom"
import { ErrorState } from "@/components/layout/ErrorState"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { KIND_LABELS } from "./types"
import type { TaxCtx } from "./useTax"
import { WRAPPER_GRID, WrapperRow } from "./WrapperRow"

/** Toutes les enveloppes dans une seule liste ; un compte reconnu mais pas suivi y a sa ligne. */
export function WrappersSection({ ctx }: { ctx: TaxCtx }) {
  const { t } = useTranslation("tax")
  const { applySuggestion, cards, loadingOverview, overview, overviewFailed, retryOverview, suggestions } = ctx
  if (overviewFailed) return <ErrorState message={t("useTaxData.impossibleDeChargerLesEnveloppes")} onRetry={retryOverview} />
  if (loadingOverview || !overview) return <Skeleton className="h-96 rounded-xl" />
  if (cards.length === 0 && suggestions.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center gap-3 py-10 text-center">
          <Landmark className="h-8 w-8 text-slate-400" />
          <p className="text-sm text-slate-600">{t("wrappers.empty")}</p>
          <Button asChild variant="outline" className="h-11 w-full sm:h-10 sm:w-auto"><Link to="/accounts">{t("wrappers.goToAccounts")}</Link></Button>
        </CardContent>
      </Card>
    )
  }
  return (
    <Card className="overflow-hidden">
      <CardHeader className="p-4 md:p-6">
        <CardTitle>{t("wrappers.title")}</CardTitle>
        <CardDescription>{t("wrappers.description")}</CardDescription>
      </CardHeader>
      <div className={`hidden border-y px-6 py-2.5 text-xs font-medium text-slate-500 ${WRAPPER_GRID}`} aria-hidden>
        <span>{t("wrappers.account")}</span>
        <span>{t("wrappers.used")}</span>
        <span className="text-right">{t("wrappers.room")}</span>
        <span>{t("wrappers.marker")}</span>
      </div>
      <ul className="divide-y border-t md:border-t-0">
        {cards.map((card) => <WrapperRow key={card.account_id} card={card} year={overview.year} />)}
        {suggestions.map((s) => (
          <li key={s.account_id} className="flex flex-col gap-3 px-4 py-4 text-sm sm:flex-row sm:items-center sm:justify-between md:px-6">
            <div className="min-w-0">
              <p className="wrap-break-word font-semibold text-slate-900">{s.account_name}</p>
              <p className="mt-0.5 text-xs text-slate-500">{t("wrappers.untracked")} · {t("misc.probable", { kind: KIND_LABELS[s.kind] })}</p>
            </div>
            <Button size="sm" variant="outline" className="h-10 sm:h-9" onClick={() => applySuggestion(s)}>
              {t("misc.trackAs", { kind: KIND_LABELS[s.kind] })}
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  )
}
