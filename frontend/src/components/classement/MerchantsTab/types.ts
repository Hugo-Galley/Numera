import { COLOR_CHOICES } from "@/lib/chartPalette"


export type MerchantAlias = {
  id: number
  merchant_id: number
  label: string
}

export type Merchant = {
  id: number
  name: string
  category_id: number | null
  icon: string | null
  color: string | null
  aliases: MerchantAlias[]
}

export type Category = {
  id: number
  name: string
  color?: string
}

export type Suggestion = {
  label: string
  count: number
}

export const COLOR_OPTIONS = COLOR_CHOICES
