import { useTranslation } from "react-i18next"
import { ExternalLink } from "lucide-react"
import { Button } from "@/components/ui/button"

const ENABLE_BANKING_APPS = "https://enablebanking.com/cp/applications"

/** Banque autorisée mais sans compte : en accès restreint, Enable Banking retire tout compte non ajouté à l'application. */
export function NoSharedAccounts({ bank }: { bank: string }) {
  const { t } = useTranslation("banking")
  return (
    <div className="space-y-2 rounded-md bg-amber-50 p-3 text-sm text-amber-800">
      <p>{t("shared.noAccounts", { bank })}</p>
      <Button asChild variant="outline" size="sm" className="h-10 max-sm:w-full">
        <a href={ENABLE_BANKING_APPS} target="_blank" rel="noreferrer"><ExternalLink className="h-4 w-4" />{t("shared.openEnableBanking")}</a>
      </Button>
    </div>
  )
}
