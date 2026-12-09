import { Landmark, PiggyBank, TrendingUp, Wallet } from "lucide-react"
import { useTranslation } from "react-i18next"
import { cn } from "@/lib/utils"
import type { OnboardingFocus } from "@/providers/OnboardingProvider"

export const FOCUS_OPTIONS = [
  { value: "budget", icon: Wallet },
  { value: "investments", icon: TrendingUp },
  { value: "loans", icon: Landmark },
  { value: "savings", icon: PiggyBank },
] as const satisfies readonly { value: OnboardingFocus; icon: typeof Wallet }[]

interface Props {
  selected: readonly OnboardingFocus[]
  onToggle: (value: OnboardingFocus) => void
}

/** Étape 1 : sections à suivre (cases à cocher). */
export function FocusStep({ selected, onToggle }: Props) {
  const { t } = useTranslation("onboarding")
  return (
    <fieldset className="space-y-4">
      <legend className="text-xl font-bold text-slate-900">{t("focus.title")}</legend>
      <p className="text-sm text-slate-500">{t("focus.help")}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {FOCUS_OPTIONS.map(({ value, icon: Icon }) => {
          const checked = selected.includes(value)
          return (
            <label
              key={value}
              className={cn(
                "flex cursor-pointer items-start gap-3 rounded-xl border p-4 transition-colors",
                checked ? "border-slate-900 bg-slate-50" : "border-slate-200 hover:bg-slate-50"
              )}
            >
              <input type="checkbox" className="mt-1 h-4 w-4" checked={checked} onChange={() => onToggle(value)} />
              <Icon className="mt-0.5 h-5 w-5 shrink-0 text-slate-700" aria-hidden="true" />
              <span>
                <span className="block font-semibold text-slate-900">{t(`focus.${value}.label`)}</span>
                <span className="block text-sm text-slate-500">{t(`focus.${value}.desc`)}</span>
              </span>
            </label>
          )
        })}
      </div>
      {selected.length === 0 && <p role="alert" className="text-sm text-rose-600">{t("focus.atLeastOne")}</p>}
    </fieldset>
  )
}
