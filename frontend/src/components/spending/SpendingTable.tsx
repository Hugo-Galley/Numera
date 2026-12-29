import { useTranslation } from "react-i18next"
import { IconComponent } from "@/components/dashboard/IconComponent"
import { cn, formatCurrency } from "@/lib/utils"
import { valuesOf, WHOLE, type SpendingViewProps } from "./types"

const STICKY = "sticky left-0 z-10 bg-white"

/** Fond d'autant plus soutenu que le montant est proche du plus élevé de la ligne. */
const shade = (value: number, max: number) => ({ backgroundColor: `rgb(244 63 94 / ${((value / max) * 0.2).toFixed(3)})` })

/** Total ou moyenne : à l'euro, au centime dans l'infobulle ; « – » sans mois terminé. */
function Figure({ value, currency, className }: { value: number | null; currency: string; className?: string }) {
  return (
    <td className={cn("whitespace-nowrap px-2 text-right", className)} title={value === null ? undefined : formatCurrency(value, currency)}>
      {value === null ? "–" : formatCurrency(value, currency, WHOLE)}
    </td>
  )
}

/** Grille catégories ou marchands × mois (ou années), à partir de la tablette ; sur mobile : `SpendingList`. */
export function SpendingTable({ data, rows, columns, view, rowLabel, onSelect, onOpen }: SpendingViewProps) {
  const { t } = useTranslation("month")
  const currency = data.base_currency
  const monthly = view === "mois"
  const totals = monthly ? data.month_totals : data.year_totals
  const averageHint = t("categorySpending.averageHint", { count: data.average_months })

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-0 text-sm tabular-nums">
        <thead>
          <tr className="text-xs text-slate-500 [&>th]:border-b [&>th]:border-slate-200 [&>th]:px-1.5 [&>th]:py-2.5 [&>th]:font-medium">
            <th scope="col" className={cn(STICKY, "text-left")}>{rowLabel}</th>
            <th scope="col" className="text-right">{t("categorySpending.total")}</th>
            {monthly && <th scope="col" className="whitespace-nowrap text-right" title={averageHint}>{t("categorySpending.average")}</th>}
            {columns.map((c) => (
              <th key={c.index} scope="col" className={cn("text-right", c.current && "text-slate-900")}>{c.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const values = valuesOf(row, view)
            const max = Math.max(...values.map((v) => v ?? 0), 1)
            return (
              <tr key={row.key} className="[&>*]:border-b [&>*]:border-slate-100">
                <th scope="row" className={cn(STICKY, "px-2 py-2 text-left font-medium text-slate-800")}>
                  <span className="flex max-w-36 items-center gap-2">
                    <span style={{ color: row.color ?? undefined }} className="shrink-0 text-slate-400">
                      <IconComponent name={row.icon} className="h-4 w-4" />
                    </span>
                    {onOpen ? (
                      <button type="button" onClick={() => onOpen(row)} title={row.name} className="truncate underline-offset-2 hover:underline">{row.name}</button>
                    ) : (
                      <span className="truncate" title={row.name}>{row.name}</span>
                    )}
                  </span>
                </th>
                <Figure value={monthly ? row.total : row.overall} currency={currency} className="font-bold text-slate-900" />
                {monthly && <Figure value={row.monthly_average} currency={currency} className="text-slate-500" />}
                {columns.map((c) => {
                  const value = values[c.index]
                  return (
                    <td key={c.index} className="p-0.5 text-right">
                      {value ? (
                        <button
                          type="button"
                          onClick={() => onSelect(row, c)}
                          title={formatCurrency(value, currency)}
                          aria-label={`${row.name}, ${c.fullLabel} : ${formatCurrency(value, currency)}`}
                          style={shade(value, max)}
                          className="w-full whitespace-nowrap rounded-md px-1 py-1.5 text-right text-slate-700 hover:ring-1 hover:ring-slate-300"
                        >
                          {formatCurrency(value, currency, WHOLE)}
                        </button>
                      ) : (
                        <span className="px-1.5 text-slate-300">{value === 0 ? "–" : ""}</span>
                      )}
                    </td>
                  )
                })}
              </tr>
            )
          })}
        </tbody>
        <tfoot>
          <tr className="font-bold text-slate-900 [&>*]:px-1.5 [&>*]:py-3">
            <th scope="row" className={cn(STICKY, "text-left")}>{t("categorySpending.total")}</th>
            <Figure value={monthly ? data.total : data.overall_total} currency={currency} />
            {monthly && <Figure value={data.monthly_average} currency={currency} />}
            {columns.map((c) => (
              <td key={c.index} className="whitespace-nowrap text-right">
                {totals[c.index] === null ? "" : formatCurrency(totals[c.index], currency, WHOLE)}
              </td>
            ))}
          </tr>
        </tfoot>
      </table>
    </div>
  )
}
