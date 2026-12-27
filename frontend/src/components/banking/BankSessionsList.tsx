import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Landmark, Plus, RefreshCw, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { deleteBankingSessionsById, type BankSession } from "@/lib/api/banking"
import { useConfirm } from "@/providers/ConfirmProvider"
import { errorMessage } from "@/lib/utils"
import { daysLeft, sessionTone, TONE_TEXT } from "./status"
import { BankAccountRow } from "./BankAccountRow"
import { goToBank } from "./BankPickerDialog"
import type { LinkTarget } from "./linkTargets"
import { NoSharedAccounts } from "./NoSharedAccounts"

/** Échéance lisible d'un consentement : « expire dans N jours », expiré, révoqué ou en attente. */
function useDeadline() {
  const { t } = useTranslation("banking")
  return (session: BankSession) => {
    if (session.status === "revoked") return t("sessions.revoked")
    if (session.status === "pending") return t("sessions.pending")
    const days = daysLeft(session.valid_until)
    return session.status === "expired" || days <= 0 ? t("sessions.expired") : t("sessions.expiresIn", { count: days })
  }
}

/** Banques connectées (consentements) : échéance, liaison de chaque compte à un compte Numera, renouvellement et suppression.
 * `targets` : comptes Numera reliables (courant ou épargne, actifs) ; ceux déjà reliés ne sont pas proposés. */
export function BankSessionsList({ sessions, accountNames, targets, onChanged, onConnect }: {
  sessions: BankSession[]
  accountNames: Map<number, string>
  targets: LinkTarget[]
  onChanged: () => void
  onConnect: () => void
}) {
  const { t } = useTranslation("banking")
  const confirm = useConfirm()
  const deadline = useDeadline()
  const taken = new Set(sessions.flatMap((s) => s.accounts.map((a) => a.linked_account_id)))
  const free = targets.filter((a) => !taken.has(a.id))
  const waiting = sessions.some((s) => s.status === "active" && s.accounts.some((a) => a.linked_account_id === null))

  const renew = async (session: BankSession) => {
    try {
      await goToBank({ aspsp_name: session.aspsp_name, country: session.country, renew_session_id: session.id })
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    }
  }

  const remove = async (session: BankSession) => {
    if (!(await confirm(t("sessions.deleteConfirm", { bank: session.aspsp_name }), { destructive: true }))) return
    try {
      await deleteBankingSessionsById(session.id)
      toast.success(t("sessions.deleted"))
      onChanged()
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    }
  }

  return (
    <section className="space-y-3" aria-label={t("sessions.title")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900">{t("sessions.title")}</h3>
        <Button variant="outline" size="sm" className="h-10 max-sm:w-full" onClick={onConnect}><Plus className="h-4 w-4" />{t("sessions.connect")}</Button>
      </div>
      {sessions.length === 0 && (
        <p className="flex items-center gap-2 rounded-md border border-dashed border-slate-200 p-4 text-sm text-slate-500">
          <Landmark className="h-5 w-5 text-slate-400" />{t("sessions.empty")}
        </p>
      )}
      {waiting && free.length === 0 && <p className="text-sm text-slate-500">{t("sessions.noTarget")}</p>}
      <ul className="space-y-2">
        {sessions.map((session) => (
          <li key={session.id} className="space-y-2 rounded-md border border-slate-200 p-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-semibold text-slate-900">{session.aspsp_name}</p>
                <p className={`text-xs font-medium ${TONE_TEXT[sessionTone(session)]}`}>{deadline(session)}</p>
              </div>
              <div className="flex gap-2 max-sm:w-full">
                <Button variant="outline" size="sm" className="h-10 max-sm:flex-1" onClick={() => renew(session)}><RefreshCw className="h-4 w-4" />{t("sessions.renew")}</Button>
                <Button variant="ghost" size="sm" className="h-10 text-rose-600 max-sm:flex-1" onClick={() => remove(session)}><Trash2 className="h-4 w-4" />{t("sessions.delete")}</Button>
              </div>
            </div>
            <ul className="space-y-1 text-sm">
              {session.accounts.map((account) => (
                <BankAccountRow key={account.uid} sessionId={session.id} account={account} onChanged={onChanged}
                  linkedName={account.linked_account_id !== null ? accountNames.get(account.linked_account_id) ?? `#${account.linked_account_id}` : null}
                  targets={session.status === "active" ? free : []} />
              ))}
            </ul>
            {session.status === "active" && session.accounts.length === 0 && <NoSharedAccounts bank={session.aspsp_name} />}
          </li>
        ))}
      </ul>
    </section>
  )
}
