import { useTranslation } from "react-i18next"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"

const DIRECTIONS = ["Entree", "Sortie"] as const

/** Sens visé par une règle ; `null` = entrées et sorties. */
export type RuleDirection = (typeof DIRECTIONS)[number] | null

/** Champ « Opérations concernées » d'une règle de catégorisation (Classement et Centre d'actions). */
export function RuleDirectionSelect({ value, onChange }: { value: RuleDirection; onChange: (value: RuleDirection) => void }) {
  const { t } = useTranslation("classement")
  return (
    <div className="space-y-2">
      <p className="text-sm font-bold">{t("ruleDirection.label")}</p>
      <Select value={value ?? "both"} onValueChange={(v) => onChange(DIRECTIONS.find((d) => d === v) ?? null)}>
        <SelectTrigger aria-label={t("ruleDirection.label")}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {(["both", ...DIRECTIONS] as const).map((v) => <SelectItem key={v} value={v}>{t(`ruleDirection.${v}`)}</SelectItem>)}
        </SelectContent>
      </Select>
    </div>
  )
}
