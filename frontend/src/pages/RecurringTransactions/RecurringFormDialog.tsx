import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"
import { CreateGuide } from "./CreateGuide"
import { EditSections } from "./EditSections"

/** Dialogue d'une récurrence : guide en trois étapes à la création, sections repliées à la modification. */
export function RecurringFormDialog({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { editingTx, isFormOpen, setIsFormOpen } = ctx
  return (
    <>
      <Dialog open={isFormOpen} onOpenChange={setIsFormOpen}>
        <DialogContent className="max-w-md max-h-[calc(100dvh-2*max(1rem,env(safe-area-inset-top)))] overflow-y-auto max-sm:[&_input]:text-base max-sm:[&_textarea]:text-base">
          <DialogHeader>
            <DialogTitle>{editingTx ? i18n.t("misc.editRecurrence", { ns: "recurring" }) : i18n.t("shared.newRecurrence", { ns: "recurring" })}</DialogTitle>
            <DialogDescription>
              {t("recurringFormDialog.configurezUneTransactionQuiSe")}
            </DialogDescription>
          </DialogHeader>

          {editingTx ? <EditSections ctx={ctx} /> : <CreateGuide ctx={ctx} />}
        </DialogContent>
      </Dialog>
    </>
  )
}
