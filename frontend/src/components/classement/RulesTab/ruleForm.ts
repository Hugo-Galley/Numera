import type { ApiResponse } from "@/lib/api/types"
import type { RuleDirection } from "../RuleDirectionSelect"

export type Rule = ApiResponse<"/categorization-rules/", "get">[number]
export interface RuleCategory { id: number; name: string; type?: string; role?: string | null; archived?: boolean; color?: string | null }

export interface RuleForm {
  patterns: string[]
  /** Texte tapé mais pas encore ajouté : il compte à l'enregistrement. */
  draft: string
  merchant_name: string
  is_reimbursement: boolean
  category_id: number | null
  direction: RuleDirection
  transaction_type: string | null
  priority: number
}

export const EMPTY_RULE: RuleForm = {
  patterns: [], draft: "", merchant_name: "", is_reimbursement: false, category_id: null, direction: null, transaction_type: null, priority: 0,
}

export function formOf(rule: Rule): RuleForm {
  return {
    patterns: rule.patterns,
    draft: "",
    merchant_name: rule.merchant_name ?? "",
    is_reimbursement: rule.is_reimbursement ?? false,
    category_id: rule.category_id ?? null,
    direction: rule.direction ?? null,
    transaction_type: rule.transaction_type ?? null,
    priority: rule.priority ?? 0,
  }
}

/** Ajoute un texte, sauf s'il est vide ou déjà là (casse ignorée, comme la recherche dans le relevé). */
export function withPattern(patterns: string[], text: string): string[] {
  const value = text.trim()
  const known = patterns.some((p) => p.toLowerCase() === value.toLowerCase())
  return !value || known ? patterns : [...patterns, value]
}

/** Corps envoyé : un remboursement n'a ni catégorie, ni sens, ni type, même choisis avant de cocher. */
export function bodyOf(form: RuleForm) {
  const free = !form.is_reimbursement
  return {
    patterns: withPattern(form.patterns, form.draft),
    is_reimbursement: form.is_reimbursement,
    category_id: free ? form.category_id : null,
    merchant_name: form.merchant_name.trim() || null,
    direction: free ? form.direction : null,
    transaction_type: free ? form.transaction_type : null,
    priority: form.priority,
  }
}

/** Catégorie de remboursement que recevra un sens : la plus ancienne non archivée, comme côté serveur. */
export function reimbursementCategory(categories: RuleCategory[], type: "revenu" | "depense"): RuleCategory | undefined {
  return categories.filter((c) => c.role === "remboursement" && c.type === type && !c.archived).sort((a, b) => a.id - b.id)[0]
}
