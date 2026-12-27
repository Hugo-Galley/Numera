import { useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Link2, Loader2, Unlink } from "lucide-react"
import { Button } from "@/components/ui/button"
import { deleteBankingLinksById, postBankingLinksSync, putBankingLinksById, type BankAccount } from "@/lib/api/banking"
import { useSubmit } from "@/hooks/useSubmit"
import { errorMessage } from "@/lib/utils"
import { useConfirm } from "@/providers/ConfirmProvider"
import type { LinkTarget } from "./linkTargets"

/** Compte partagé par la banque : le relier à un compte Numera libre, ou le délier, sans refaire le consentement.
 * `targets` : comptes Numera proposés (vide : liaison impossible, consentement inactif ou aucun compte libre). */
export function BankAccountRow({ sessionId, account, linkedName, targets, onChanged }: {
  sessionId: number
  account: BankAccount
  linkedName: string | null
  targets: LinkTarget[]
  onChanged: () => void
}) {
  const { t } = useTranslation("banking")
  const confirm = useConfirm()
  const [choice, setChoice] = useState("")
  // Un choix pris entre-temps par un autre compte bancaire n'est plus proposé
  const target = targets.find((a) => String(a.id) === choice)

  const [link, linking] = useSubmit(async () => {
    if (!target) return
    try {
      await putBankingLinksById(target.id, { session_id: sessionId, account_uid: account.uid })
      await postBankingLinksSync(target.id)
      toast.success(t("sync.linked"))
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    }
    onChanged() // même en échec : la liaison peut être faite et seule sa première synchro avoir échoué
  })

  const [unlink, unlinking] = useSubmit(async () => {
    if (account.linked_account_id === null) return
    if (!(await confirm(t("sync.unlinkConfirm"), { destructive: true, confirmLabel: t("sync.unlink") }))) return
    try {
      await deleteBankingLinksById(account.linked_account_id)
      toast.success(t("sync.unlinked"))
      onChanged()
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
    }
  })

  return (
    <li className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-slate-600">
      <span className="min-w-0 break-words">{account.name} <span className="amount-blur font-mono text-xs text-slate-500">{account.iban_hint}</span></span>
      {linkedName !== null ? (
        <span className="flex items-center gap-2 text-slate-500 max-sm:w-full max-sm:justify-between">
          <span>{`→ ${linkedName}`}</span>
          <Button variant="ghost" size="sm" className="h-10" disabled={unlinking} aria-label={t("sessions.unlinkAccount", { name: account.name })} onClick={() => void unlink()}>
            <Unlink className="h-4 w-4" />{t("sync.unlink")}
          </Button>
        </span>
      ) : targets.length > 0 ? (
        <form className="flex items-center gap-2 max-sm:w-full" onSubmit={(e) => { e.preventDefault(); void link() }}>
          <select aria-label={t("callback.target", { name: account.name })} value={target ? choice : ""} disabled={linking} onChange={(e) => setChoice(e.target.value)}
            className="h-10 min-w-0 rounded-md border border-slate-200 bg-white px-2 text-base max-sm:flex-1 sm:w-56 sm:text-sm">
            <option value="">{t("sessions.chooseTarget")}</option>
            {targets.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
          <Button type="submit" size="sm" className="h-10" disabled={linking || !target} aria-label={t("sessions.linkAccount", { name: account.name })}>
            {linking ? <Loader2 className="h-4 w-4 animate-spin" /> : <Link2 className="h-4 w-4" />}{t("sync.link")}
          </Button>
        </form>
      ) : (
        <span className="text-slate-500">{t("sessions.notLinked")}</span>
      )}
    </li>
  )
}
