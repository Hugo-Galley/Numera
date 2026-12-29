import { useTranslation } from "react-i18next"
import { NavLink, useSearchParams } from "react-router-dom"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import { VIEWS, type SpendingTotals, type SpendingView } from "./types"

const GROUPINGS = ["categories", "marchands"] as const

interface SpendingHeaderProps {
  title: string
  description: string
  view: SpendingView
  year: number | undefined
  data: SpendingTotals | null
  show: (view: SpendingView, year: number | null) => void
}

/** Titre, bascule « Catégories / Marchands » (vue et année gardées), bascule « Par mois / Par année » et choix de l'année. */
export function SpendingHeader({ title, description, view, year, data, show }: SpendingHeaderProps) {
  const { t } = useTranslation("month")
  const [params] = useSearchParams()
  const kept = new URLSearchParams([...params].filter(([key]) => key === "vue" || key === "year")).toString()
  return (
    <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
      <div>
        <h1 className="text-2xl font-bold tracking-tight md:text-3xl">{title}</h1>
        <p className="mt-1 text-slate-500">{description}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2 md:shrink-0 md:flex-nowrap">
        <nav aria-label={t("categorySpending.by.label")} className="grid w-full grid-cols-2 rounded-xl bg-slate-100 p-1 md:w-auto">
          {GROUPINGS.map((grouping) => (
            <NavLink
              key={grouping}
              to={{ pathname: `/bilan/${grouping}`, search: kept }}
              className={({ isActive }) => cn(
                "flex min-h-10 items-center justify-center whitespace-nowrap rounded-lg px-3 text-sm font-medium transition-colors md:min-h-8",
                isActive ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900",
              )}
            >
              {t(`categorySpending.by.${grouping}`)}
            </NavLink>
          ))}
        </nav>
        <div role="group" aria-label={t("categorySpending.viewLabel")} className="grid flex-1 grid-cols-2 rounded-xl bg-slate-100 p-1 md:flex-none">
          {VIEWS.map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              onClick={() => show(v, null)}
              className={cn(
                "min-h-10 whitespace-nowrap rounded-lg px-3 text-sm font-medium transition-colors md:min-h-8",
                view === v ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900",
              )}
            >
              {t(`categorySpending.views.${v}`)}
            </button>
          ))}
        </div>
        {view === "mois" && data && year !== undefined && (
          <div className="flex flex-1 items-center justify-between rounded-xl border border-slate-200 bg-white p-1 shadow-xs md:flex-none">
            <Button variant="ghost" size="icon" className="h-10 w-10 md:h-8 md:w-8" aria-label={t("categorySpending.previousYear")}
              disabled={year <= data.years[0]} onClick={() => show(view, year - 1)}>
              <ChevronLeft className="h-5 w-5" />
            </Button>
            <span className="min-w-14 text-center text-sm font-bold tabular-nums">{year}</span>
            <Button variant="ghost" size="icon" className="h-10 w-10 md:h-8 md:w-8" aria-label={t("categorySpending.nextYear")}
              disabled={year >= data.current.year} onClick={() => show(view, year + 1)}>
              <ChevronRight className="h-5 w-5" />
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
