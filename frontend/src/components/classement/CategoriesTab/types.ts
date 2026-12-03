import { COLOR_CHOICES } from "@/lib/chartPalette"

export const CATEGORY_TYPES = ["depense", "revenu", "neutre"] as const

export const COLOR_OPTIONS = COLOR_CHOICES

export type Category = {
  id: number
  name: string
  type: (typeof CATEGORY_TYPES)[number]
  icon?: string
  color?: string
  group?: string | null
  monthly_limit?: number | null
  annual_limit?: number | null
  archived?: boolean
}
