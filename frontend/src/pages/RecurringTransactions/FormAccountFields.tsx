import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { FieldError } from "./FieldError"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

/** Formulaire : compte, catégorie, opération d'un compte titres et compte de destination. */
export function FormAccountFields({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { categories, formData, formView, setFormData } = ctx
  const isInvestment = formData.kind === "investments"
  return (
    <>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="grid gap-2">
          <Label htmlFor="account">{t("formAmountFields.compte")}</Label>
          <Select
            value={formData.account_id}
            onValueChange={(v) => setFormData({ ...formData, account_id: v })}
          >
            <SelectTrigger id="account">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {formView.accountOptions.map((acc) => (
                <SelectItem key={acc.id} value={acc.id.toString()}>
                  {acc.name} ({acc.currency})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <FieldError ctx={ctx} field="account" />
        </div>
        <div className="grid gap-2">
          <Label htmlFor="category">{t("formAmountFields.categorie")}</Label>
          <Select
            value={formData.category_id}
            onValueChange={(v) => setFormData({ ...formData, category_id: v })}
          >
            <SelectTrigger id="category">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">{t("formAmountFields.sansCategorie")}</SelectItem>
              {categories.map((cat) => (
                <SelectItem key={cat.id} value={cat.id.toString()}>
                  {cat.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {formView.onSecurities && (
        <div className="grid gap-2">
          <Label htmlFor="operation">{t("formAmountFields.operation")}</Label>
          <Select value={formView.type} onValueChange={(v) => setFormData({ ...formData, type: v })}>
            <SelectTrigger id="operation">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="versement">{t("formMainFields.versement")}</SelectItem>
              <SelectItem value="retrait">{t("formMainFields.retrait")}</SelectItem>
              <SelectItem value="dividende">{t("formMainFields.dividende")}</SelectItem>
            </SelectContent>
          </Select>
        </div>
      )}

      {formView.showDestination && (
        <div className="grid gap-2">
          <Label htmlFor="transfer-to">{isInvestment ? t("formAmountFields.compteDeDestination") : t("formAmountFields.virementVersUnCompteOptionnel")}</Label>
          <Select
            value={formView.destination ? formData.transfer_to_account_id : "none"}
            onValueChange={(v) => setFormData({ ...formData, transfer_to_account_id: v })}
          >
            <SelectTrigger id="transfer-to">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="none">{isInvestment ? t("formAmountFields.horsDeMesComptes") : t("formAmountFields.nonCEstUneDepense")}</SelectItem>
              {formView.destinations.map((acc) => (
                  <SelectItem key={acc.id} value={acc.id.toString()}>
                    {acc.name} ({acc.currency})
                  </SelectItem>
                ))}
            </SelectContent>
          </Select>
          {isInvestment && !formView.destination && (
            <p className="text-xs text-slate-500">{t("formAmountFields.destinationHint")}</p>
          )}
          {formView.destination && (
            <p className="text-xs text-slate-500">
              {formView.transferToInvestment
                ? t("formAmountFields.chaqueEcheanceCreeLaSortie")
                : t("formAmountFields.chaqueEcheanceCreeLaSortie2")}
            </p>
          )}
          {formView.destination && (
            <div className="grid gap-2 pt-1">
              <Label htmlFor="transfer_credit_day">{t("formAmountFields.arriveeSurLeCompteDestination")}</Label>
              <Input
                id="transfer_credit_day"
                type="number" inputMode="decimal"
                min="1"
                max="31"
                placeholder={t("formAmountFields.leJourMeme")}
                value={formData.transfer_credit_day}
                onChange={(e) => setFormData({ ...formData, transfer_credit_day: e.target.value })}
              />
              <p className="text-xs text-slate-500">
                {formData.transfer_credit_day
                  ? i18n.t("misc.transitNote", { ns: "recurring", debit: formData.day_of_month || "…", credit: formData.transfer_credit_day })
                  : t("formAmountFields.videCrediteLeJourDu")}
              </p>
            </div>
          )}
        </div>
      )}
    </>
  )
}
