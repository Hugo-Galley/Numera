import type { ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { CalendarClock, Landmark, PiggyBank, type LucideIcon } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { RichText } from "@/components/ui/rich-text"
import { cn, formatCurrency } from "@/lib/utils"
import { formatDay } from "./format"
import { Money } from "./Money"
import type { TaxCtx } from "./useTax"

type StatProps = { title: string; icon: LucideIcon; value: ReactNode; hint: ReactNode; dark?: boolean }

function Stat({ title, icon: Icon, value, hint, dark = false }: StatProps) {
  return (
    <Card className={cn(dark && "theme-island border-slate-800 bg-slate-900 text-white shadow-md")}>
      <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
        <CardTitle className={cn("text-sm font-medium", dark && "text-slate-300")}>{title}</CardTitle>
        <Icon className="h-4 w-4 shrink-0 text-slate-400" />
      </CardHeader>
      <CardContent>
        <div className="text-2xl font-bold tabular-nums 2xl:text-3xl">{value}</div>
        <p className={cn("mt-1 text-xs", dark ? "text-slate-400" : "text-muted-foreground")}>{hint}</p>
      </CardContent>
    </Card>
  )
}

/** Les trois réponses utiles de l'année : l'impôt à prévoir, ce qui reste à déduire, la prochaine échéance. */
export function TaxSummary({ ctx }: { ctx: TaxCtx }) {
  const { t } = useTranslation("tax")
  const { overview, currentReport } = ctx
  if (!overview || overview.wrappers.length === 0) return null
  const { year, next_key_date: next } = overview
  const per = overview.wrappers.find((card) => card.kind === "per")
  const hasCto = (currentReport?.accounts.length ?? 0) > 0
  return (
    <div className="grid gap-3 md:grid-cols-3 md:gap-4">
      <Stat
        dark
        title={t("summary.estimatedTax", { year })}
        icon={Landmark}
        value={currentReport && hasCto ? <Money value={currentReport.estimated_pfu_eur} /> : "—"}
        hint={t(currentReport && !hasCto ? "summary.noCto" : "summary.estimatedTaxHint")}
      />
      <Stat
        title={t("summary.perRoom")}
        icon={PiggyBank}
        value={per ? <Money value={per.remaining ?? 0} /> : "—"}
        hint={!per ? t("summary.noPer") : per.estimated_tax_saving ? (
          <RichText
            text={t("summary.perSaving", { year, amount: formatCurrency(per.estimated_tax_saving) })}
            components={{ amount: <span className="whitespace-nowrap" /> }}
          />
        ) : t("summary.perHint", { year })}
      />
      <Stat
        title={t("summary.keyDate")}
        icon={CalendarClock}
        value={next ? formatDay(next.date) : "—"}
        hint={next ? t(`summary.${next.event}`, { account: next.account_name }) : t("summary.noKeyDate")}
      />
    </div>
  )
}
