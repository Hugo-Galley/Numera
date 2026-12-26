import { useTranslation } from "react-i18next"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { CATEGORY_ROLES, type CategoryRole } from "./types"

const NONE = "none"

interface Props {
  id: string
  /** `undefined` : pas encore choisi, le rôle sera suggéré d'après le nom à la création. */
  value: CategoryRole | null | undefined
  onChange: (value: CategoryRole | null) => void
}

/** Champ « Rôle » d'une catégorie, avec une phrase qui dit à quoi sert le rôle choisi. */
export function CategoryRoleSelect({ id, value, onChange }: Props) {
  const { t } = useTranslation("classement")
  const help = value === undefined ? t("categoryRole.helpAuto") : t(`categoryRole.help.${value ?? NONE}`)
  return (
    <div className="grid gap-2">
      <Label htmlFor={id} className="text-xs font-bold uppercase tracking-wider text-slate-500">{t("categoryRole.label")}</Label>
      <Select value={value === undefined ? "" : value ?? NONE} onValueChange={(v) => onChange(CATEGORY_ROLES.find((r) => r === v) ?? null)}>
        <SelectTrigger id={id} aria-describedby={`${id}-help`} className="bg-slate-50 border-slate-200">
          <SelectValue placeholder={t("categoryRole.auto")} />
        </SelectTrigger>
        <SelectContent>
          {([NONE, ...CATEGORY_ROLES] as const).map((r) => <SelectItem key={r} value={r}>{t(`categoryRole.names.${r}`)}</SelectItem>)}
        </SelectContent>
      </Select>
      <p id={`${id}-help`} className="text-xs text-slate-500">{help}</p>
    </div>
  )
}
