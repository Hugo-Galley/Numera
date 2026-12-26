import { useTranslation } from "react-i18next"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { isOneOf } from "@/lib/guards"
import { FieldError } from "./FieldError"
import { KIND_CHOICES, KINDS, withKind } from "./formModel"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

/** Formulaire : type, nom, montant et, hors abonnement et investissement, sens du flux. */
export function FormMainFields({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { accounts, editingTx, formData, formView, setFormData } = ctx
  const showDirection = (formData.kind === "other" || formData.kind === "auto") && !formView.onSecurities
  return (
    <>
      <div className="grid gap-2">
        <Label htmlFor="kind">{t("formMainFields.type")}</Label>
        <Select
          value={formData.kind}
          onValueChange={(v) => { if (isOneOf(KIND_CHOICES, v)) setFormData((prev) => withKind(prev, v, accounts)) }}
        >
          <SelectTrigger id="kind" aria-describedby="kind-hint">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {KINDS.map((kind) => <SelectItem key={kind} value={kind}>{t(`kind.${kind}`)}</SelectItem>)}
            {editingTx && (
              <SelectItem value="auto">
                {t("kind.auto", { kind: t(`kind.${editingTx.auto_kind ?? "subscriptions"}`) })}
              </SelectItem>
            )}
          </SelectContent>
        </Select>
        <p id="kind-hint" className="text-xs text-slate-500">{t(`kindHint.${formData.kind}`)}</p>
      </div>

      <div className="grid gap-2">
        <Label htmlFor="name">{t("formMainFields.nomMarchand")}</Label>
        <Input
          id="name"
          value={formData.name}
          onChange={(e) => setFormData({ ...formData, name: e.target.value })}
          placeholder={t("formMainFields.exLoyerNetflixSalaire")}
        />
        <FieldError ctx={ctx} field="name" />
      </div>

      <div className={showDirection ? "grid grid-cols-2 gap-4" : "grid gap-4"}>
        {showDirection && (
          <div className="grid content-start gap-2">
            <Label htmlFor="direction">{t("formMainFields.sens")}</Label>
            <Select value={formView.type} onValueChange={(v) => setFormData({ ...formData, type: v })}>
              <SelectTrigger id="direction">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="Sortie">{t("formMainFields.sortie")}</SelectItem>
                <SelectItem value="Entree">{t("formMainFields.entree")}</SelectItem>
                <SelectItem value="Interets">{t("formMainFields.interets")}</SelectItem>
              </SelectContent>
            </Select>
          </div>
        )}
        <div className="grid content-start gap-2">
          <Label htmlFor="amount">{t("formMainFields.montant")}</Label>
          <Input
            id="amount"
            type="number" inputMode="decimal"
            step="0.01"
            value={formData.amount}
            onChange={(e) => setFormData({ ...formData, amount: e.target.value })}
          />
          <FieldError ctx={ctx} field="amount" />
        </div>
      </div>
    </>
  )
}
