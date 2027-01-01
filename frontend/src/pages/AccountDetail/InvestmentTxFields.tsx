import { useTranslation } from "react-i18next"
import { FormSection } from "@/components/forms/FormSection"
import { AssetAllocationFields } from "@/components/investments/AssetAllocationFields"
import { SecuritySearchInput } from "@/components/investments/SecuritySearchInput"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { formatCurrency, formatRate } from "@/lib/utils"
import type { AccountDetailView } from "./useAccountDetail"

/** Titre de l'opération : recherche, parts et prix. Un dividende ne demande des parts que s'il est réinvesti. */
export function InvestmentTxSecurity({ ctx }: { ctx: AccountDetailView }) {
  const { t } = useTranslation("accountDetail")
  const { invTxAmount, invTxIsin, invTxNote, invTxQuantity, invTxReinvested, invTxTicker, invTxType, invTxUnitPrice, setInvTxAmount, setInvTxAssetClass, setInvTxIsin, setInvTxNote, setInvTxQuantity, setInvTxReinvested, setInvTxTicker, setInvTxUnitPrice } = ctx
  const showQuantity = invTxType !== "dividende" || invTxReinvested || !!invTxQuantity
  return (
    <div className="grid gap-3">
      <SecuritySearchInput
        ticker={invTxTicker}
        isin={invTxIsin}
        name={invTxNote}
        unitPrice={invTxUnitPrice}
        onSelectAsset={(asset) => {
          setInvTxTicker(asset.symbol)
          if (asset.isin) setInvTxIsin(asset.isin)
          if (!invTxNote) setInvTxNote(asset.name)
          if (asset.price_eur || asset.price) {
            const p = (asset.price_eur || asset.price)!.toString()
            setInvTxUnitPrice(p)
            if (invTxType !== "dividende") {
              if (invTxQuantity) {
                setInvTxAmount((Number(invTxQuantity) * Number(p)).toFixed(2))
              } else if (invTxAmount && Number(p) > 0) {
                setInvTxQuantity((Number(invTxAmount) / Number(p)).toFixed(4))
              }
            }
          }
          if (asset.type === "ETF") setInvTxAssetClass("ETF")
          else if (asset.type) setInvTxAssetClass("Actions")
        }}
        onChangeTicker={(t) => setInvTxTicker(t)}
        onChangeIsin={(isin) => setInvTxIsin(isin)}
        onChangeName={(name) => setInvTxNote(name)}
      />

      {invTxType === "dividende" && (
        <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
          <input
            type="checkbox"
            checked={invTxReinvested}
            onChange={(e) => setInvTxReinvested(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300"
          />
          {t("investmentTxDialog.dividendeReinvestiAchatDeParts")}
        </label>
      )}
      {showQuantity && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="grid gap-1">
            <Label htmlFor="investment-tx-dialog-3" className="text-xs font-medium">{invTxType === "dividende" ? t("investmentTxDialog.partsRecuesSiReinvesti") : t("investmentTxDialog.nbDeParts")}</Label>
            <Input id="investment-tx-dialog-3"
              type="number" inputMode="decimal"
              step="any"
              min="0"
              placeholder={t("investmentTxDialog.ex2")}
              value={invTxQuantity}
              onChange={(e) => {
                const q = e.target.value
                setInvTxQuantity(q)
                if (q && invTxUnitPrice) {
                  setInvTxAmount((Number(q) * Number(invTxUnitPrice)).toFixed(2))
                }
              }}
              className="bg-slate-50 border-slate-200 text-xs font-mono"
            />
          </div>
          {invTxType !== "dividende" && (
          <div className="grid gap-1">
            <Label htmlFor="investment-tx-dialog-4" className="text-xs font-medium">{t("shared.prixUnitaire")}</Label>
            <Input id="investment-tx-dialog-4"
              type="number" inputMode="decimal"
              step="any"
              min="0"
              placeholder={t("investmentTxDialog.cours")}
              value={invTxUnitPrice}
              onChange={(e) => {
                const p = e.target.value
                setInvTxUnitPrice(p)
                if (p && invTxQuantity) {
                  setInvTxAmount((Number(invTxQuantity) * Number(p)).toFixed(2))
                }
              }}
              className="bg-slate-50 border-slate-200 text-xs font-mono"
            />
          </div>
          )}
        </div>
      )}
      {invTxTicker && invTxQuantity && invTxType !== "dividende" && invTxType !== "frais" && (
        <p className="text-[0.6875rem] text-emerald-600 font-medium">
          ✓ Mettra à jour automatiquement ta position {invTxTicker.toUpperCase()} ({invTxType === "retrait" || invTxType === "vente" ? "-" : "+"}{invTxQuantity} parts).
        </p>
      )}
    </div>
  )
}

/** Ce qui est facultatif, replié : frais, cours de référence, retenue, note, puis répartition de l'actif. */
export function InvestmentTxOptions({ ctx }: { ctx: AccountDetailView }) {
  const { t } = useTranslation("accountDetail")
  const { t: tc } = useTranslation("common")
  const { invTxAssetClass, invTxCurrency, invTxFees, invTxNote, invTxReferencePrice, invTxSector, invTxType, invTxUnitPrice, invTxWithholding, invTxZone, setInvTxAssetClass, setInvTxFees, setInvTxNote, setInvTxReferencePrice, setInvTxSector, setInvTxWithholding, setInvTxZone, suggestions } = ctx
  // Pourcentage de décote : seul calcul d'affichage, l'économie en euros vient du backend (plus-value latente)
  const paid = Number(invTxUnitPrice)
  const reference = Number(invTxReferencePrice)
  const discountPct = invTxType === "achat" && paid > 0 && reference > paid ? (1 - paid / reference) * 100 : null
  const trade = invTxType === "achat" || invTxType === "vente"
  const summary = [
    trade && Number(invTxFees) > 0 && t("investmentTxDialog.feesSummary", { amount: formatCurrency(Number(invTxFees), invTxCurrency) }),
    discountPct !== null && t("investmentTxDialog.discountPct", { pct: formatRate(discountPct, 2) }),
    invTxType === "dividende" && Number(invTxWithholding) > 0 && t("investmentTxDialog.withholdingSummary", { amount: formatCurrency(Number(invTxWithholding), invTxCurrency) }),
    invTxNote,
  ].filter(Boolean).join(" · ")
  const hint = trade ? t("investmentTxDialog.optionsHintTrade") : invTxType === "dividende" ? t("investmentTxDialog.optionsHintDividend") : t("investmentTxDialog.note")
  return (
    <>
      <FormSection title={tc("disclosure.options")} summary={summary || hint}>
        {(invTxType === "achat" || invTxType === "vente") && (
          <div className="grid gap-1">
            <Label htmlFor="investment-tx-dialog-6" className="text-xs font-medium">Frais de courtage ({invTxCurrency})</Label>
            <Input id="investment-tx-dialog-6"
              type="number" inputMode="decimal"
              step="any"
              min="0"
              placeholder="0.00"
              value={invTxFees}
              onChange={(e) => setInvTxFees(e.target.value)}
              className="bg-slate-50 border-slate-200 text-xs font-mono"
            />
            <p className="text-[0.6875rem] text-slate-500">{t("investmentTxDialog.inclusDansLePruLe")}</p>
          </div>
        )}
        {invTxType === "achat" && (
        <div className="grid gap-1">
          <Label htmlFor="inv-reference-price" className="text-xs font-medium">{t("investmentTxDialog.referencePrice")}</Label>
          <Input
            id="inv-reference-price"
            type="number" inputMode="decimal"
            step="any"
            min="0"
            placeholder={t("investmentTxDialog.referencePricePlaceholder")}
            value={invTxReferencePrice}
            onChange={(e) => setInvTxReferencePrice(e.target.value)}
            className="bg-slate-50 border-slate-200 text-xs font-mono"
          />
          <p className="text-[0.6875rem] text-slate-500">
            {discountPct !== null
              ? t("investmentTxDialog.discountPct", { pct: formatRate(discountPct, 2) })
              : t("investmentTxDialog.referencePriceHint")}
          </p>
        </div>
        )}
        {invTxType === "dividende" && (
          <div className="grid gap-1">
            <Label htmlFor="investment-tx-dialog-5" className="text-xs font-medium">Retenue à la source ({invTxCurrency}, optionnel)</Label>
            <Input id="investment-tx-dialog-5"
              type="number" inputMode="decimal"
              step="any"
              min="0"
              placeholder="0.00"
              value={invTxWithholding}
              onChange={(e) => setInvTxWithholding(e.target.value)}
              className="bg-white border-slate-200 text-xs font-mono"
            />
            <p className="text-[0.6875rem] text-slate-500">{t("investmentTxDialog.leMontantSaisiPlusHaut")} <strong>{t("investmentTxDialog.netRecu")}</strong>{t("investmentTxDialog.commeDansLAppliDe")}</p>
          </div>
        )}
        <div className="grid gap-2">
          <Label htmlFor="inote" className="text-xs uppercase tracking-wider font-bold text-slate-500">{t("investmentTxDialog.note")}</Label>
          <Input id="inote" value={invTxNote} onChange={(e) => setInvTxNote(e.target.value)} placeholder={t("investmentTxDialog.optionnel")} className="bg-slate-50 border-slate-200" />
        </div>
      </FormSection>
      <AssetAllocationFields
        assetClass={invTxAssetClass} sector={invTxSector} zone={invTxZone}
        onAssetClass={setInvTxAssetClass} onSector={setInvTxSector} onZone={setInvTxZone}
        suggestions={suggestions}
      />
    </>
  )
}
