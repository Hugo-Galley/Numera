/** Graphique du simulateur, seul : quels commutateurs sont proposés et ce qu'ils déclenchent. */
import { screen } from "@testing-library/react"
import { renderWithProviders } from "@/test/support/render"
import { partial } from "@/test/support/partial"
import { SimulatorChart } from "@/components/analytics/WealthSimulator/SimulatorChart"
import type { WealthSimulatorCtx } from "@/components/analytics/WealthSimulator/useWealthSimulator"

function setup(overrides: Partial<WealthSimulatorCtx> = {}) {
  const setShowInflationAdjusted = vi.fn()
  const setShowMonteCarlo = vi.fn()
  const ctx = partial<WealthSimulatorCtx>({
    CustomTooltip: () => null,
    data: partial<WealthSimulatorCtx["data"]>({ items: [] }),
    isVolatile: false,
    params: partial<WealthSimulatorCtx["params"]>({ inflation_rate_pct: 2 }),
    showInflationAdjusted: false,
    showMonteCarlo: false,
    setShowInflationAdjusted,
    setShowMonteCarlo,
    ...overrides,
  })
  const view = renderWithProviders(<SimulatorChart ctx={ctx} />)
  return { ...view, setShowInflationAdjusted, setShowMonteCarlo }
}

describe("SimulatorChart", () => {
  it("affiche le titre et l'avertissement sur la nature des projections", () => {
    setup()

    expect(screen.getByRole("heading", { name: "Courbe de projection patrimoniale" })).toBeInTheDocument()
    expect(screen.getByText(/ne présagent pas de la performance future/)).toBeInTheDocument()
  })

  it("sans volatilité, seul « Ajuster inflation » est proposé et il bascule la vue", async () => {
    const { user, setShowInflationAdjusted } = setup()

    expect(screen.queryByRole("switch", { name: "Montrer scénarios" })).not.toBeInTheDocument()
    await user.click(screen.getByRole("switch", { name: "Ajuster inflation" }))

    expect(setShowInflationAdjusted).toHaveBeenCalledWith(true)
  })

  it("inflation nulle : pas de commutateur d'inflation", () => {
    setup({ params: partial<WealthSimulatorCtx["params"]>({ inflation_rate_pct: 0 }) })

    expect(screen.queryByRole("switch", { name: "Ajuster inflation" })).not.toBeInTheDocument()
  })

  it("avec volatilité, les scénarios Monte Carlo s'activent et se désactivent", async () => {
    const { user, setShowMonteCarlo } = setup({ isVolatile: true, showMonteCarlo: true })

    const toggle = screen.getByRole("switch", { name: "Montrer scénarios" })
    expect(toggle).toBeChecked()
    await user.click(toggle)

    expect(setShowMonteCarlo).toHaveBeenCalledWith(false)
  })
})
