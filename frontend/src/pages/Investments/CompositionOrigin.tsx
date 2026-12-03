import { useTranslation } from "react-i18next"
import { appLocale } from "@/i18n/locale"
import { formatRate } from "@/lib/utils"
import { COMPOSITION_SOURCES, type EtfCompositionInfo } from "@/types/diversity"
import { isOneOf } from "@/lib/guards"

/** Source et date de la composition utilisée, exposition d'un synthétique, part du fonds décrite. */
export function CompositionOrigin({ composition: c }: { composition: EtfCompositionInfo }) {
  const { t } = useTranslation("investments")
  const synthetic = c.replication === "synthetic"
  // Indice inconnu : sans saisie manuelle, il n'y a aucune répartition à montrer
  const unavailable = synthetic && !c.exposure_profile_id && Object.keys(c.sources).length === 0
  // Source inconnue (nouvel émetteur côté backend) : son code brut plutôt qu'une clé de traduction absente
  const sourceName = (p: string) => (isOneOf(COMPOSITION_SOURCES, p) ? t(`misc.sources.${p}`) : p)
  return (
    <div className="mt-0.5 space-y-0.5 text-xs text-slate-500 wrap-break-word">
      {c.provider && c.composition_as_of && (
        <p>
          {t("compositionOrigin.asOf", {
            provider: sourceName(c.provider),
            // Date seule, sans heure : lue en heure locale pour ne pas reculer d'un jour
            date: new Date(`${c.composition_as_of}T00:00:00`).toLocaleDateString(appLocale()),
          })}
        </p>
      )}
      {/* Source sans date publiée (Yahoo, page justETF non datée) : la date de lecture n'est pas celle de la composition */}
      {c.provider && !c.composition_as_of && (
        <p>{t("compositionOrigin.source", { provider: sourceName(c.provider) })}</p>
      )}
      {synthetic && c.exposure_profile_name && (
        <p>{t("compositionOrigin.syntheticVia", { index: c.index_name, reference: c.exposure_profile_name })}</p>
      )}
      {unavailable && <p className="text-amber-700">{t("compositionOrigin.syntheticUnknown")}</p>}
      {!!c.coverage_pct && (
        <p>
          {c.lines_count
            ? t("compositionOrigin.lines", { count: c.lines_count, lines: c.lines_count.toLocaleString(appLocale()), pct: formatRate(c.coverage_pct, 0) })
            : t("compositionOrigin.topTen", { pct: formatRate(c.coverage_pct, 0) })}
        </p>
      )}
    </div>
  )
}
