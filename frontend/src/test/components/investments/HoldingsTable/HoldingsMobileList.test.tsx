/** Liste mobile des positions : une carte par titre, actions par libellé accessible, édition du PRU au doigt. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import type { PortfolioHolding } from "@/types/diversity"
import { HoldingsTable } from "@/components/investments/HoldingsTable"

const holding = (overrides: Partial<PortfolioHolding> = {}): PortfolioHolding => ({
  id: 1, account_id: 5, ticker: "CW8.PA", isin: "LU1681043599", asset_name: "Amundi MSCI World", quantity: 12.5,
  buy_price_avg: 480, currency: "EUR", current_price: 520.4, current_price_eur: 520.4, current_value_eur: 6505,
  total_invested_eur: 6000, gain_eur: 505, gain_pct: 8.42, is_etf: true, etf_profile_id: 9, ...overrides,
})
const air = holding({ id: 2, ticker: "AI.PA", isin: "FR0000120073", asset_name: "Air Liquide", quantity: 3, is_etf: false,
  etf_profile_id: undefined, current_value_eur: 540.3, total_invested_eur: 600, gain_eur: -59.7, gain_pct: -9.95,
  buy_price_avg: undefined, pays_dividends: true, dividends_received_eur: 12.4, total_return_eur: -47.3, total_return_pct: -7.88 })
const fund = holding({ id: 3, ticker: "0P0001.F", isin: "FR0014001FD5", asset_name: "Fonds Monde", etf_profile_id: undefined })

function setup(holdings = [holding(), air, fund]) {
  const onRefresh = vi.fn()
  const onAddDividend = vi.fn()
  const view = renderWithProviders(
    <HoldingsTable accountId={5} accountName="PEA" holdings={holdings} onRefresh={onRefresh} onAddDividend={onAddDividend} />,
    { auth: true },
  )
  return { onRefresh, onAddDividend, ...view }
}

/** La carte mobile d'un titre (le tableau de bureau est aussi rendu, masqué par CSS). */
function cardOf(name: string) {
  const list = screen.getAllByRole("list").find((element) => element.classList.contains("md:hidden"))!
  const card = within(list).getAllByRole("listitem").find((item) => within(item).queryByText(name))!
  return within(card)
}

function serveWrites() {
  const writes: { method: string; path: string; body: unknown }[] = []
  server.use(
    http.put(apiUrl("/holdings/:id"), async ({ request, params }) => { writes.push({ method: "PUT", path: `/holdings/${params.id}`, body: await request.json() }); return HttpResponse.json({}) }),
    http.delete(apiUrl("/holdings/:id"), ({ params }) => { writes.push({ method: "DELETE", path: `/holdings/${params.id}`, body: null }); return new HttpResponse(null, { status: 204 }) }),
  )
  return writes
}

describe("HoldingsMobileList", () => {
  it("chaque carte montre son type, ses parts, son poids et ses montants", () => {
    setup()

    const world = cardOf("Amundi MSCI World")
    expect(world.getByText("ETF décomposé")).toBeInTheDocument()
    expect(world.getAllByText("12.5").length).toBeGreaterThan(0)
    expect(world.getByText(/6\s505,00\s€/)).toBeInTheDocument()
    expect(world.getByText("480.00 EUR")).toBeInTheDocument()

    const stock = cardOf("Air Liquide")
    expect(stock.getByText("Action")).toBeInTheDocument()
    expect(stock.getByText("à renseigner")).toBeInTheDocument() // PRU inconnu
    expect(stock.getByText(/12,40\s€/)).toBeInTheDocument() // dividendes reçus
    expect(stock.getByText("Rendement total")).toBeInTheDocument()
    expect(cardOf("Fonds Monde").getByText("ETF")).toBeInTheDocument()
  })

  it("« Décomposer en ligne » n'est proposé que pour un fonds sans profil", () => {
    setup()

    expect(cardOf("Fonds Monde").getByRole("button", { name: "Décomposer en ligne" })).toBeInTheDocument()
    expect(cardOf("Amundi MSCI World").queryByRole("button", { name: "Décomposer en ligne" })).not.toBeInTheDocument()
    expect(cardOf("Air Liquide").queryByRole("button", { name: "Décomposer en ligne" })).not.toBeInTheDocument()
  })

  it("le PRU se corrige depuis la carte et part à l'API en nombre", async () => {
    const writes = serveWrites()
    const { user, onRefresh } = setup()

    await user.click(cardOf("Amundi MSCI World").getByRole("button", { name: /480\.00 EUR/ }))
    const input = cardOf("Amundi MSCI World").getByPlaceholderText("PRU (EUR)")
    await user.clear(input)
    await user.type(input, "455,5")
    await user.click(cardOf("Amundi MSCI World").getByRole("button", { name: "Enregistrer" }))

    await waitFor(() => expect(onRefresh).toHaveBeenCalled())
    expect(writes).toEqual([{ method: "PUT", path: "/holdings/1", body: { buy_price_avg: 455.5 } }])
    expect(await screen.findByText("PRU de CW8.PA mis à jour")).toBeInTheDocument()
  })

  it("un PRU négatif est refusé sans requête, Annuler ferme la saisie", async () => {
    const writes = serveWrites()
    const { user } = setup()

    await user.click(cardOf("Air Liquide").getByRole("button", { name: /à renseigner/ }))
    await user.type(cardOf("Air Liquide").getByPlaceholderText("PRU (EUR)"), "-3{Enter}")

    expect(await screen.findByText("Le PRU doit être un nombre positif")).toBeInTheDocument()
    expect(writes).toEqual([])
    await user.click(cardOf("Air Liquide").getByRole("button", { name: "Annuler" }))
    expect(cardOf("Air Liquide").queryByPlaceholderText("PRU (EUR)")).not.toBeInTheDocument()
  })

  it("le rappel de dividende bascule selon l'état du titre", async () => {
    const writes = serveWrites()
    const { user, onRefresh } = setup()

    await user.click(cardOf("Air Liquide").getByRole("button", { name: "Titre distribuant : désactiver le rappel" }))
    await user.click(cardOf("Amundi MSCI World").getByRole("button", { name: "Marquer comme titre distribuant" }))

    await waitFor(() => expect(onRefresh).toHaveBeenCalledTimes(2))
    expect(writes).toEqual([
      { method: "PUT", path: "/holdings/2", body: { pays_dividends: false } },
      { method: "PUT", path: "/holdings/1", body: { pays_dividends: true } },
    ])
  })

  it("saisir un dividende remonte la position, supprimer passe par la confirmation", async () => {
    const writes = serveWrites()
    const { user, onAddDividend, onRefresh } = setup()

    await user.click(cardOf("Air Liquide").getByRole("button", { name: "Saisir un dividende" }))
    expect(onAddDividend.mock.calls[0][0]).toMatchObject({ id: 2, ticker: "AI.PA" })

    await user.click(cardOf("Air Liquide").getByRole("button", { name: "Supprimer la position" }))
    const dialog = await screen.findByRole("dialog", { name: "Confirmer" })
    expect(within(dialog).getByText("Supprimer la position sur Air Liquide ?")).toBeInTheDocument()
    await user.click(within(dialog).getByRole("button", { name: "Supprimer" }))

    await waitFor(() => expect(onRefresh).toHaveBeenCalled())
    expect(writes).toEqual([{ method: "DELETE", path: "/holdings/2", body: null }])
  })
})
