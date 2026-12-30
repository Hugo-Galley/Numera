import { appLocale } from "@/i18n/locale"
import { formatRate } from "@/lib/utils"

/** Date calendaire de l'API (« 2030-06-01 »), lue à midi pour ne jamais changer de jour. */
export function formatDay(day: string): string {
  const text = new Date(`${day}T12:00:00`).toLocaleDateString(appLocale(), { day: "numeric", month: "long", year: "numeric" })
  return appLocale().startsWith("fr") ? text.replace(/^1 /, "1er ") : text
}

/** Fraction (0,017) en pourcentage lisible (« 1,7 % »). */
export const formatFraction = (fraction: number) => formatRate(fraction * 100, 1)
