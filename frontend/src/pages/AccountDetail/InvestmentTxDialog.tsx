import { isOneOf } from "@/lib/guards"
import { useTranslation } from "react-i18next"
import { FormSection } from "@/components/forms/FormSection"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Plus } from "lucide-react"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { InvestmentTxOptions, InvestmentTxSecurity } from "./InvestmentTxFields"
import type { AccountDetailView } from "./useAccountDetail"

const INV_TX_TYPES = ["versement", "retrait", "dividende", "achat", "vente", "frais"] as const

/** Dialogue des flux d'un compte d'investissement (versement, retrait, achat, vente, dividende, frais). */
export function InvestmentTxDialog({ ctx }: { ctx: AccountDetailView }) {
  const { t } = useTranslation("accountDetail")
  const { editInvTxId, handleCreateInvestmentTransaction, handleCreateInvestmentTransactionBusy, invTxAmount, invTxCurrency, invTxDate, invTxOpen, invTxTicker, invTxType, resetInvTxForm, setInvTxAmount, setInvTxCurrency, setInvTxDate, setInvTxOpen, setInvTxType } = ctx
  // Achat, vente et dividende portent sur un titre ; pour un versement, un retrait ou des frais il est facultatif
  const needsSecurity = invTxType === "achat" || invTxType === "vente" || invTxType === "dividende"
  return (
    <>
      <Dialog open={invTxOpen} onOpenChange={(open) => { if (!open) { setInvTxOpen(false); resetInvTxForm(); } else { setInvTxOpen(true); } }}>
        <DialogTrigger asChild>
          <Button variant="outline" size="sm">
            <Plus className="h-4 w-4 mr-2" /> {t("investmentTxDialog.versementRetrait")}
          </Button>
        </DialogTrigger>
        <DialogContent className="max-sm:[&_input]:text-base sm:max-w-[425px] max-h-[calc(100dvh-2*max(1rem,env(safe-area-inset-top)))] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="text-2xl font-bold">{editInvTxId ? t("investmentTxDialog.modifierLeFlux") : t("investmentTxDialog.fluxDInvestissement")}</DialogTitle>
            <DialogDescription>{t("investmentTxDialog.enregistrezUnMouvementDeFonds")}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-5 py-4 sm:gap-6 sm:py-6">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="grid min-w-0 gap-2">
                <Label htmlFor="investment-tx-dialog-1" className="text-xs uppercase tracking-wider font-bold text-slate-500">{t("investmentTxDialog.date")}</Label>
                <Input id="investment-tx-dialog-1" type="datetime-local" value={invTxDate} onChange={(e) => setInvTxDate(e.target.value)} className="min-w-0 bg-slate-50 border-slate-200" />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="investment-tx-dialog-2" className="text-xs uppercase tracking-wider font-bold text-slate-500">{t("investmentTxDialog.type")}</Label>
                <Select value={invTxType} onValueChange={(v) => { if (isOneOf(INV_TX_TYPES, v)) setInvTxType(v) }}>
                  <SelectTrigger id="investment-tx-dialog-2" className="bg-slate-50 border-slate-200"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="versement">{t("investmentTxDialog.versement")}</SelectItem>
                    <SelectItem value="retrait">{t("investmentTxDialog.retrait")}</SelectItem>
                    <SelectItem value="dividende">{t("investmentTxDialog.dividendeGain")}</SelectItem>
                    <SelectItem value="achat">{t("investmentTxDialog.achatDeTitres")}</SelectItem>
                    <SelectItem value="vente">{t("investmentTxDialog.venteDeTitres")}</SelectItem>
                    <SelectItem value="frais">{t("investmentTxDialog.frais")}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="grid gap-2">
                <Label htmlFor="ival" className="text-xs uppercase tracking-wider font-bold text-slate-500">{t("investmentTxDialog.montant")}</Label>
                <Input id="ival" type="number" inputMode="decimal" step="0.01" value={invTxAmount} onChange={(e) => setInvTxAmount(e.target.value)} placeholder="0.00" className="bg-slate-50 border-slate-200 font-bold text-lg" />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="icurrency" className="text-xs uppercase tracking-wider font-bold text-slate-500">{t("investmentTxDialog.devise")}</Label>
                <Select value={invTxCurrency} onValueChange={setInvTxCurrency}>
                  <SelectTrigger id="icurrency" className="bg-slate-50 border-slate-200"><SelectValue placeholder={t("investmentTxDialog.devise")} /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="EUR">{t("investmentTxDialog.eur")}</SelectItem>
                    <SelectItem value="USD">{t("investmentTxDialog.usd")}</SelectItem>
                    <SelectItem value="GBP">{t("investmentTxDialog.gbp")}</SelectItem>
                    <SelectItem value="CHF">{t("investmentTxDialog.chfChf")}</SelectItem>
                    <SelectItem value="JPY">{t("investmentTxDialog.jpy")}</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            {needsSecurity ? (
              <InvestmentTxSecurity ctx={ctx} />
            ) : (
              <FormSection title={t("investmentTxDialog.sectionSecurity")} summary={invTxTicker || t("investmentTxDialog.optionnel2")}>
                <InvestmentTxSecurity ctx={ctx} />
              </FormSection>
            )}

            <InvestmentTxOptions ctx={ctx} />
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => { setInvTxOpen(false); resetInvTxForm(); }}>{t("investmentTxDialog.annuler")}</Button>
            <Button onClick={() => handleCreateInvestmentTransaction()} disabled={handleCreateInvestmentTransactionBusy} className="bg-slate-900 text-white shadow-lg">{handleCreateInvestmentTransactionBusy ? t("investmentTxDialog.enregistrement") : t("investmentTxDialog.confirmer")}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
