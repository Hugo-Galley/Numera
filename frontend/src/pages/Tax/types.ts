import i18n from "i18next"
import type { ApiResponse } from "@/lib/api/types"

export type TaxOverview = ApiResponse<"/tax/overview", "get">
export type AnnualReport = ApiResponse<"/tax/annual-report", "get">
export type WrapperCard = TaxOverview["wrappers"][number]
export type TaxSettings = TaxOverview["settings"]
export type WrapperSuggestion = NonNullable<TaxOverview["suggestions"]>[number]
export type RuleFigure = NonNullable<TaxOverview["rules"]["figures"]>[number]
export type Kind = WrapperCard["kind"]

export const KIND_LABELS: Record<Kind, string> = {
  pea: "PEA",
  per: "PER",
  cto: "CTO",
  get assurance_vie() { return i18n.t("misc.wrapperAV", { ns: "tax" }) },
  livret_a: "Livret A",
  livret_jeune: "Livret Jeune",
  pee: "PEE",
  ldds: "LDDS",
  lep: "LEP",
}

export const TMI_OPTIONS = [0, 11, 30, 41, 45]
