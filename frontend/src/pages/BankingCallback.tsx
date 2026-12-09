import { useEffect, useState } from "react"
import { Link, useNavigate, useSearchParams } from "react-router-dom"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { CircleAlert, Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { getAccounts } from "@/lib/api/accounts"
import { postBankingLinksSync, postBankingSessions, putBankingLinksById, type BankSession } from "@/lib/api/banking"
import { useBankingCatalog } from "@/i18n/bankingCatalog"
import { useSubmit } from "@/hooks/useSubmit"
import { errorMessage } from "@/lib/utils"

type Target = { id: number; name: string }

/** Un `code` de la banque ne s'échange qu'une fois : StrictMode (double effet) ou un remontage réutilisent le même échange. */
const exchanges = new Map<string, Promise<BankSession>>()
function exchange(code: string, state: string) {
  let pending = exchanges.get(code)
  if (!pending) {
    pending = postBankingSessions({ code, state })
    exchanges.set(code, pending)
  }
  return pending
}

/** Retour de la banque (`/banking/callback?code=…&state=…`) : enregistre le consentement puis lie chaque compte bancaire à un compte Numera. */
export default function BankingCallback() {
  const ready = useBankingCatalog()
  return <div className="mx-auto max-w-2xl pb-10">{ready ? <CallbackContent /> : <Skeleton className="h-48 w-full" />}</div>
}

function CallbackContent() {
  const { t } = useTranslation("banking")
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const code = params.get("code")
  const state = params.get("state")
  const bankError = params.get("error")
  const [session, setSession] = useState<BankSession | null>(null)
  const [targets, setTargets] = useState<Target[]>([])
  const [choices, setChoices] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(
    bankError ? params.get("error_description") || bankError : !code || !state ? t("callback.missing") : null,
  )

  useEffect(() => {
    if (bankError || !code || !state) return
    let cancelled = false
    Promise.all([exchange(code, state), getAccounts()])
      .then(([received, accounts]) => {
        if (cancelled) return
        setSession(received)
        setTargets(accounts.filter((a) => a.active && (a.type === "courant" || a.type === "epargne")).map((a) => ({ id: a.id, name: a.name })))
        setChoices(Object.fromEntries(received.accounts.map((a) => [a.uid, a.linked_account_id !== null ? String(a.linked_account_id) : ""])))
      })
      .catch((err) => { if (!cancelled) setError(errorMessage(err, t("error"))) })
    return () => { cancelled = true }
  }, [bankError, code, state, t])

  const [save, saving] = useSubmit(async () => {
    if (!session) return
    const links = Object.entries(choices).filter(([, accountId]) => accountId !== "")
    try {
      for (const [uid, accountId] of links) {
        await putBankingLinksById(accountId, { session_id: session.id, account_uid: uid })
        await postBankingLinksSync(accountId)
      }
      toast.success(t("callback.saved"))
      navigate(links.length === 1 ? `/accounts/${links[0][1]}` : "/accounts")
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    }
  })

  return (
    <Card>
      <CardHeader>
        <CardTitle>{t("callback.title")}</CardTitle>
        {session && <CardDescription>{t("callback.choose", { bank: session.aspsp_name })}</CardDescription>}
      </CardHeader>
      <CardContent className="space-y-4">
        {error ? (
          <div role="alert" className="space-y-4">
            <p className="flex items-start gap-2 text-sm text-rose-700">
              <CircleAlert className="mt-0.5 h-4 w-4 shrink-0" />
              <span><span className="font-semibold">{bankError ? t("callback.refused") : t("error")}</span> — {error}</span>
            </p>
            <Button asChild variant="outline" className="h-11 w-full sm:h-10 sm:w-auto"><Link to="/settings?tab=data">{t("callback.back")}</Link></Button>
          </div>
        ) : !session ? (
          <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" />{t("callback.loading")}</p>
        ) : (
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void save() }}>
            {session.accounts.length === 0 && <p className="text-sm text-slate-500">{t("callback.noAccounts")}</p>}
            {session.accounts.map((account) => (
              <label key={account.uid} className="grid gap-1 sm:grid-cols-2 sm:items-center sm:gap-3">
                <span className="text-sm text-slate-900">
                  {account.name} <span className="amount-blur font-mono text-xs text-slate-500">{account.iban_hint}</span>
                </span>
                <select aria-label={t("callback.target", { name: account.name })} value={choices[account.uid] ?? ""}
                  onChange={(e) => setChoices((c) => ({ ...c, [account.uid]: e.target.value }))}
                  className="h-11 w-full rounded-md border border-slate-200 bg-white px-2 text-base sm:h-10 sm:text-sm">
                  <option value="">{t("callback.dontLink")}</option>
                  {targets.map((target) => <option key={target.id} value={target.id}>{target.name}</option>)}
                </select>
              </label>
            ))}
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <Button asChild variant="ghost" className="h-11 sm:h-10"><Link to="/settings?tab=data">{t("callback.back")}</Link></Button>
              <Button type="submit" className="h-11 sm:h-10" disabled={saving}>{saving && <Loader2 className="h-4 w-4 animate-spin" />}{t("callback.save")}</Button>
            </div>
          </form>
        )}
      </CardContent>
    </Card>
  )
}
