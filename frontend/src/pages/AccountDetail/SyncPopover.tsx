import { useCallback, useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Link2, RefreshCw, Unlink } from "lucide-react"
import type { SyncTone } from "@/components/banking/status"
import { SyncHeading, SyncTriggerButton } from "./SyncButton"
import { Button } from "@/components/ui/button"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { deleteConnectionsById, getConnections, postConnectionsSync, putConnectionsById } from "@/lib/api/accounts"
import { errorMessage } from "@/lib/utils"

type Provider = "bitcoin_xpub" | "coinbase"
type Connection = { account_id: number; provider: string; hint: string; last_sync_at: string | null; last_error: string | null }

type Status = "off" | "ok" | "error"

function statusOf(connection: Connection | null): Status {
  if (!connection) return "off"
  return connection.last_error ? "error" : "ok"
}

const TONE: Record<Status, SyncTone> = { off: "off", ok: "ok", error: "warn" }

/** Synchronisation automatique d'un compte crypto (xpub Bitcoin ou clé Coinbase en lecture seule), en pop-in :
 * le bouton de l'en-tête montre l'état (pastille) ; le détail, la synchro et la connexion s'ouvrent au clic. */
export function SyncPopover({ accountId, onSynced }: { accountId: number; onSynced: () => void }) {
  const { t } = useTranslation("accountDetail")
  const [connection, setConnection] = useState<Connection | null>(null)
  const [provider, setProvider] = useState<Provider>("bitcoin_xpub")
  const [fields, setFields] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    const all = await getConnections<Connection[]>()
    setConnection(all.find((c) => c.account_id === accountId) ?? null)
  }, [accountId])

  useEffect(() => {
    load().catch(() => setConnection(null))
  }, [load])

  /** L'API répond 200 même si le fournisseur a échoué : la raison est dans `last_error`. */
  const sync = async () => {
    const { last_error } = await postConnectionsSync<Connection>(accountId)
    if (last_error) throw new Error(last_error)
  }

  const run = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true)
    try {
      await action()
      toast.success(success)
      onSynced()
    } catch (err) {
      toast.error(errorMessage(err, t("sync.error")))
    } finally {
      await load().catch(() => undefined)  // l'état affiché suit aussi un échec
      setBusy(false)
    }
  }

  const connect = () => run(async () => {
    await putConnectionsById(accountId, { provider, credentials: fields })
    setFields({})
    await sync()
  }, t("sync.connected"))

  const set = (key: string, value: string) => setFields((f) => ({ ...f, [key]: value }))

  const status = statusOf(connection)
  const lastSync = connection?.last_sync_at ? new Date(connection.last_sync_at + "Z").toLocaleString() : null

  return (
    <Popover>
      <PopoverTrigger asChild>
        <SyncTriggerButton tone={TONE[status]} status={t(`sync.status.${status}`)} text={t("sync.button")} />
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[min(22rem,calc(100vw-2rem))] space-y-3">
        <SyncHeading tone={TONE[status]} status={t(`sync.status.${status}`)} description={t("sync.description")} />
        {connection ? (
          <div className="space-y-3">
            <div className="space-y-1 rounded-md bg-slate-50 p-2 text-sm">
              <p className="font-semibold text-slate-900">
                {t(connection.provider === "coinbase" ? "sync.coinbase" : "sync.bitcoin")}{" "}
                <span className="font-mono text-xs text-slate-500" data-privacy-ignore>{connection.hint}</span>
              </p>
              <p className="text-xs text-slate-500">{lastSync ? t("sync.lastSync", { date: lastSync }) : t("sync.never")}</p>
              {connection.last_error && <p className="text-xs font-medium text-amber-700">{connection.last_error}</p>}
            </div>
            <div className="flex gap-2">
              <Button size="sm" className="flex-1" disabled={busy} onClick={() => run(sync, t("sync.synced"))}>
                <RefreshCw className={`h-4 w-4 ${busy ? "animate-spin" : ""}`} />{t("sync.syncNow")}
              </Button>
              <Button variant="ghost" size="sm" disabled={busy} className="text-rose-600" onClick={() => run(() => deleteConnectionsById(accountId), t("sync.disconnected"))}>
                <Unlink className="h-4 w-4" />{t("sync.disconnect")}
              </Button>
            </div>
          </div>
        ) : (
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); connect() }}>
            <div className="flex gap-1 rounded-lg bg-slate-100 p-1">
              {(["bitcoin_xpub", "coinbase"] as const).map((p) => (
                <button key={p} type="button" aria-pressed={provider === p} onClick={() => { setProvider(p); setFields({}) }}
                  className={`flex-1 rounded-md px-3 py-1 text-xs font-semibold ${provider === p ? "bg-white text-slate-900 shadow-xs" : "text-slate-500"}`}>
                  {t(p === "coinbase" ? "sync.coinbase" : "sync.bitcoin")}
                </button>
              ))}
            </div>
            {provider === "bitcoin_xpub" ? (
              <div className="space-y-1">
                <Label htmlFor="sync-xpub">{t("sync.xpub")}</Label>
                <Input id="sync-xpub" autoComplete="off" value={fields.xpub ?? ""} onChange={(e) => set("xpub", e.target.value)} placeholder="xpub… / zpub…" />
                <p className="text-xs text-slate-500">{t("sync.xpubHelp")}</p>
              </div>
            ) : (
              <>
                <div className="space-y-1">
                  <Label htmlFor="sync-key-name">{t("sync.keyName")}</Label>
                  <Input id="sync-key-name" autoComplete="off" value={fields.key_name ?? ""} onChange={(e) => set("key_name", e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="sync-private-key">{t("sync.privateKey")}</Label>
                  <textarea id="sync-private-key" autoComplete="off" rows={3} value={fields.private_key ?? ""} onChange={(e) => set("private_key", e.target.value)}
                    className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 font-mono text-xs" />
                  <p className="text-xs text-slate-500">{t("sync.coinbaseHelp")}</p>
                </div>
              </>
            )}
            <Button type="submit" className="w-full" disabled={busy}>
              {busy ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Link2 className="h-4 w-4" />}{busy ? t("sync.connecting") : t("sync.connect")}
            </Button>
          </form>
        )}
      </PopoverContent>
    </Popover>
  )
}
