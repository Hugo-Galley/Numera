import type { ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { format } from "date-fns"

import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { dateLocale } from "@/i18n/locale"

interface DetailedTransaction {
  date: string
  merchant: string
  merchant_obj?: { name: string } | null
  own_note?: string | null
  bank_labels?: string[]
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid gap-1">
      <dt className="text-xs font-medium text-slate-500">{label}</dt>
      <dd className="grid gap-1 text-sm text-slate-900 wrap-anywhere">{children}</dd>
    </div>
  )
}

/** Informations secondaires d'une transaction, absentes de la liste : libellé brut du relevé, libellé saisi, note. */
export function TransactionDetailsDialog({ transaction, onClose }: { transaction: DetailedTransaction | null; onClose: () => void }) {
  const { t } = useTranslation("accountDetail")
  const name = transaction?.merchant_obj?.name || transaction?.merchant
  const labels = transaction?.bank_labels ?? []
  const typed = transaction && transaction.merchant !== name && !labels.includes(transaction.merchant) ? transaction.merchant : null
  return (
    <Dialog open={transaction !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{name}</DialogTitle>
          <DialogDescription>
            {transaction && format(new Date(transaction.date), "d MMMM yyyy", { locale: dateLocale() })}
          </DialogDescription>
        </DialogHeader>
        <dl className="grid gap-4">
          {labels.length > 0 && (
            <Row label={t("tx.details.bankLabel", { count: labels.length })}>
              {labels.map((label) => <span key={label}>{label}</span>)}
            </Row>
          )}
          {typed && <Row label={t("tx.details.typedLabel")}>{typed}</Row>}
          {transaction?.own_note && <Row label={t("tx.details.note")}>{transaction.own_note}</Row>}
          {labels.length === 0 && !typed && !transaction?.own_note && (
            <p className="text-sm text-slate-500">{t("tx.details.empty")}</p>
          )}
        </dl>
      </DialogContent>
    </Dialog>
  )
}
