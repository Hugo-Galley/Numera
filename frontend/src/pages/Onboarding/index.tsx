import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { toast } from "sonner"
import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { useOnboardingCatalog } from "@/i18n/onboardingCatalog"
import { useSubmit } from "@/hooks/useSubmit"
import { postOnboardingCategories } from "@/lib/api/settings"
import { errorMessage } from "@/lib/utils"
import { PageLoader } from "@/components/layout/PageLoader"
import { type OnboardingFocus, type OnboardingState, useOnboarding } from "@/providers/OnboardingProvider"
import { AccountStep } from "./AccountStep"
import { CategoriesStep } from "./CategoriesStep"
import { DoneStep } from "./DoneStep"
import { FocusStep } from "./FocusStep"

type StepId = "focus" | "categories" | "account" | "done"

/** Assistant de premier lancement ; rejouable depuis Paramètres → Général. L'état (terminé / passé) est enregistré côté serveur. */
export default function Onboarding() {
  const { state } = useOnboarding()
  const catalogReady = useOnboardingCatalog()
  // Les choix partent de l'état enregistré : on attend qu'il soit lu, et que les textes soient chargés
  return state && catalogReady ? <OnboardingWizard state={state} /> : <PageLoader />
}

function OnboardingWizard({ state }: { state: OnboardingState }) {
  const { t } = useTranslation("onboarding")
  const navigate = useNavigate()
  const { update } = useOnboarding()
  const [focus, setFocus] = useState<readonly OnboardingFocus[]>(state.focus)
  const [stepIndex, setStepIndex] = useState(0)
  const [preset, setPreset] = useState<"essentiel" | "detaille" | "minimal">("essentiel")
  const [created, setCreated] = useState<string[]>([])

  const steps: StepId[] = focus.includes("budget") ? ["focus", "categories", "account", "done"] : ["focus", "account", "done"]
  const step = steps[Math.min(stepIndex, steps.length - 1)]
  const presets = state.category_presets

  const toggle = (value: OnboardingFocus) =>
    setFocus((current) => (current.includes(value) ? current.filter((f) => f !== value) : [...current, value]))

  const fail = (error: unknown) => toast.error(errorMessage(error, t("error.save")))

  const [next, nextBusy] = useSubmit(async () => {
    try {
      if (step === "focus") await update({ focus: [...focus] })
      if (step === "categories") {
        const { created: count } = await postOnboardingCategories({ preset })
        toast.success(count > 0 ? t("categories.applied", { count }) : t("categories.appliedNone"))
      }
      setStepIndex((i) => i + 1)
    } catch (error) {
      fail(error)
    }
  })

  const [leave, leaveBusy] = useSubmit(async (status: "done" | "skipped") => {
    try {
      await update({ status })
      navigate("/", { replace: true })
    } catch (error) {
      fail(error)
    }
  })

  const last = step === "done"
  return (
    <div className="mx-auto max-w-2xl space-y-6 p-4 pb-10 md:p-8">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold tracking-tight text-slate-900">{t("title")}</h1>
          <p className="mt-1 text-slate-500">{t("subtitle")}</p>
        </div>
        <Button variant="ghost" size="sm" disabled={leaveBusy} onClick={() => void leave("skipped")}>{t("skip")}</Button>
      </div>
      <p className="text-sm font-medium text-slate-500" aria-live="polite">
        {t("stepOf", { current: stepIndex + 1, total: steps.length })} · {t(`steps.${step}`)}
      </p>
      <Card>
        <CardContent className="space-y-6 pt-6">
          {step === "focus" && <FocusStep selected={focus} onToggle={toggle} />}
          {step === "categories" && <CategoriesStep presets={presets} selected={preset} onSelect={setPreset} />}
          {step === "account" && <AccountStep focus={focus} created={created} onCreated={(name) => setCreated((list) => [...list, name])} />}
          {step === "done" && <DoneStep focus={focus} hasAccount={created.length > 0 || state.has_accounts === true} />}
          <div className="flex justify-between gap-2">
            <Button variant="outline" disabled={stepIndex === 0} onClick={() => setStepIndex((i) => i - 1)}>{t("back")}</Button>
            {last ? (
              <Button disabled={leaveBusy} onClick={() => void leave("done")}>{t("done.finish")}</Button>
            ) : (
              <Button disabled={nextBusy || (step === "focus" && focus.length === 0)} onClick={() => void next()}>
                {step === "categories" ? t("categories.apply") : t("next")}
              </Button>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
