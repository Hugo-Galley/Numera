import { COLOR_CHOICES } from "@/lib/chartPalette"

export const CATEGORY_TYPES = ["depense", "revenu", "neutre"] as const

/** Ce que la catégorie représente dans les calculs (`domain/category_roles.py`) ; aucun = catégorie normale. */
export const CATEGORY_ROLES = ["investissement", "epargne", "abonnement", "salaire", "interets", "remboursement"] as const
export type CategoryRole = (typeof CATEGORY_ROLES)[number]

export const COLOR_OPTIONS = COLOR_CHOICES

export type Category = {
  id: number
  name: string
  type: (typeof CATEGORY_TYPES)[number]
  icon?: string
  color?: string
  group_id?: number | null
  /** Nom du groupe, en lecture seule. */
  group?: string | null
  role?: CategoryRole | null
  monthly_limit?: number | null
  annual_limit?: number | null
  archived?: boolean
}

export type CategoryGroup = {
  id: number
  name: string
  color: string | null
  position: number
}
