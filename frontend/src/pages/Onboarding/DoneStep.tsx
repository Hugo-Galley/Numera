import { FileUp, Landmark } from "lucide-react"
import { Link } from "react-router-dom"
import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import type { OnboardingFocus } from "@/providers/OnboardingProvider"

interface Props {
  focus: readonly OnboardingFocus[]
  hasAccount: boolean
}

/** Étape finale : orientation vers l'import (page des comptes) et vers le tableau de bord. */
export function DoneStep({ focus, hasAccount }: Props) {
  const { t } = useTranslation("onboarding")
  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold text-slate-900">{t("done.title")}</h2>
      <p className="text-sm text-slate-500">{t("done.help")}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-2 rounded-xl border border-slate-200 p-4">
          <FileUp className="h-5 w-5 text-slate-700" aria-hidden="true" />
          <p className="font-semibold text-slate-900">{t("done.import.title")}</p>
          <p className="text-sm text-slate-500">{hasAccount ? t("done.import.desc") : t("done.needAccount")}</p>
          {hasAccount && (
            <Button asChild variant="outline" size="sm"><Link to="/accounts?import=1">{t("done.import.action")}</Link></Button>
          )}
        </div>
        {focus.includes("loans") && (
          <div className="space-y-2 rounded-xl border border-slate-200 p-4">
            <Landmark className="h-5 w-5 text-slate-700" aria-hidden="true" />
            <p className="font-semibold text-slate-900">{t("done.loans.title")}</p>
            <p className="text-sm text-slate-500">{t("done.loans.desc")}</p>
            <Button asChild variant="outline" size="sm"><Link to="/accounts">{t("done.loans.action")}</Link></Button>
          </div>
        )}
      </div>
    </div>
  )
}
