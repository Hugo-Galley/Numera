import { useTranslation } from "react-i18next"
import { Card, CardContent } from "@/components/ui/card"
import { appLocale } from "@/i18n/locale"
import { formatCurrency } from "@/lib/utils"
import type { MerchantSpendingData } from "./types"

const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString(appLocale(), { day: "numeric", month: "short", year: "numeric" })

/** Résumé d'une recherche : ce que coûte le marchand cherché (ou tous ceux trouvés, additionnés par le backend). */
export function MerchantSummary({ data, search }: { data: MerchantSpendingData; search: string }) {
  const { t } = useTranslation("month")
  const { summary, base_currency: currency } = data
  if (!summary.first_purchase || !summary.last_purchase) return null
  const money = (value: number | null) => (value === null ? "–" : formatCurrency(value, currency))
  const figures = [
    { label: t("merchantSpending.inYear", { year: data.year }), value: money(data.total) },
    { label: t("categorySpending.average"), value: money(data.monthly_average) },
    { label: t("merchantSpending.averagePurchase"), value: money(summary.average_purchase) },
    { label: t("merchantSpending.sinceStart"), value: money(data.overall_total) },
  ]
  return (
    <Card role="region" aria-label={t("merchantSpending.summary")}>
      <CardContent className="space-y-4 p-4 md:p-5">
        <div className="flex flex-col gap-0.5 md:flex-row md:items-baseline md:justify-between">
          <h2 className="text-lg font-black text-slate-900">
            {summary.merchants === 1 ? data.items[0].merchant : t("merchantSpending.found", { count: summary.merchants, search })}
          </h2>
          <p className="text-sm text-slate-500">
            {t("merchantSpending.purchases", { count: summary.purchases, first: day(summary.first_purchase), last: day(summary.last_purchase) })}
          </p>
        </div>
        <dl className="grid grid-cols-2 gap-4 md:grid-cols-4">
          {figures.map((figure) => (
            <div key={figure.label}>
              <dt className="text-xs font-medium text-slate-500">{figure.label}</dt>
              <dd className="whitespace-nowrap text-xl font-black tabular-nums text-slate-900">{figure.value}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  )
}
