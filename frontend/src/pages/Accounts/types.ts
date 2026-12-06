

/** Types d'un compte (un crédit se modifie avec son prêt, mais reste un type valide). */
export const EDITABLE_ACCOUNT_TYPES = ["courant", "epargne", "investissement", "assurance_vie", "credit"] as const

export type Account = {
  id: number
  name: string
  type: (typeof EDITABLE_ACCOUNT_TYPES)[number]
  currency: string
  active: boolean
  asset_class?: string
  sector?: string
  geographic_zone?: string
  institution?: string
  logo?: string | null
  is_main?: boolean
  fonds_euros_pct?: number
  fonds_investis_pct?: number
  valuation_mode?: "positions" | "snapshot"
  tax_wrapper?: "pea" | "per" | "cto" | "assurance_vie" | "livret_a" | "livret_jeune" | "pee" | "ldds" | "lep" | null
  opened_at?: string | null
  held_for?: string | null
  third_party_balance?: number  // part du solde détenue pour des tiers (positions attribuées)
  balance?: number
}

export const TAX_WRAPPERS = [
  { value: "pea" },
  { value: "per" },
  { value: "cto" },
  { value: "assurance_vie" },
  { value: "livret_a" },
  { value: "livret_jeune" },
  { value: "ldds" },
  { value: "lep" },
  { value: "pee" },
] as const

export type TaxWrapper = (typeof TAX_WRAPPERS)[number]["value"]
export const TAX_WRAPPER_VALUES: TaxWrapper[] = TAX_WRAPPERS.map((w) => w.value)
