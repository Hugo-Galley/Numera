import { useCallback, useEffect, useState } from "react"
import { Link } from "react-router-dom"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Link2, Plus, RefreshCw, Settings, Unlink } from "lucide-react"
import { FormSection } from "@/components/forms/FormSection"
import { Button } from "@/components/ui/button"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { BankPickerDialog, goToBank } from "@/components/banking/BankPickerDialog"
import { daysLeft, linkTone, parseUtc } from "@/components/banking/status"
import {
  deleteBankingLinksById, getBankingLinks, getBankingSessions, getBankingSettings, postBankingLinksSync, putBankingLinksById,
  type BankLink, type BankSession,
} from "@/lib/api/banking"
import { useBankingCatalog } from "@/i18n/bankingCatalog"
import { appLocale } from "@/i18n/locale"
import { useConfirm } from "@/providers/ConfirmProvider"
import { errorMessage, formatCurrency } from "@/lib/utils"
import { SyncHeading, SyncTriggerButton } from "./SyncButton"

type State = { configured: boolean; link: BankLink | null; sessions: BankSession[] }
type Props = { accountId: number; currency: string; onSynced: () => void }

const dateOf = (value: string) => parseUtc(value).toLocaleDateString(appLocale())

/** Synchronisation bancaire (Enable Banking) d'un compte courant ou d'épargne, en pop-in à côté de Rapprocher / Importer. */
export default function BankSyncPopover(props: Props) {
  const ready = useBankingCatalog()
  return ready ? <BankSyncContent {...props} /> : null
}

function BankSyncContent({ accountId, currency, onSynced }: Props) {
  const { t } = useTranslation("banking")
  const { t: ta } = useTranslation("accountDetail")
  const confirm = useConfirm()
  const [state, setState] = useState<State | null>(null)
  const [choice, setChoice] = useState("")
  const [busy, setBusy] = useState(false)
  const [pickerOpen, setPickerOpen] = useState(false)

  const load = useCallback(async () => {
    const settings = await getBankingSettings()
    if (!settings.configured) return setState({ configured: false, link: null, sessions: [] })
    const [links, sessions] = await Promise.all([getBankingLinks(), getBankingSessions()])
    setState({ configured: true, link: links.find((l) => l.account_id === accountId) ?? null, sessions })
  }, [accountId])

  useEffect(() => {
    load().catch(() => setState({ configured: false, link: null, sessions: [] }))
  }, [load])

  const run = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true)
    try {
      await action()
      toast.success(success)
      await load()
      onSynced()
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    } finally {
      setBusy(false)
    }
  }

  const link = state?.link ?? null
  const tone = linkTone(link)
  const status = t(`sync.status.${tone}`)
  const free = (state?.sessions ?? [])
    .filter((s) => s.status === "active")
    .flatMap((s) => s.accounts.filter((a) => a.linked_account_id === null).map((a) => ({ value: `${s.id}:${a.uid}`, session: s, account: a })))
  const selected = free.find((f) => f.value === choice) ?? free[0]

  const unlink = async () => {
    if (await confirm(t("sync.unlinkConfirm"), { destructive: true, confirmLabel: t("sync.unlink") })) await run(() => deleteBankingLinksById(accountId), t("sync.unlinked"))
  }
  const linkSelected = () => selected && run(async () => {
    await putBankingLinksById(accountId, { session_id: selected.session.id, account_uid: selected.account.uid })
    await postBankingLinksSync(accountId)
  }, t("sync.linked"))
  const renew = async (l: BankLink) => {
    const session = state?.sessions.find((s) => s.id === l.session_id)
    try {
      await goToBank({ aspsp_name: l.aspsp_name, country: session?.country ?? "FR", renew_session_id: l.session_id })
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    }
  }

  // Consentement à renouveler bientôt : la date et le bouton sortent des détails
  const expiring = link !== null && daysLeft(link.valid_until) < 7
  const renewButton = (l: BankLink) => (
    <Button variant="outline" size="sm" className={expiring ? "w-full" : undefined} disabled={busy} onClick={() => renew(l)}>{t("sessions.renew")}</Button>
  )

  return (
    <>
      <Popover>
        <PopoverTrigger asChild>
          <SyncTriggerButton tone={tone} status={status} text={ta("sync.button")} />
        </PopoverTrigger>
        <PopoverContent align="end" className="w-[min(22rem,calc(100vw-2rem))] space-y-3">
          <SyncHeading tone={tone} status={status} description={t("sync.description")} />
          {state && !state.configured ? (
            <div className="space-y-2">
              <p className="text-sm text-slate-600">{t("sync.notConfigured")}</p>
              <Button asChild variant="outline" size="sm" className="w-full"><Link to="/settings?tab=data"><Settings className="h-4 w-4" />{t("sync.openSettings")}</Link></Button>
            </div>
          ) : link ? (
            <div className="space-y-3">
              <div className="space-y-1 rounded-md bg-slate-50 p-2 text-sm">
                <p className="font-semibold text-slate-900">{link.aspsp_name} <span className="amount-blur font-mono text-xs text-slate-500">{link.iban_hint}</span></p>
                <p className="text-xs text-slate-500">{link.last_sync_at ? t("sync.lastSync", { date: parseUtc(link.last_sync_at).toLocaleString(appLocale()) }) : t("sync.never")}</p>
                {expiring && <p className="text-xs font-medium text-amber-700">{t("sync.validUntil", { date: dateOf(link.valid_until) })}</p>}
                {link.balance_gap !== null && link.balance_gap !== 0 && (
                  <p className="text-xs font-medium text-amber-700">{t("sync.gap", { amount: formatCurrency(link.balance_gap, currency) })}</p>
                )}
                {link.last_error && <p className="text-xs font-medium text-amber-700">{link.last_error}</p>}
              </div>
              <Button size="sm" className="w-full" disabled={busy} onClick={() => run(() => postBankingLinksSync(accountId), t("sync.synced"))}>
                <RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} />{t("sync.syncNow")}
              </Button>
              {expiring && renewButton(link)}
              <FormSection title={t("sync.details")}>
                <div className="space-y-1 text-xs text-slate-500">
                  {link.last_sync_at && <p>{t("sync.imported", { count: link.last_imported })}</p>}
                  {link.last_sync_at && link.last_merged > 0 && <p>{t("sync.merged", { count: link.last_merged })}</p>}
                  {!expiring && <p>{t("sync.validUntil", { date: dateOf(link.valid_until) })}</p>}
                </div>
                <div className="flex flex-wrap gap-2">
                  {!expiring && renewButton(link)}
                  <Button variant="ghost" size="sm" disabled={busy} className="text-rose-600" onClick={unlink}><Unlink className="h-4 w-4" />{t("sync.unlink")}</Button>
                </div>
              </FormSection>
            </div>
          ) : state ? (
            <div className="space-y-3">
              {free.length > 0 ? (
                <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); void linkSelected() }}>
                  <label className="grid gap-1 text-sm font-medium text-slate-900">
                    {t("sync.linkTo")}
                    <select value={selected?.value ?? ""} onChange={(e) => setChoice(e.target.value)}
                      className="h-11 w-full rounded-md border border-slate-200 bg-white px-2 text-base font-normal sm:h-10 sm:text-sm">
                      {free.map((f) => <option key={f.value} value={f.value}>{f.session.aspsp_name} · {f.account.name}</option>)}
                    </select>
                  </label>
                  <Button type="submit" size="sm" className="w-full" disabled={busy}><Link2 className="h-4 w-4" />{t("sync.link")}</Button>
                </form>
              ) : (
                <p className="text-sm text-slate-500">{t("sync.noFree")}</p>
              )}
              <Button variant="outline" size="sm" className="w-full" onClick={() => setPickerOpen(true)}><Plus className="h-4 w-4" />{t("sessions.connect")}</Button>
            </div>
          ) : null}
        </PopoverContent>
      </Popover>
      <BankPickerDialog open={pickerOpen} onOpenChange={setPickerOpen} />
    </>
  )
}
