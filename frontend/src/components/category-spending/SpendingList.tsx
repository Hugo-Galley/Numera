import { useState } from "react"
import { useTranslation } from "react-i18next"
import { ChevronDown } from "lucide-react"
import { IconComponent } from "@/components/dashboard/IconComponent"
import { cn, formatCurrency, formatRate } from "@/lib/utils"
import { valuesOf, type SpendingRow, type SpendingViewProps } from "./types"

/** Mobile : une ligne par catégorie (total, moyenne) ; la toucher déplie ses mois ou ses années. */
export function SpendingList({ data, rows, columns, view, onSelect }: SpendingViewProps) {
  const { t } = useTranslation("month")
  const [open, setOpen] = useState<number | "none" | null>(null)
  const currency = data.base_currency
  const keyOf = (row: SpendingRow) => row.category.id ?? "none"

  return (
    <ul className="divide-y divide-slate-100">
      {rows.map((row) => {
        const key = keyOf(row)
        const values = valuesOf(row, view)
        const max = Math.max(...values.map((v) => v ?? 0), 1)
        return (
          <li key={key}>
            <button
              type="button"
              aria-expanded={open === key}
              onClick={() => setOpen(open === key ? null : key)}
              className="flex min-h-14 w-full items-center gap-3 py-2.5 text-left"
            >
              <span style={{ color: row.category.color ?? undefined }} className="shrink-0 text-slate-400">
                <IconComponent name={row.category.icon} className="h-5 w-5" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-semibold text-slate-800">{row.category.name}</span>
                <span className="block text-xs text-slate-500">
                  {view === "annees"
                    ? data.year
                    : row.monthly_average === null
                    ? formatRate(row.percentage, 0)
                    : t("categorySpending.perMonth", { amount: formatCurrency(row.monthly_average, currency) })}
                </span>
              </span>
              <span className="whitespace-nowrap text-sm font-black tabular-nums text-slate-900">{formatCurrency(row.total, currency)}</span>
              <ChevronDown className={cn("h-4 w-4 shrink-0 text-slate-400 transition-transform", open === key && "rotate-180")} />
            </button>
            {open === key && (
              <ul className="space-y-0.5 pb-3 pl-8">
                {columns.map((c) => {
                  const value = values[c.index]
                  if (value === null) return null
                  return (
                    <li key={c.index}>
                      <button
                        type="button"
                        disabled={!value}
                        onClick={() => onSelect(row, c)}
                        className="flex min-h-10 w-full items-center gap-3 text-sm tabular-nums text-slate-700 disabled:text-slate-400"
                      >
                        <span className="w-20 shrink-0 text-left">{c.label}</span>
                        <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-100">
                          <span className="block h-full rounded-full bg-rose-400" style={{ width: `${(value / max) * 100}%` }} />
                        </span>
                        <span className="w-24 shrink-0 whitespace-nowrap text-right font-medium">{formatCurrency(value, currency)}</span>
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </li>
        )
      })}
      {view === "annees" && columns.map((c) => (
        <li key={c.index} className="flex justify-between py-2.5 text-sm font-bold tabular-nums text-slate-900">
          <span>{t("categorySpending.totalOf", { year: c.label })}</span>
          <span>{formatCurrency(data.year_totals[c.index], currency)}</span>
        </li>
      ))}
    </ul>
  )
}
