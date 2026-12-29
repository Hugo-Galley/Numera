import { useTranslation } from "react-i18next"
import { Settings2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { AdviceSection } from "./AdviceSection"
import { AnnualReportSection } from "./AnnualReportSection"
import { RulesSection } from "./RulesSection"
import { TaxSettingsCard } from "./TaxSettingsCard"
import { TaxSummary } from "./TaxSummary"
import { useTax } from "./useTax"
import { WrappersSection } from "./WrappersSection"

export default function Tax() {
  const { t } = useTranslation("tax")
  const ctx = useTax()
  const { settingsOpen, setSettingsOpen } = ctx
  return (
    <div className="space-y-6 md:space-y-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-start sm:justify-between sm:gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight md:text-3xl">{t("index.fiscalite")}</h1>
          <p className="text-sm text-muted-foreground md:text-base">{t("index.plafondsDatesClesEtDeclaration")}</p>
        </div>
        <Button variant="outline" className="h-11 w-full sm:h-10 sm:w-auto" aria-expanded={settingsOpen} onClick={() => setSettingsOpen((open) => !open)}>
          <Settings2 className="mr-2 h-4 w-4" /> {t("index.reglages")}
        </Button>
      </div>

      <TaxSettingsCard ctx={ctx} />
      <TaxSummary ctx={ctx} />
      <WrappersSection ctx={ctx} />
      <AnnualReportSection ctx={ctx} />
      <div className="grid items-start gap-4 md:gap-6 lg:grid-cols-2">
        <AdviceSection ctx={ctx} />
        <RulesSection ctx={ctx} />
      </div>
    </div>
  )
}
