import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Plus } from "lucide-react"
import { useTranslation } from "react-i18next"
import { AccountFields, type AccountFormValues } from "./AccountFields"
import type { AccountsCtx } from "./useAccounts"

/** Complément à 100 d'un pourcentage valide, `null` si la saisie n'en est pas un. */
function complement(value: string): string | null {
  const num = parseFloat(value)
  return num >= 0 && num <= 100 ? String(100 - num) : null
}

/** Dialogue de création d'un compte. */
export function CreateAccountDialog({ ctx }: { ctx: AccountsCtx }) {
  const { t } = useTranslation("accounts")
  const { t: tc } = useTranslation("common")
  const { CURRENCIES, handleCreateAccount, handleCreateAccountBusy, isDialogOpen, setIsDialogOpen, suggestions } = ctx

  const values: AccountFormValues = {
    name: ctx.newName, institution: ctx.newInstitution, logo: ctx.newLogo, type: ctx.newType, currency: ctx.newCurrency,
    valuationMode: ctx.newValuationMode, taxWrapper: ctx.newTaxWrapper, openedAt: ctx.newOpenedAt, heldFor: ctx.newHeldFor,
    assetClass: ctx.newAssetClass, sector: ctx.newSector, zone: ctx.newZone, eurosPct: ctx.newEurosPct, investisPct: ctx.newInvestisPct,
  }

  const onChange = (patch: Partial<AccountFormValues>) => {
    if (patch.name !== undefined) ctx.setNewName(patch.name)
    if (patch.institution !== undefined) ctx.setNewInstitution(patch.institution)
    if (patch.logo !== undefined) ctx.setNewLogo(patch.logo)
    if (patch.type !== undefined) {
      ctx.setNewType(patch.type)
      ctx.setNewValuationMode(patch.type === "assurance_vie" ? "snapshot" : "positions")
    }
    if (patch.currency !== undefined) ctx.setNewCurrency(patch.currency)
    if (patch.valuationMode !== undefined) ctx.setNewValuationMode(patch.valuationMode)
    if (patch.taxWrapper !== undefined) ctx.setNewTaxWrapper(patch.taxWrapper)
    if (patch.openedAt !== undefined) ctx.setNewOpenedAt(patch.openedAt)
    if (patch.heldFor !== undefined) ctx.setNewHeldFor(patch.heldFor)
    if (patch.assetClass !== undefined) ctx.setNewAssetClass(patch.assetClass)
    if (patch.sector !== undefined) ctx.setNewSector(patch.sector)
    if (patch.zone !== undefined) ctx.setNewZone(patch.zone)
    // Fonds euros et fonds investis se complètent à 100 %
    if (patch.eurosPct !== undefined) {
      ctx.setNewEurosPct(patch.eurosPct)
      const rest = complement(patch.eurosPct)
      if (rest !== null) ctx.setNewInvestisPct(rest)
    }
    if (patch.investisPct !== undefined) {
      ctx.setNewInvestisPct(patch.investisPct)
      const rest = complement(patch.investisPct)
      if (rest !== null) ctx.setNewEurosPct(rest)
    }
  }

  return (
    <Dialog open={isDialogOpen} onOpenChange={setIsDialogOpen}>
      <DialogTrigger asChild>
        <Button className="bg-slate-900 text-white hover:bg-slate-800 w-full sm:w-auto">
          <Plus className="mr-2 h-4 w-4" /> {t("form.addAccount")}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("form.newTitle")}</DialogTitle>
          <DialogDescription>{t("form.newSubtitle")}</DialogDescription>
        </DialogHeader>
        <AccountFields idPrefix="new" values={values} onChange={onChange} currencies={CURRENCIES} suggestions={suggestions} />
        <DialogFooter>
          <Button variant="outline" onClick={() => setIsDialogOpen(false)}>{tc("actions.cancel")}</Button>
          <Button onClick={() => handleCreateAccount()} disabled={handleCreateAccountBusy} className="bg-slate-900 text-white">{handleCreateAccountBusy ? t("form.creating") : t("form.create")}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
