import type { Benefit } from "./BenefitsSection"

/** Préréglages : remplissent organisme, texte du libellé et déclaration. */
export const PRESETS = {
  prime: { name: "Prime d'activité", organization: "CAF", match_pattern: "CAF", declaration_interval_months: "3" },
  apl: { name: "APL", organization: "CAF", match_pattern: "CAF", declaration_interval_months: "none" },
  other: { name: "", organization: "", match_pattern: "", declaration_interval_months: "none" },
}

export const emptyForm = () => ({
  name: "",
  organization: "",
  amount: "",
  payment_day: "5",
  match_pattern: "",
  account_id: "none",
  start_date: "",
  declaration_interval_months: "none",
  next_declaration_date: "",
  note: "",
  logo: null as string | null,
  auto_generate: true,
})

export type BenefitForm = ReturnType<typeof emptyForm>

export const formFrom = (b: Benefit): BenefitForm => ({
  name: b.name,
  organization: b.organization,
  amount: String(b.amount),
  payment_day: String(b.payment_day),
  match_pattern: b.match_pattern,
  account_id: b.account_id ? String(b.account_id) : "none",
  start_date: b.start_date ?? "",
  declaration_interval_months: b.declaration_interval_months ? String(b.declaration_interval_months) : "none",
  next_declaration_date: b.next_declaration_date ?? "",
  note: b.note ?? "",
  logo: b.logo,
  auto_generate: b.auto_generate,
})

export const parseAmount = (form: BenefitForm) => parseFloat(form.amount.replace(",", "."))

/** Étapes du formulaire, dans l'ordre ; en modification, `what` est visible et les deux autres sont des sections. */
export type BenefitStep = "what" | "payment" | "options"

/** Message (clé i18n) de ce qui manque dans une étape, `null` si elle est complète. */
export function missingIn(step: BenefitStep, form: BenefitForm) {
  if (step === "what" && (!form.name.trim() || !form.organization.trim() || !(parseAmount(form) > 0))) return "benefitDialog.nomOrganismeEtMontant"
  if (step === "payment" && form.match_pattern.trim().length < 2) return "benefitDialog.texteDuLibelleRequis"
  if (step === "payment" && form.auto_generate && form.account_id === "none") return "benefitDialog.choisissezLeCompteDeReception"
  if (step === "options" && form.declaration_interval_months !== "none" && !form.next_declaration_date) return "benefitDialog.indiquezLaDateDeLa"
  return null
}
