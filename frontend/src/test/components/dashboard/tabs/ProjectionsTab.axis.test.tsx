/** Axe des montants de la projection : dans la devise du compte, comme les autres chiffres de l'onglet. */
import { partial } from "@/test/support/factories"
import { renderWithProviders } from "@/test/support/render"
import type { CashflowProjection } from "@/components/dashboard/types"
import { ProjectionsTab } from "@/components/dashboard/tabs/ProjectionsTab"

const axis = vi.hoisted(() => ({ format: null as ((value: number) => string) | null }))
vi.mock("recharts", async (original) => ({
  ...(await original<typeof import("recharts")>()),
  YAxis: ({ tickFormatter }: { tickFormatter: (value: number) => string }) => {
    axis.format = tickFormatter
    return null
  },
}))
vi.mock("@/components/analytics/ChartContainer", () => ({ ChartContainer: ({ children }: { children: React.ReactElement<{ children: React.ReactNode }> }) => <>{[children.props.children].flat().filter((c) => (c as React.ReactElement<{ tickFormatter?: unknown }>)?.props?.tickFormatter)}</> }))

it.each([["USD", "$"], ["EUR", "€"]])("projection en %s : graduations en %s", (currency, symbol) => {
  const projection = partial<CashflowProjection>({ points: [{ date: "2026-07-01T00:00:00", balance: 1000 }], events: [], projected_balance: 0, current_balance: 0, low_point: 0 })
  renderWithProviders(<ProjectionsTab projection={projection} displayCurrency={currency} />)

  expect(axis.format?.(45000)).toContain(symbol)
})
