import { FormSection } from "@/components/forms/FormSection"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LogoPicker } from "@/components/ui/LogoPicker"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { isOneOf } from "@/lib/guards"
import { useTranslation } from "react-i18next"
import { TAX_WRAPPERS } from "./types"
import type { AccountsCtx } from "./useAccounts"

const FORM_TYPES = ["courant", "epargne", "investissement", "assurance_vie"] as const
const VALUATION_MODES = ["positions", "snapshot"] as const
const BANKS = ["Boursorama", "Fortuneo", "Société Générale", "BRED", "CIC", "Crédit Agricole", "LCL", "La Banque Postale", "Revolut", "N26"]

/** Saisie d'un compte, tout en texte (`taxWrapper` : « none » = aucune enveloppe). */
export interface AccountFormValues {
  name: string
  institution: string
  logo: string | null
  type: string
  currency: string
  valuationMode: (typeof VALUATION_MODES)[number]
  taxWrapper: string
  openedAt: string
  heldFor: string
  assetClass: string
  sector: string
  zone: string
  eurosPct: string
  investisPct: string
}

interface Props {
  /** Préfixe des `id` : les deux formulaires (création, modification) peuvent être montés ensemble. */
  idPrefix: string
  values: AccountFormValues
  onChange: (patch: Partial<AccountFormValues>) => void
  currencies: string[]
  suggestions: AccountsCtx["suggestions"]
}

/** Champs d'un compte : nom, type et banque visibles ; fiscalité, répartition et options en sections repliées. */
export function AccountFields({ idPrefix, values, onChange, currencies, suggestions }: Props) {
  const { t } = useTranslation("accounts")
  const { t: tc } = useTranslation("common")
  const id = (name: string) => `${idPrefix}-${name}`
  const { type } = values
  const invested = type === "investissement" || type === "assurance_vie"
  const wrapper = TAX_WRAPPERS.find((w) => w.value === values.taxWrapper)
  const allocation = [values.assetClass, values.sector, values.zone].filter(Boolean).join(" · ")

  const suggested = (name: "assetClass" | "sector" | "zone", label: string, placeholder: string, options: string[]) => (
    <div className="grid gap-2">
      <Label htmlFor={id(name)}>{label}</Label>
      <Input id={id(name)} placeholder={placeholder} value={values[name]} onChange={(e) => onChange({ [name]: e.target.value })} list={id(`${name}-list`)} />
      <datalist id={id(`${name}-list`)}>{options.map((o) => <option key={o} value={o} />)}</datalist>
    </div>
  )
  const percent = (name: "eurosPct" | "investisPct", label: string, example: number) => (
    <div className="grid gap-2">
      <Label htmlFor={id(name)}>{label}</Label>
      <Input id={id(name)} type="number" inputMode="decimal" min="0" max="100" placeholder={t("form.example", { value: example })} value={values[name]} onChange={(e) => onChange({ [name]: e.target.value })} />
    </div>
  )

  return (
    <div className="grid gap-4 py-2">
      <div className="grid gap-2">
        <Label htmlFor={id("name")}>{t("form.name")}</Label>
        <Input id={id("name")} placeholder={t("form.namePlaceholder")} value={values.name} onChange={(e) => onChange({ name: e.target.value })} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="grid gap-2">
          <Label htmlFor={id("type")}>{t("form.type")}</Label>
          <Select value={type} onValueChange={(v) => onChange({ type: v })}>
            <SelectTrigger id={id("type")}><SelectValue placeholder={t("form.typePlaceholder")} /></SelectTrigger>
            <SelectContent>
              {FORM_TYPES.map((v) => <SelectItem key={v} value={v}>{tc(`accountTypes.${v}`)}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="grid gap-2">
          <Label htmlFor={id("institution")}>{t("form.institution")}</Label>
          <Input id={id("institution")} placeholder={t("form.institutionPlaceholder")} value={values.institution} onChange={(e) => onChange({ institution: e.target.value })} list={id("institutions")} />
          <datalist id={id("institutions")}>{BANKS.map((bank) => <option key={bank} value={bank} />)}</datalist>
        </div>
      </div>

      {type !== "courant" && (
        <FormSection
          title={invested ? t("form.sectionTaxValuation") : t("form.sectionTax")}
          summary={wrapper ? t(`taxWrapper.${wrapper.value}`) : t("form.taxWrapperNone")}
        >
          <div className="grid gap-2">
            <Label htmlFor={id("tax_wrapper")}>{t("form.taxWrapper")}</Label>
            <Select value={values.taxWrapper} onValueChange={(v) => onChange({ taxWrapper: v })}>
              <SelectTrigger id={id("tax_wrapper")}><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="none">{t("form.taxWrapperNone")}</SelectItem>
                {TAX_WRAPPERS.map((w) => <SelectItem key={w.value} value={w.value}>{t(`taxWrapper.${w.value}`)}</SelectItem>)}
              </SelectContent>
            </Select>
            <p className="text-xs text-slate-500">{t("form.taxWrapperHint")}</p>
          </div>
          {wrapper && (
            <div className="grid gap-2">
              <Label htmlFor={id("opened_at")}>{t("form.openedAt")}</Label>
              <Input id={id("opened_at")} type="date" value={values.openedAt} onChange={(e) => onChange({ openedAt: e.target.value })} />
            </div>
          )}
          {invested && (
            <div className="grid gap-2">
              <Label htmlFor={id("valuation_mode")}>{t("form.valuation")}</Label>
              <Select value={values.valuationMode} onValueChange={(v) => { if (isOneOf(VALUATION_MODES, v)) onChange({ valuationMode: v }) }}>
                <SelectTrigger id={id("valuation_mode")}><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="positions">{t("form.valuationPositions")}</SelectItem>
                  <SelectItem value="snapshot">{t("form.valuationSnapshot")}</SelectItem>
                </SelectContent>
              </Select>
              <p className="text-xs text-slate-500">{t("form.valuationHint")}</p>
            </div>
          )}
        </FormSection>
      )}

      {type === "assurance_vie" && (
        <FormSection title={t("form.allocation")} summary={t("form.fundsHint")}>
          <div className="grid gap-4 sm:grid-cols-2">
            {percent("eurosPct", t("form.euroFunds"), 60)}
            {percent("investisPct", t("form.investedFunds"), 40)}
          </div>
        </FormSection>
      )}
      {type === "investissement" && (
        <FormSection title={t("form.allocation")} summary={allocation || t("form.allocationHint")}>
          {suggested("assetClass", t("form.assetClass"), t("form.assetClassPlaceholder"), suggestions.asset_classes)}
          {suggested("sector", t("form.sector"), t("form.sectorPlaceholder"), suggestions.sectors)}
          {suggested("zone", t("form.zone"), t("form.zonePlaceholder"), suggestions.geographic_zones)}
        </FormSection>
      )}

      <FormSection
        title={tc("disclosure.options")}
        summary={values.heldFor ? `${values.currency} · ${values.heldFor}` : t("form.optionsHint", { currency: values.currency })}
      >
        <div className="grid gap-2">
          <Label>{t("form.logo")}</Label>
          <LogoPicker value={values.logo} onChange={(logo) => onChange({ logo })} suggestFor={values.institution || values.name} />
        </div>
        <div className="grid gap-2">
          <Label htmlFor={id("currency")}>{t("shared.currency")}</Label>
          <Select value={values.currency} onValueChange={(v) => onChange({ currency: v })}>
            <SelectTrigger id={id("currency")}><SelectValue /></SelectTrigger>
            <SelectContent>{currencies.map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <div className="grid gap-2">
          <Label htmlFor={id("held_for")}>{t("form.heldFor")}</Label>
          <Input id={id("held_for")} maxLength={60} placeholder={t("form.heldForPlaceholder")} value={values.heldFor} onChange={(e) => onChange({ heldFor: e.target.value })} />
          <p className="text-xs text-slate-500">{t("form.heldForHint")}</p>
        </div>
      </FormSection>
    </div>
  )
}
