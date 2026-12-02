import { ChevronDown, ChevronRight } from "lucide-react"
import { useTranslation } from "react-i18next"
import { Badge } from "@/components/ui/badge"
import { formatCurrency } from "@/lib/utils"
import { formatDateFr, type ScheduleRow, type ScheduleYear } from "./types"

interface LoanScheduleMobileProps {
  /** Année, sous-totaux calculés par le backend, échéances chargées de l'année. */
  byYear: readonly (readonly [string, ScheduleYear, ScheduleRow[]])[]
  openYears: Set<string>
  onToggle: (year: string) => void
}

/**
 * Échéancier sous md : une carte par année (sous-totaux du backend) qui se déplie en échéances.
 */
export function LoanScheduleMobile({ byYear, openYears, onToggle }: LoanScheduleMobileProps) {
  const { t } = useTranslation("loans")
  return (
    <ul aria-label={t("loanView.tableauDAmortissement")} className="divide-y divide-slate-100 rounded-md border md:hidden">
      {byYear.map(([year, total, rows]) => {
        const open = openYears.has(year)
        return (
          <li key={year}>
            <button
              type="button"
              aria-expanded={open}
              onClick={() => onToggle(year)}
              className="flex min-h-11 w-full items-center justify-between gap-3 bg-slate-50 px-3 text-left text-sm font-semibold outline-none focus-visible:ring-2 focus-visible:ring-slate-400"
            >
              <span className="flex items-center gap-1">
                {open ? <ChevronDown className="h-4 w-4" aria-hidden /> : <ChevronRight className="h-4 w-4" aria-hidden />}
                {year} <span className="font-normal text-muted-foreground">({total.count})</span>
              </span>
              <span className="whitespace-nowrap tabular-nums">{formatCurrency(total.remaining)}</span>
            </button>
            <p className="flex justify-between gap-3 bg-slate-50 px-3 pb-2 text-xs text-slate-500 tabular-nums">
              <span>{t("loanView.mensualite")} {formatCurrency(total.payment)}</span>
              <span>{t("loanView.interets")} {formatCurrency(total.interest)}</span>
            </p>
            {open && (
              <ul className="divide-y divide-slate-100">
                {rows.map((row) => (
                  <li key={row.n} className="space-y-1 px-3 py-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-slate-900">{formatDateFr(row.date)}</span>
                      {row.prepayment > 0 && <Badge variant="secondary">{t("loanView.prepaymentBadge", { amount: formatCurrency(row.prepayment) })}</Badge>}
                    </div>
                    <dl className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-slate-500">
                      <dt>{t("loanView.mensualite")}</dt><dd className="text-right tabular-nums">{formatCurrency(row.payment)}</dd>
                      <dt>{t("loanView.interets")}</dt><dd className="text-right tabular-nums">{formatCurrency(row.interest)}</dd>
                      <dt>{t("loanView.capital")}</dt><dd className="text-right tabular-nums">{formatCurrency(row.principal)}</dd>
                      <dt>{t("loanView.restantDu")}</dt><dd className="text-right tabular-nums">{formatCurrency(row.remaining)}</dd>
                    </dl>
                  </li>
                ))}
              </ul>
            )}
          </li>
        )
      })}
    </ul>
  )
}
