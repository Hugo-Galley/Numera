import { useEffect, useState, type ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { Skeleton } from "@/components/ui/skeleton"
import { isToolsCatalogLoaded, LANGUAGES, loadToolsCatalog } from "@/i18n"
import { isOneOf } from "@/lib/guards"

/** Affiche ses enfants une fois le catalogue de traduction des Outils chargé (squelette entre-temps). */
export function ToolsCatalogGate({ children }: { children: ReactNode }) {
  const { i18n } = useTranslation()
  const language = isOneOf(LANGUAGES, i18n.language) ? i18n.language : "fr"
  const [loadedFor, setLoadedFor] = useState<string | null>(null)
  const ready = isToolsCatalogLoaded(language) || loadedFor === language

  useEffect(() => {
    if (isToolsCatalogLoaded(language)) return
    let cancelled = false
    loadToolsCatalog(language)
      .then(() => {
        if (!cancelled) setLoadedFor(language)
      })
      .catch(() => {
        if (!cancelled) setLoadedFor(language) // catalogue indisponible : le français de repli s'affiche
      })
    return () => {
      cancelled = true
    }
  }, [language])

  return ready ? children : <Skeleton className="h-[26.25rem] w-full rounded-xl" />
}
