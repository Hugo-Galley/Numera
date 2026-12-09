import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { appLocale } from "@/i18n/locale"
import { formatCurrency } from "@/lib/utils"
import type { ActionItem } from "./types"

interface Props {
  action: ActionItem
  onResolve: (same: boolean) => void
  onClose: () => void
}

/** Opération bancaire importée dans le doute à côté de la saisie qu'elle double peut-être : fusionner ou garder les deux.
 * Fermer la fenêtre ne décide rien. */
export function BankDuplicateDialog({ action, onResolve, onClose }: Props) {
  const { t } = useTranslation("audit")
  const [bank, manual] = action.samples
  const lines = [{ label: t("bankDuplicate.bank"), sample: bank }, { label: t("bankDuplicate.manual"), sample: manual }]
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{action.title}</DialogTitle>
          <DialogDescription>{action.description}</DialogDescription>
        </DialogHeader>
        <div className="space-y-2">
          {lines.map(({ label, sample }) => sample && (
            <div key={label} className="flex items-center justify-between gap-3 rounded-md border border-border px-3 py-2 text-sm">
              <div>
                <p className="text-xs text-muted-foreground">{label}</p>
                <p className="font-medium">{sample.merchant}</p>
                {sample.date && <p className="text-xs text-muted-foreground">{new Date(`${sample.date}T00:00:00`).toLocaleDateString(appLocale())}</p>}
              </div>
              <span className="font-semibold">{formatCurrency(sample.amount, sample.currency)}</span>
            </div>
          ))}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onResolve(false)}>{t("bankDuplicate.keepBoth")}</Button>
          <Button onClick={() => onResolve(true)}>{t("bankDuplicate.same")}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
