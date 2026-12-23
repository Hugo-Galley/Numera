import { useState } from "react"
import { useTranslation } from "react-i18next"
import { AlertCircle, CheckCircle2, ArrowRight, ChevronDown, Scale } from "lucide-react"
import { ReconcileDialog } from "@/components/accounts/ReconcileDialog"
import { Button } from "@/components/ui/button"
import { toast } from "sonner"
import { errorMessage } from "@/lib/utils"
import { useNavigate } from "react-router-dom"
import { postAccountsVerify } from "@/lib/api/accounts"
import { logger } from "@/lib/logger"

interface Account {
  id: number
  name: string
  type: string
  last_activity_at: string
  active: boolean
  currency?: string
}

export function AccountVerificationBanner({
  accounts,
  onAccountVerified
}: {
  accounts: Account[]
  onAccountVerified: () => void
}) {
  const { t } = useTranslation("dashboard")
  const navigate = useNavigate()
  const [verifying, setVerifying] = useState<number | null>(null)
  // Replié par défaut : la liste dépliée occupait la moitié du tableau de bord
  const [open, setOpen] = useState(false)
  const [reconciling, setReconciling] = useState<Account | null>(null)

  const now = new Date()
  // null = aucune activité connue (date absente ou illisible) : affiché tel quel, pas « il y a 20 000 jours »
  const daysDiff = (dateStr: string | null | undefined): number | null => {
    const d = dateStr ? new Date(dateStr) : null
    if (!d || Number.isNaN(d.getTime())) return null
    const diffTime = Math.abs(now.getTime() - d.getTime())
    return Math.floor(diffTime / (1000 * 60 * 60 * 24))
  }

  const unverifiedAccounts = accounts.filter(
    a => a.active && (daysDiff(a.last_activity_at) ?? Infinity) >= 15
  )

  if (unverifiedAccounts.length === 0) return null

  const handleVerify = async (id: number) => {
    try {
      setVerifying(id)
      await postAccountsVerify(id)
      onAccountVerified()
    } catch (e) {
      logger.error(e)
      toast.error(errorMessage(e, t("verification.verifyError")))
    } finally {
      setVerifying(null)
    }
  }

  return (
    <div className="bg-amber-50 border border-amber-200 text-amber-900 mb-0 md:mb-8 rounded-lg">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full min-h-11 items-center gap-2 px-4 py-2.5 text-left text-sm"
      >
        <AlertCircle className="h-4 w-4 shrink-0 text-amber-600" />
        <span className="whitespace-nowrap font-semibold text-amber-800">
          {t("verification.accountsToUpdate", { count: unverifiedAccounts.length })}
        </span>
        <span className="hidden min-w-0 truncate text-amber-700 sm:inline">
          · {unverifiedAccounts.map((a) => a.name).join(", ")}
        </span>
        <ChevronDown className={`ml-auto h-4 w-4 shrink-0 text-amber-700 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && <div className="space-y-4 px-4 pb-4 text-sm">
        <p>{t("verification.intro")}</p>
        
        <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3">
          {unverifiedAccounts.map(acc => (
            <div key={acc.id} className="bg-white/60 p-3 rounded-lg border border-amber-200/50 flex flex-col justify-between space-y-3">
              <div>
                <button type="button" onClick={() => navigate(`/accounts/${acc.id}`)} className="font-medium text-amber-900 hover:underline text-left">{acc.name}</button>
                <p className="text-xs text-amber-700 opacity-80">
                  {daysDiff(acc.last_activity_at) === null ? t("verification.never") : t("verification.lastUpdate", { count: daysDiff(acc.last_activity_at) ?? 0 })}
                </p>
              </div>
              
              <div className="flex items-center gap-2">
                {(acc.type === "investissement" || acc.type === "assurance_vie") ? (
                  <Button 
                    size="sm" 
                    variant="outline" 
                    className="w-full bg-white hover:bg-amber-100 hover:text-amber-900 border-amber-200 text-amber-800 h-10 md:h-8 text-xs"
                    onClick={() => navigate(`/accounts/${acc.id}`)}
                  >
                    {t("verification.snapshot")}
                    <ArrowRight className="ml-1.5 h-3 w-3" />
                  </Button>
                ) : (
                  <>
                    <Button 
                      size="sm" 
                      variant="outline" 
                      className="flex-1 bg-white hover:bg-amber-100 hover:text-amber-900 border-amber-200 text-amber-800 h-10 md:h-8 text-xs px-2"
                      onClick={() => handleVerify(acc.id)}
                      disabled={verifying === acc.id}
                    >
                      <CheckCircle2 className="mr-1.5 h-3 w-3" />
                      {t("verification.nothingChanged")}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="flex-1 hover:bg-amber-100 hover:text-amber-900 text-amber-800 h-10 md:h-8 text-xs px-2"
                      onClick={() => setReconciling(acc)}
                    >
                      <Scale className="mr-1.5 h-3 w-3" />
                      {t("verification.enterBalance")}
                    </Button>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>}
      <ReconcileDialog
        account={reconciling ? { id: reconciling.id, name: reconciling.name, currency: reconciling.currency ?? "EUR" } : null}
        open={reconciling !== null}
        onOpenChange={(o) => { if (!o) setReconciling(null) }}
        onVerified={onAccountVerified}
      />
    </div>
  )
}
