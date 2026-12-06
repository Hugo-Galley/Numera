/** Position attribuée à un tiers : sélecteur « Appartient à » d'une ligne de positions. */
import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { HoldingOwner } from "@/components/investments/HoldingsTable/HoldingOwner"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import type { PortfolioHolding } from "@/types/diversity"

const holding = (overrides: Partial<PortfolioHolding> = {}): PortfolioHolding => ({
  id: 5, account_id: 1, ticker: "CS.PA", asset_name: "AXA", quantity: 30, currency: "EUR", is_etf: false, ...overrides,
})

function servePut() {
  const bodies: Record<string, unknown>[] = []
  server.use(http.put(apiUrl("/holdings/5"), async ({ request }) => {
    bodies.push(await request.json() as Record<string, unknown>)
    return HttpResponse.json({})
  }))
  return bodies
}

describe("HoldingOwner", () => {
  it("attribue quelques parts à un tiers", async () => {
    const bodies = servePut()
    const onSaved = vi.fn()
    const { user } = renderWithProviders(<HoldingOwner holding={holding()} onSaved={onSaved} />, { auth: true })

    await user.click(screen.getByRole("button", { name: "Attribuer à quelqu'un" }))
    await user.type(screen.getByLabelText("Nom"), "Maman")
    await user.type(screen.getByLabelText(/Parts \(sur 30/), "10")
    await user.click(screen.getByRole("button", { name: "Enregistrer" }))

    expect(await screen.findByText("Position attribuée à Maman")).toBeInTheDocument()
    expect(bodies).toEqual([{ held_for: "Maman", held_for_quantity: 10 }])
    expect(onSaved).toHaveBeenCalled()
  })

  it("affiche le tiers et rend la position à soi", async () => {
    const bodies = servePut()
    const { user } = renderWithProviders(<HoldingOwner holding={holding({ held_for: "Maman", held_for_quantity: 10 })} onSaved={() => {}} />, { auth: true })

    await user.click(screen.getByRole("button", { name: "Maman · 10" }))
    await user.click(screen.getByRole("button", { name: "C'est à moi" }))

    expect(await screen.findByText("La position est de nouveau à toi")).toBeInTheDocument()
    expect(bodies).toEqual([{ held_for: null, held_for_quantity: null }])
  })
})
