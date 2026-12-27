import { useCallback, useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Copy, KeyRound, Landmark } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { ErrorState } from "@/components/layout/ErrorState"
import { BankPickerDialog } from "@/components/banking/BankPickerDialog"
import { linkTargets, type LinkTarget } from "@/components/banking/linkTargets"
import { BankSessionsList } from "@/components/banking/BankSessionsList"
import { getAccounts } from "@/lib/api/accounts"
import { getBankingSessions, getBankingSettings, putBankingSettings, type BankingSettings, type BankSession } from "@/lib/api/banking"
import { resetApiCache } from "@/lib/apiCache"
import { useBankingCatalog } from "@/i18n/bankingCatalog"
import { useSubmit } from "@/hooks/useSubmit"
import { errorMessage } from "@/lib/utils"
import { useReauth } from "./ReauthDialog"

type Loaded = { settings: BankingSettings; sessions: BankSession[]; accountNames: Map<number, string>; targets: LinkTarget[] }

/** Paramètres → Données : identifiants Enable Banking (clé privée jamais réaffichée) et banques connectées. */
export function BankingCard() {
  const ready = useBankingCatalog()
  return ready ? <BankingCardContent /> : <Skeleton className="h-48 w-full" />
}

function BankingCardContent() {
  const { t } = useTranslation("banking")
  const { ask, dialog } = useReauth()
  const [data, setData] = useState<Loaded | null>(null)
  const [failed, setFailed] = useState(false)
  const [appId, setAppId] = useState("")
  const [privateKey, setPrivateKey] = useState("")
  const [pickerOpen, setPickerOpen] = useState(false)

  const load = useCallback(async () => {
    try {
      const settings = await getBankingSettings()
      // Banques connectées seulement une fois Enable Banking configuré
      const [sessions, accounts] = settings.configured ? await Promise.all([getBankingSessions(), getAccounts()]) : [[], []]
      setData({ settings, sessions, accountNames: new Map(accounts.map((a) => [a.id, a.name])), targets: linkTargets(accounts) })
      setAppId(settings.app_id ?? "")
      setFailed(false)
    } catch {
      setFailed(true)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const [save, saving] = useSubmit(async () => {
    const auth = await ask(t("settings.reauthTitle"), t("settings.reauthDescription"))
    if (!auth) return
    try {
      await putBankingSettings({ app_id: appId.trim(), ...(privateKey.trim() ? { private_key: privateKey } : {}), ...auth })
      setPrivateKey("")
      toast.success(t("settings.saved"))
      await load()
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    }
  })

  const copy = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url)
      toast.success(t("settings.copied"))
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Landmark className="h-5 w-5" />{t("settings.title")}</CardTitle>
        <CardDescription>{t("settings.intro")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        {failed && <ErrorState message={t("loadError")} onRetry={() => { resetApiCache(); void load() }} />}
        {!failed && !data && <Skeleton className="h-32 w-full" />}
        {data && (
          <>
            <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void save() }}>
              <div className="grid gap-2">
                <Label htmlFor="banking-app-id">{t("settings.appId")}</Label>
                <Input id="banking-app-id" autoComplete="off" value={appId} onChange={(e) => setAppId(e.target.value)} />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="banking-private-key">{t("settings.privateKey")}</Label>
                <textarea id="banking-private-key" autoComplete="off" rows={4} value={privateKey} onChange={(e) => setPrivateKey(e.target.value)}
                  placeholder="-----BEGIN …"
                  className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 font-mono text-base sm:text-xs" />
                {data.settings.has_private_key && (
                  <p className="flex items-center gap-1 text-xs font-medium text-emerald-700"><KeyRound className="h-3.5 w-3.5" />{t("settings.keySaved")}</p>
                )}
              </div>
              <div className="grid gap-2">
                <p className="text-sm font-medium text-slate-900">{t("settings.redirectUrl")}</p>
                {data.settings.redirect_url ? (
                  <div className="flex items-center gap-2">
                    <code className="min-w-0 flex-1 truncate rounded-md bg-slate-50 px-3 py-2 text-xs text-slate-700">{data.settings.redirect_url}</code>
                    <Button type="button" variant="outline" size="icon" className="h-10 w-10 shrink-0" aria-label={t("settings.copy")} onClick={() => copy(data.settings.redirect_url)}>
                      <Copy className="h-4 w-4" />
                    </Button>
                  </div>
                ) : (
                  <p className="text-xs text-amber-700">{t("settings.noRedirect")}</p>
                )}
              </div>
              <Button type="submit" className="h-11 w-full sm:h-10 sm:w-auto" disabled={saving || !appId.trim()}>{t("shared.save")}</Button>
            </form>
            {data.settings.configured && (
              <BankSessionsList sessions={data.sessions} accountNames={data.accountNames} targets={data.targets} onChanged={() => void load()} onConnect={() => setPickerOpen(true)} />
            )}
          </>
        )}
      </CardContent>
      <BankPickerDialog open={pickerOpen} onOpenChange={setPickerOpen} />
      {dialog}
    </Card>
  )
}
