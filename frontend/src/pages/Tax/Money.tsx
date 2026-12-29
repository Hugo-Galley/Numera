import { formatCurrency } from "@/lib/utils"

export function Money({ value }: { value: number }) {
  return <span className="amount-blur whitespace-nowrap tabular-nums">{formatCurrency(value)}</span>
}
