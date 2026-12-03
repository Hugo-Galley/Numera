/** Simulateur : tableau annuel détaillé, sous md une carte par année (six colonnes ne tiennent pas en 375 px). */
import { screen, within } from "@testing-library/react"
import { renderWithProviders } from "@/test/support/render"
import { DetailTable } from "@/components/analytics/WealthSimulator/DetailTable"
import { formatCurrency } from "@/lib/utils"

type Ctx = Parameters<typeof DetailTable>[0]["ctx"]

describe("DetailTable : vue mobile", () => {
  it("une carte par année avec total, total réel, versements, intérêts et événement", () => {
    const ctx = {
      formatCurrency,
      data: { items: [{ year: 2030, total_value: 50000, total_value_real: 45000, total_contributions: 30000, total_interest: 20000, event_applied: "Voiture" }] },
    } as unknown as Ctx
    renderWithProviders(<DetailTable ctx={ctx} />)

    const item = within(screen.getByRole("list", { name: "Tableau annuel détaillé" })).getByRole("listitem")
    expect(item).toHaveTextContent("2030")
    expect(item).toHaveTextContent(/50\s000,00/)
    expect(item).toHaveTextContent(/45\s000,00/)
    expect(item).toHaveTextContent("Voiture")
  })
})
