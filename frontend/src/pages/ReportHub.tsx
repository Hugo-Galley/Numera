import { useTranslation } from "react-i18next"
import { Suspense } from "react"
import { Link, Outlet, useLocation } from "react-router-dom"
import { PageLoader } from "@/components/layout/PageLoader"
import { cn } from "@/lib/utils"

/** Onglets et sous-routes qu'ils couvrent ; le premier chemin est celui ouvert par l'onglet. */
const TABS = [
  { key: "mois", paths: ["mois"] },
  { key: "annee", paths: ["annee"] },
  { key: "depenses", paths: ["categories", "marchands"] },
  { key: "revue", paths: ["revue"] },
  { key: "comparaison", paths: ["comparaison"] },
] as const

/** Section « Bilan » : bilan du mois, bilan de l'année, dépenses (par catégorie ou par marchand), revue de fin de mois et
 * comparaison, en sous-routes pour que chaque page garde ses propres paramètres d'URL (`?year=&month=` de la revue). */
export default function ReportHub() {
  const { t } = useTranslation("month")
  const current = useLocation().pathname.split("/")[2]
  return (
    <div className="space-y-6">
      {/* Pas de titre « Bilan » au-dessus : chaque onglet a son propre titre (Bilan du mois, Bilan annuel…) */}
      <nav aria-label={t("reportHub.label")} className="flex overflow-x-auto scrollbar-none rounded-xl bg-slate-100 p-1 md:inline-flex">
        {TABS.map(({ key, paths }) => {
          const active = paths.some((path) => path === current)
          return (
            <Link
              key={key}
              to={`/bilan/${paths[0]}`}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex min-h-10 flex-auto items-center justify-center whitespace-nowrap rounded-lg px-1.5 text-xs font-medium transition-colors sm:text-sm md:min-h-0 md:rounded-md md:px-4 md:py-1.5",
                active ? "bg-white text-slate-900 shadow-xs" : "text-slate-600 hover:text-slate-900"
              )}
            >
              {t(`reportHub.${key}`)}
            </Link>
          )
        })}
      </nav>
      <Suspense fallback={<PageLoader />}>
        <Outlet />
      </Suspense>
    </div>
  )
}
