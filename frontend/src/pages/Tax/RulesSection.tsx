import { useTranslation } from "react-i18next"
import { ExternalLink } from "lucide-react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { formatCurrency } from "@/lib/utils"
import { formatDay, formatFraction } from "./format"
import { KIND_LABELS, type RuleFigure } from "./types"
import type { TaxCtx } from "./useTax"

type Row = { label: string; value: string; figure: RuleFigure }

/** Barème utilisé par les calculs, chaque chiffre avec sa source officielle. */
export function RulesSection({ ctx }: { ctx: TaxCtx }) {
  const { t } = useTranslation("tax")
  if (!ctx.overview) return null
  const { rules } = ctx.overview
  const byKey = new Map((rules.figures ?? []).map((figure) => [figure.key, figure]))
  const euros = (figure: RuleFigure) => formatCurrency(figure.value).replace(/[.,]00(?=\D|$)/, "")
  const rows: Row[] = []
  const add = (label: string, key: string, format: (figure: RuleFigure) => string) => {
    const figure = byKey.get(key)
    if (figure) rows.push({ label, value: format(figure), figure })
  }
  /** Deux chiffres sur une ligne ; le premier seul si le second manque. */
  const pair = (key: string, join: (first: string, second: RuleFigure) => string) => (figure: RuleFigure) => {
    const second = byKey.get(key)
    return second ? join(euros(figure), second) : euros(figure)
  }
  const withRate = (key: string) => pair(key, (ceiling, rate) => t("rules.ceilingAndRate", { ceiling, rate: formatFraction(rate.value) }))

  add(KIND_LABELS.livret_a, "livret_a_ceiling", withRate("livret_a_rate"))
  add(KIND_LABELS.ldds, "ldds_ceiling", withRate("ldds_rate"))
  add(KIND_LABELS.lep, "lep_ceiling", withRate("lep_rate"))
  add(KIND_LABELS.livret_jeune, "livret_jeune_ceiling", euros)
  add(t("rules.pea"), "pea_ceiling", euros)
  add(t("rules.per"), "per_floor", pair("per_ceiling", (floor, ceiling) => t("rules.perRange", { floor, ceiling: euros(ceiling) })))
  add(t("rules.av"), "av_allowance_single", pair("av_allowance_couple", (single, couple) => t("rules.avValue", { single, couple: euros(couple) })))
  const rate = (figure: RuleFigure) => formatFraction(figure.value)
  if (byKey.get("pfu_rate_dividends")?.value === byKey.get("pfu_rate_gains")?.value) add(t("rules.pfu"), "pfu_rate_gains", rate)
  else {
    add(t("rules.pfuDividends"), "pfu_rate_dividends", rate)
    add(t("rules.pfuGains"), "pfu_rate_gains", rate)
  }

  return (
    <Card>
      <CardHeader className="p-4 md:p-6">
        <CardTitle>{t("rules.title", { year: rules.year })}</CardTitle>
        <CardDescription>{rules.checked_at ? t("rules.checkedAt", { date: formatDay(rules.checked_at) }) : t("rules.notChecked")}</CardDescription>
      </CardHeader>
      <CardContent className="px-4 pb-4 md:px-6 md:pb-6">
        <dl className="divide-y text-sm">
          {rows.map(({ label, value, figure }) => (
            <div key={label} className="flex items-baseline justify-between gap-4 py-2.5 first:pt-0 last:pb-0">
              <dt className="text-slate-600">{label}</dt>
              <dd className="flex items-baseline gap-2 text-right font-medium tabular-nums text-slate-900" data-privacy-ignore>
                {value}
                {figure.url ? (
                  <a href={figure.url} target="_blank" rel="noreferrer" aria-label={t("rules.source", { label })} title={t("rules.source", { label })} className="self-center text-slate-400 hover:text-slate-900">
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                ) : <span className="w-3.5" title={t("rules.builtIn")} />}
              </dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  )
}
