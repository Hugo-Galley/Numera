import { useTranslation } from "react-i18next"
import { Suspense } from "react"
import { NavLink, Outlet } from "react-router-dom"
import { PageLoader } from "@/components/layout/PageLoader"
import { cn } from "@/lib/utils"

const TABS = ["bilan", "categories", "marchands", "revue", "comparaison"] as const

/** Espace « Mois » : bilan, dépenses par catégorie et par marchand, revue de fin de mois et comparaison, en sous-routes pour que chaque page
 * garde ses propres paramètres d'URL (`?year=&month=` de la revue). */
export default function MonthHub() {
  const { t } = useTranslation("month")
  return (
    <div className="space-y-6">
      {/* Pas de titre « Mois » au-dessus : chaque onglet a son propre titre (Bilan du mois, Revue de mois…) */}
      <nav aria-label={t("monthHub.label")} className="flex overflow-x-auto scrollbar-none rounded-xl bg-slate-100 p-1 md:inline-flex">
        {TABS.map((tab) => (
          <NavLink
            key={tab}
            to={tab}
            className={({ isActive }) =>
              cn(
                "flex min-h-10 flex-auto items-center justify-center whitespace-nowrap rounded-lg px-1.5 text-xs font-medium transition-colors sm:text-sm md:min-h-0 md:rounded-md md:px-4 md:py-1.5",
                isActive ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
              )
            }
          >
            {t(`monthHub.${tab}`)}
          </NavLink>
        ))}
      </nav>
      <Suspense fallback={<PageLoader />}>
        <Outlet />
      </Suspense>
    </div>
  )
}
