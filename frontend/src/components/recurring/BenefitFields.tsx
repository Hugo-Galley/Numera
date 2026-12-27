import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LogoPicker } from "@/components/ui/LogoPicker"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { PRESETS, type BenefitForm } from "./benefitForm"

export interface AccountOption {
  id: number
  name: string
}

interface GroupProps {
  form: BenefitForm
  set: (patch: Partial<BenefitForm>) => void
}

/** L'aide elle-même : préréglages (création), nom, organisme, montant. */
export function BenefitWhat({ form, set, presets }: GroupProps & { presets: boolean }) {
  const { t } = useTranslation("recurring")
  return (
    <>
      {presets && (
        <div className="flex flex-wrap gap-2">
          {(["prime", "apl", "other"] as const).map((key) => (
            <Button key={key} type="button" variant="outline" size="sm" className="h-10 rounded-full md:h-8" onClick={() => set(PRESETS[key])}>
              {key === "other" ? t("benefitDialog.autreAide") : PRESETS[key].name}
            </Button>
          ))}
        </div>
      )}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id="ben-name" label={t("benefitDialog.nom")} placeholder={t("benefitDialog.exPrimeDActivite")} value={form.name} onChange={(v) => set({ name: v })} />
        <Field id="ben-org" label={t("benefitDialog.organisme")} placeholder={t("benefitDialog.cafCpamMsa")} value={form.organization} onChange={(v) => set({ organization: v })} />
      </div>
      <Field id="ben-amount" label={t("benefitDialog.montantMensuel")} placeholder="250" inputMode="decimal" value={form.amount} onChange={(v) => set({ amount: v })} />
    </>
  )
}

/** Le versement : compte, jour, libellé bancaire à reconnaître, entrée automatique. */
export function BenefitPayment({ form, set, accounts }: GroupProps & { accounts: AccountOption[] }) {
  const { t } = useTranslation("recurring")
  return (
    <>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="grid gap-2">
          <Label htmlFor="benefit-dialog-1">{t("benefitDialog.compteDeReception")}</Label>
          <Select value={form.account_id} onValueChange={(v) => set({ account_id: v })}>
            <SelectTrigger id="benefit-dialog-1"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="none">{t("benefitDialog.tousLesComptes")}</SelectItem>
              {accounts.map((a) => <SelectItem key={a.id} value={String(a.id)}>{a.name}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <Field id="ben-day" label={t("benefitDialog.jourDeVersement")} placeholder="5" inputMode="numeric" value={form.payment_day} onChange={(v) => set({ payment_day: v })} />
      </div>
      <Field id="ben-pattern" label={t("benefitDialog.texteDuLibelleBancaire")} placeholder={t("benefitDialog.exCaf")} value={form.match_pattern} onChange={(v) => set({ match_pattern: v })} />
      <div className="flex items-center gap-2">
        <Checkbox id="ben-generate" checked={form.auto_generate} onCheckedChange={(v) => set({ auto_generate: v === true })} />
        <Label htmlFor="ben-generate">{t("benefitDialog.ajouterLEntreeChaqueMois")}</Label>
      </div>
    </>
  )
}

/** Déclaration périodique, puis détails facultatifs. */
export function BenefitDeclaration({ form, set }: GroupProps) {
  const { t } = useTranslation("recurring")
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <div className="grid gap-2">
        <Label htmlFor="benefit-dialog-2">{t("benefitDialog.declaration")}</Label>
        <Select value={form.declaration_interval_months} onValueChange={(v) => set({ declaration_interval_months: v })}>
          <SelectTrigger id="benefit-dialog-2"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="none">{t("benefitDialog.aucune")}</SelectItem>
            <SelectItem value="1">{t("benefitDialog.mensuelle")}</SelectItem>
            <SelectItem value="3">{t("benefitDialog.trimestrielle")}</SelectItem>
            <SelectItem value="12">{t("benefitDialog.annuelle")}</SelectItem>
          </SelectContent>
        </Select>
      </div>
      {form.declaration_interval_months !== "none" && (
        <Field id="ben-decl" label={t("benefitDialog.prochaineDeclaration")} type="date" value={form.next_declaration_date} onChange={(v) => set({ next_declaration_date: v })} />
      )}
    </div>
  )
}

/** Logo, date de début et note. */
export function BenefitExtras({ form, set }: GroupProps) {
  const { t } = useTranslation("recurring")
  return (
    <>
      <div className="grid gap-2">
        <Label>{t("benefitDialog.logo")}</Label>
        <LogoPicker value={form.logo} suggestFor={form.organization || form.name} onChange={(logo) => set({ logo })} />
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id="ben-start" label={t("benefitDialog.percueDepuis")} type="date" value={form.start_date} onChange={(v) => set({ start_date: v })} />
        <Field id="ben-note" label={t("benefitDialog.note")} placeholder={t("benefitDialog.facultatif")} value={form.note} onChange={(v) => set({ note: v })} />
      </div>
    </>
  )
}

interface FieldProps {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
  type?: string
  inputMode?: "decimal" | "numeric"
}

function Field({ id, label, value, onChange, placeholder, type, inputMode }: FieldProps) {
  return (
    <div className="grid gap-2">
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} type={type} inputMode={inputMode} placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}
