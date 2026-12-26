import { useCallback, useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Info, TriangleAlert } from "lucide-react"
import { AlphaBadge } from "@/components/banking/AlphaBadge"
import { ErrorState } from "@/components/layout/ErrorState"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Skeleton } from "@/components/ui/skeleton"
import { Switch } from "@/components/ui/switch"
import { useSubmit } from "@/hooks/useSubmit"
import { useBankingCatalog } from "@/i18n/bankingCatalog"
import { getConnectionsSettings, putConnectionsSettings } from "@/lib/api/accounts"
import { errorMessage } from "@/lib/utils"
import { useConfirm } from "@/providers/ConfirmProvider"
import { BankingCard } from "./BankingCard"

/** Paramètres → Données : active les connexions automatiques (banque, Bitcoin, Coinbase), en alpha et éteintes par défaut. */
export function AlphaConnectionsCard() {
  const ready = useBankingCatalog()
  return ready ? <AlphaConnectionsContent /> : <Skeleton className="h-48 w-full" />
}

function AlphaConnectionsContent() {
  const { t } = useTranslation("banking")
  const confirm = useConfirm()
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [failed, setFailed] = useState(false)

  const load = useCallback(async () => {
    try {
      setEnabled((await getConnectionsSettings()).enabled)
      setFailed(false)
    } catch {
      setFailed(true)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const [toggle, saving] = useSubmit(async (checked: boolean) => {
    if (checked && !(await confirm(`${t("alpha.riskData")} ${t("alpha.riskBackup")}`, { title: t("alpha.confirmTitle"), confirmLabel: t("alpha.confirmLabel"), destructive: false }))) return
    try {
      const saved = await putConnectionsSettings({ enabled: checked })
      setEnabled(saved.enabled)
      toast.success(t(saved.enabled ? "alpha.enabled" : "alpha.disabled"))
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    }
  })

  return (
    <>
      <Card>
        <CardHeader>
          <AlphaBadge className="mb-1" />
          <CardTitle className="flex items-center gap-1">
            {t("alpha.title")}
            <Popover>
              <PopoverTrigger asChild>
                <Button type="button" variant="ghost" size="icon" className="h-8 w-8 text-slate-500" aria-label={t("alpha.info")}><Info className="h-4 w-4" /></Button>
              </PopoverTrigger>
              <PopoverContent align="start" className="w-[min(22rem,calc(100vw-2rem))] space-y-2 text-sm font-normal tracking-normal text-slate-600">
                <p className="font-semibold text-slate-900">{t("alpha.info")}</p>
                <ul className="list-disc space-y-1 pl-4">
                  <li>{t("alpha.riskFail")}</li>
                  <li>{t("alpha.riskData")}</li>
                  <li>{t("alpha.riskBackup")}</li>
                </ul>
                <p>{t("alpha.off")}</p>
              </PopoverContent>
            </Popover>
          </CardTitle>
          <CardDescription>{t("alpha.intro")}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <p id="alpha-connections-warning" className="flex items-start gap-2 rounded-md bg-amber-50 p-3 text-sm text-amber-700">
            <TriangleAlert aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />{t("alpha.warning")}
          </p>
          {failed ? <ErrorState message={t("loadError")} onRetry={() => void load()} /> : (
            <div className="flex items-center justify-between gap-4">
              <span className="text-sm font-medium text-slate-900">{t(enabled ? "alpha.enabled" : "alpha.disabled")}</span>
              <Switch checked={enabled ?? false} disabled={saving || enabled === null} onCheckedChange={(checked) => void toggle(checked)}
                aria-label={t("alpha.title")} aria-describedby="alpha-connections-warning" />
            </div>
          )}
          {enabled && <p className="text-xs text-slate-500">{t("alpha.where")}</p>}
        </CardContent>
      </Card>
      {enabled && <BankingCard />}
    </>
  )
}
