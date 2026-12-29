/** Dépenses par marchand : classement, recherche avec résumé, abonnements masqués, drill-down, erreur. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { LocationDisplay } from "@/test/support/LocationDisplay"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import MerchantSpending from "@/pages/MerchantSpending"

const months = (january: number, february: number) => [january, february, ...Array<null>(10).fill(null)]
const row = (merchant: string, monthly: (number | null)[], years: number[], overall: number) => ({
  merchant, icon: null, color: null, months: monthly, years, total: years[1], overall, monthly_average: 50, percentage: 10,
})
const BASE = {
  year: 2026, base_currency: "EUR", current: { year: 2026, month: 2 }, years: [2025, 2026], average_months: 1,
  month_totals: months(310, 190), year_totals: [900, 500], total: 500, overall_total: 1400, monthly_average: 310,
  summary: { merchants: 2, purchases: 40, average_purchase: 35, first_purchase: "2025-01-03", last_purchase: "2026-02-10" },
  hidden_subscriptions: 0,
}
const FULL = { ...BASE, items: [row("Amazon", months(200, 100), [100, 300], 400), row("McDonald's", months(110, 90), [800, 200], 1000)] }
const MCDO = {
  ...BASE, items: [FULL.items[1]], total: 200, overall_total: 1000, monthly_average: 110,
  summary: { merchants: 1, purchases: 80, average_purchase: 12.5, first_purchase: "2025-01-03", last_purchase: "2026-02-10" },
}
const NOTHING = {
  ...BASE, items: [], total: 0, overall_total: 0,
  summary: { merchants: 0, purchases: 0, average_purchase: null, first_purchase: null, last_purchase: null },
}

/** Réponse selon la recherche ; chaque query reçue est consignée. */
function serve(full: object = FULL) {
  const queries: string[] = []
  server.use(http.get(apiUrl("/analytics/merchant-spending"), ({ request }) => {
    const params = new URL(request.url).searchParams
    queries.push(params.toString())
    const search = params.get("search")
    if (search) return HttpResponse.json(search === "introuvable" ? NOTHING : MCDO)
    return HttpResponse.json(params.get("subscriptions") === "false" ? { ...FULL, hidden_subscriptions: 84.5 } : full)
  }))
  return queries
}

const renderPage = (route = "/bilan/marchands") => renderWithProviders(<><MerchantSpending /><LocationDisplay /></>, { auth: true, route })
const address = () => screen.getByLabelText("adresse")
const text = (el: HTMLElement) => el.textContent?.replace(/\s/g, " ")
const names = () => screen.getAllByRole("rowheader").map((el) => el.textContent)

describe("MerchantSpending", () => {
  it("classe les marchands, le plus dépensier d'abord ; un montant ouvre ses transactions", async () => {
    serve()
    const { user } = renderPage()
    const table = await screen.findByRole("table")
    expect(names()).toEqual(["Amazon", "McDonald's", "Total"])
    expect(screen.queryByRole("region", { name: "Résumé de la recherche" })).not.toBeInTheDocument()
    await user.click(within(table).getByRole("button", { name: /Amazon, Janvier 2026/ }))
    expect(address()).toHaveTextContent("dd_merchant=Amazon")
  })

  it("par année : classés sur le cumul de toutes les années", async () => {
    serve()
    renderPage("/bilan/marchands?vue=annees")
    await screen.findByRole("table")
    expect(names()).toEqual(["McDonald's", "Amazon", "Total"])
    expect(text(screen.getByRole("row", { name: /McDonald/ }))).toContain("1 000 €")
  })

  it("la recherche affiche le résumé du marchand et se retient dans l'adresse", async () => {
    const queries = serve()
    const { user } = renderPage()
    await screen.findByRole("table")
    await user.type(screen.getByRole("searchbox", { name: "Rechercher un marchand" }), "mcdo")
    const summary = await screen.findByRole("region", { name: "Résumé de la recherche" })
    await waitFor(() => expect(within(summary).getByRole("heading", { name: "McDonald's" })).toBeInTheDocument())
    expect(text(summary)).toContain("80 achats, du 3 janv. 2025 au 10 févr. 2026")
    expect(text(summary)).toContain("Dépensé en 2026200,00 €")
    expect(text(summary)).toContain("Panier moyen12,50 €")
    expect(text(summary)).toContain("Depuis le début1 000,00 €")
    expect(address()).toHaveTextContent("marchand=mcdo")
    expect(queries).toEqual(["", "search=mcdo"]) // une seule requête pour toute la frappe
  })

  it("cliquer le nom d'un marchand affiche son résumé", async () => {
    serve()
    const { user } = renderPage()
    await user.click(await screen.findByRole("button", { name: "McDonald's" }))
    expect(await screen.findByRole("region", { name: "Résumé de la recherche" })).toBeInTheDocument()
    expect(screen.getByRole("searchbox")).toHaveValue("McDonald's")
  })

  it("aucun marchand trouvé : le dit", async () => {
    serve()
    renderPage("/bilan/marchands?marchand=introuvable")
    expect(await screen.findByText("Aucun marchand ne correspond à « introuvable ».")).toBeInTheDocument()
  })

  it("masquer les abonnements : nouvelle lecture et montant masqué affiché", async () => {
    const queries = serve()
    const { user } = renderPage()
    await screen.findByRole("table")
    await user.click(screen.getByRole("switch", { name: "Inclure les abonnements et charges fixes" }))
    expect(await screen.findByText(/84,50 € masqués en 2026/)).toBeInTheDocument()
    expect(queries).toContain("subscriptions=false")
    expect(address()).toHaveTextContent("abonnements=non")
  })

  it("au-delà de 20 marchands, le reste s'affiche à la demande", async () => {
    serve({ ...FULL, items: Array.from({ length: 23 }, (_, i) => row(`Marchand ${i}`, months(5, 5), [5, 10], 15)) })
    const { user } = renderPage()
    await screen.findByRole("table")
    expect(names()).toHaveLength(21)
    await user.click(screen.getByRole("button", { name: "Afficher les 3 autres marchands" }))
    expect(names()).toHaveLength(24)
  })

  it("échec du chargement : message et nouvel essai", async () => {
    server.use(http.get(apiUrl("/analytics/merchant-spending"), () => HttpResponse.json({ detail: "x" }, { status: 500 })))
    const { user } = renderPage()
    await screen.findByRole("alert")
    serve()
    await user.click(screen.getByRole("button", { name: "Réessayer" }))
    expect(await screen.findByRole("table")).toBeInTheDocument()
  })
})
