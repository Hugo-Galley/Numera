import { PortfolioHolding } from "@/types/diversity"

export const TYPE_FILTERS = ["all", "action", "etf"] as const
export type TypeFilter = (typeof TYPE_FILTERS)[number]
export const PERF_FILTERS = ["all", "gain", "loss"] as const
export type PerfFilter = (typeof PERF_FILTERS)[number]

export interface HoldingsTableProps {
  accountId: number
  accountName: string
  holdings: PortfolioHolding[]
  onRefresh: () => void
  onAddDividend?: (holding: PortfolioHolding) => void
}
