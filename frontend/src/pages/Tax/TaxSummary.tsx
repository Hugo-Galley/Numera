import { useTranslation } from "react-i18next"
import { CalendarClock, Landmark, PiggyBank } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { RichText } from "@/components/ui/rich-text"
import { formatCurrency } from "@/lib/utils"
import { formatDay } from "./format"
import { Money } from "./Money"
import type { TaxCtx } from "./useTax"

const VALUE = "text-2xl font-bold tabular-nums 2xl:text-3xl"

/** Les trois réponses utiles de l'année : l'impôt à prévoir, ce qui reste à déduire, la prochaine échéance. */
export function TaxSummary({ ctx }: { ctx: TaxCtx }) {
  const { t } = useTranslation("tax")
  const { overview, currentReport } = ctx
  if (!overview || overview.wrappers.length === 0) return null
  const per = overview.wrappers.find((card) => card.kind === "per")
  const next = overview.next_key_date
  const hasCto = (currentReport?.accounts.length ?? 0) > 0
  return (
    <div className="grid gap-3 md:grid-cols-3 md:gap-4">
      <Card className="theme-island border-slate-800 bg-slate-900 text-white shadow-md">
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <CardTitle className="text-sm font-medium text-slate-300">{t("summary.estimatedTax", { year: overview.year })}</CardTitle>
          <Landmark className="h-4 w-4 shrink-0 text-slate-400" />
        </CardHeader>
        <CardContent>
          <div className={VALUE}>{currentReport && hasCto ? <Money value={currentReport.estimated_pfu_eur} /> : "—"}</div>
          <p className="mt-1 text-xs text-slate-400">{t(currentReport && !hasCto ? "summary.noCto" : "summary.estimatedTaxHint")}</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <CardTitle className="text-sm font-medium">{t("summary.perRoom")}</CardTitle>
          <PiggyBank className="h-4 w-4 shrink-0 text-slate-400" />
        </CardHeader>
        <CardContent>
          <div className={VALUE}>{per ? <Money value={per.remaining ?? 0} /> : "—"}</div>
          <p className="mt-1 text-xs text-muted-foreground">
            {!per ? t("summary.noPer") : per.estimated_tax_saving ? (
              <RichText
                text={t("summary.perSaving", { year: overview.year, amount: formatCurrency(per.estimated_tax_saving) })}
                components={{ amount: <span className="whitespace-nowrap" /> }}
              />
            ) : t("summary.perHint", { year: overview.year })}
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          <CardTitle className="text-sm font-medium">{t("summary.keyDate")}</CardTitle>
          <CalendarClock className="h-4 w-4 shrink-0 text-slate-400" />
        </CardHeader>
        <CardContent>
          <div className={VALUE}>{next ? formatDay(next.date) : "—"}</div>
          <p className="mt-1 text-xs text-muted-foreground">
            {next ? t(`summary.${next.event}`, { account: next.account_name }) : t("summary.noKeyDate")}
          </p>
        </CardContent>
      </Card>
    </div>
  )
}
