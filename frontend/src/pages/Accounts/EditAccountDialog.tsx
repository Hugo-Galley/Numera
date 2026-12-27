import { isOneOf } from "@/lib/guards"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { useTranslation } from "react-i18next"
import { AccountFields, type AccountFormValues } from "./AccountFields"
import { EDITABLE_ACCOUNT_TYPES, TAX_WRAPPER_VALUES, type Account } from "./types"
import type { AccountsCtx } from "./useAccounts"

const toValues = (account: Account): AccountFormValues => ({
  name: account.name,
  institution: account.institution ?? "",
  logo: account.logo || null,
  type: account.type,
  currency: account.currency,
  valuationMode: account.valuation_mode ?? (account.type === "assurance_vie" ? "snapshot" : "positions"),
  taxWrapper: account.tax_wrapper ?? "none",
  openedAt: account.opened_at ?? "",
  heldFor: account.held_for ?? "",
  assetClass: account.asset_class ?? "",
  sector: account.sector ?? "",
  zone: account.geographic_zone ?? "",
  eurosPct: account.fonds_euros_pct != null ? String(account.fonds_euros_pct) : "",
  investisPct: account.fonds_investis_pct != null ? String(account.fonds_investis_pct) : "",
})

/** Pourcentage saisi (vide = 0) et son complément à 100. */
function split(value: string): [number | undefined, number] {
  const num = value === "" ? 0 : parseFloat(value)
  return Number.isNaN(num) ? [undefined, 0] : [num, Math.max(0, Math.min(100, 100 - num))]
}

function applyPatch(account: Account, patch: Partial<AccountFormValues>): Account {
  const next = { ...account }
  if (patch.name !== undefined) next.name = patch.name
  if (patch.institution !== undefined) next.institution = patch.institution
  if (patch.logo !== undefined) next.logo = patch.logo
  if (patch.type !== undefined && isOneOf(EDITABLE_ACCOUNT_TYPES, patch.type)) next.type = patch.type
  if (patch.currency !== undefined) next.currency = patch.currency
  if (patch.valuationMode !== undefined) next.valuation_mode = patch.valuationMode
  if (patch.taxWrapper !== undefined) next.tax_wrapper = isOneOf(TAX_WRAPPER_VALUES, patch.taxWrapper) ? patch.taxWrapper : null
  if (patch.openedAt !== undefined) next.opened_at = patch.openedAt || null
  if (patch.heldFor !== undefined) next.held_for = patch.heldFor
  if (patch.assetClass !== undefined) next.asset_class = patch.assetClass
  if (patch.sector !== undefined) next.sector = patch.sector
  if (patch.zone !== undefined) next.geographic_zone = patch.zone
  if (patch.eurosPct !== undefined) [next.fonds_euros_pct, next.fonds_investis_pct] = split(patch.eurosPct)
  if (patch.investisPct !== undefined) [next.fonds_investis_pct, next.fonds_euros_pct] = split(patch.investisPct)
  return next
}

/** Dialogue de modification d'un compte. */
export function EditAccountDialog({ ctx }: { ctx: AccountsCtx }) {
  const { t } = useTranslation("accounts")
  const { t: tc } = useTranslation("common")
  const { CURRENCIES, editingAccount, handleUpdateAccount, handleUpdateAccountBusy, isEditDialogOpen, setEditingAccount, setIsEditDialogOpen, suggestions } = ctx
  return (
    <Dialog open={isEditDialogOpen} onOpenChange={setIsEditDialogOpen}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("form.editTitle")}</DialogTitle>
          <DialogDescription>{t("form.editSubtitle")}</DialogDescription>
        </DialogHeader>
        {editingAccount && (
          <AccountFields
            idPrefix="edit"
            values={toValues(editingAccount)}
            onChange={(patch) => setEditingAccount(applyPatch(editingAccount, patch))}
            currencies={CURRENCIES}
            suggestions={suggestions}
          />
        )}
        <DialogFooter>
          <Button variant="outline" onClick={() => setIsEditDialogOpen(false)}>{tc("actions.cancel")}</Button>
          <Button onClick={() => handleUpdateAccount()} disabled={handleUpdateAccountBusy} className="bg-slate-900 text-white">{handleUpdateAccountBusy ? tc("actions.saving") : tc("actions.save")}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
