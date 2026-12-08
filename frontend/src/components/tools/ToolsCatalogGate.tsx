import { Suspense, use, type ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { Skeleton } from "@/components/ui/skeleton"
import { isToolsCatalogLoaded, loadToolsCatalog, type Language, LANGUAGES } from "@/i18n"
import { isOneOf } from "@/lib/guards"

function Loaded({ children }: { children: ReactNode }) {
  const { i18n } = useTranslation()
  const language = isOneOf(LANGUAGES, i18n.language) ? i18n.language : ("fr" satisfies Language)
  // Déjà chargé : rendu immédiat, sans suspendre ; sinon le temps de l'import dynamique du catalogue
  if (!isToolsCatalogLoaded(language)) use(loadToolsCatalog(language))
  return children
}

/** Affiche ses enfants une fois le catalogue de traduction des Outils chargé (état de chargement propre entre-temps). */
export function ToolsCatalogGate({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<Skeleton className="h-[420px] w-full rounded-xl" />}>
      <Loaded>{children}</Loaded>
    </Suspense>
  )
}
