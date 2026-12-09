import { useTranslation } from "react-i18next"
import { cn } from "@/lib/utils"
import type { OnboardingState } from "@/providers/OnboardingProvider"

type Preset = OnboardingState["category_presets"][number]

interface Props {
  presets: readonly Preset[]
  selected: Preset["id"]
  onSelect: (id: Preset["id"]) => void
}

/** Étape 2 : jeu de catégories de départ (ajout seulement, jamais de suppression). */
export function CategoriesStep({ presets, selected, onSelect }: Props) {
  const { t } = useTranslation("onboarding")
  return (
    <fieldset className="space-y-4">
      <legend className="text-xl font-bold text-slate-900">{t("categories.title")}</legend>
      <p className="text-sm text-slate-500">{t("categories.help")}</p>
      <div className="grid gap-3">
        {presets.map((preset) => (
          <label
            key={preset.id}
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-xl border p-4 transition-colors",
              selected === preset.id ? "border-slate-900 bg-slate-50" : "border-slate-200 hover:bg-slate-50"
            )}
          >
            <input type="radio" name="category-preset" className="mt-1 h-4 w-4" checked={selected === preset.id} onChange={() => onSelect(preset.id)} />
            <span>
              <span className="block font-semibold text-slate-900">
                {t(`categories.${preset.id}.label`)} <span className="text-sm font-normal text-slate-500">· {t("categories.count", { count: preset.count })}</span>
              </span>
              <span className="block text-sm text-slate-500">{t(`categories.${preset.id}.desc`)}</span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
