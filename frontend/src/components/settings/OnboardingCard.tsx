import { useTranslation } from "react-i18next"
import { useNavigate } from "react-router-dom"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { useOnboardingCatalog } from "@/i18n/onboardingCatalog"
import { useOnboarding } from "@/providers/OnboardingProvider"

/** Paramètres → Général : état de l'onboarding et rejeu de l'assistant. */
export function OnboardingCard() {
  const { t } = useTranslation("onboarding")
  const navigate = useNavigate()
  const { state, focus } = useOnboarding()
  const catalogReady = useOnboardingCatalog()
  if (!state || !catalogReady) return null
  const list = focus.map((f) => t(`focus.${f}.label`)).join(", ")

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("settings.title")}</CardTitle>
        <CardDescription>{t("settings.desc")}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="text-sm text-slate-600">
          <p>{t(`settings.status.${state.status}`)}</p>
          <p>{t("settings.focus", { list })}</p>
        </div>
        <Button variant="outline" onClick={() => navigate("/onboarding")}>{t("settings.replay")}</Button>
      </CardContent>
    </Card>
  )
}
