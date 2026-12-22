/** Acheter ou louer : paramètres envoyés au backend, résultat, point de bascule, hypothèses et avertissement toujours affichés. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { BuyOrRent } from "@/components/tools/BuyOrRent"

const result = {
  assumptions: {
    price: 250000, down_payment: 50000, notary_pct: 7.5, loan_rate_pct: 3.5, loan_years: 20, property_tax_yearly: 1000,
    charges_monthly: 100, maintenance_pct: 1, price_growth_pct: 2, monthly_rent: 900, rent_growth_pct: 2, return_pct: 4,
    tax_pct: 31.4, selling_cost_pct: 5, horizon_years: 20,
  },
  initial_capital: 68750, loan_amount: 200000, monthly_payment: 1160.14, owner_monthly_cost: 1427.5,
  final_buy: 310000, final_rent: 280000, difference: 30000, advantage: 30000, winner: "buy", break_even_years: 12,
  points: [{ year: 0, buy: 40000, rent: 68750 }, { year: 20, buy: 310000, rent: 280000 }],
}

function serve(overrides: Record<string, unknown> = {}) {
  const queries: URLSearchParams[] = []
  server.use(http.get(apiUrl("/analytics/buy-or-rent"), ({ request }) => {
    queries.push(new URL(request.url).searchParams)
    return HttpResponse.json({ ...result, ...overrides })
  }))
  return queries
}

describe("BuyOrRent", () => {
  it("envoie les hypothèses par défaut et affiche gagnant, point de bascule, hypothèses et avertissement", async () => {
    const queries = serve()
    renderWithProviders(<BuyOrRent />, { auth: true })

    expect(await screen.findByText(/Acheter l'emporte de/)).toBeInTheDocument()
    expect(screen.getByText(/Simulation, pas un conseil financier/)).toBeInTheDocument()
    expect(screen.getByText(/à partir de l'année 12/)).toBeInTheDocument()
    expect(screen.getByText("Hypothèses de cette simulation")).toBeInTheDocument()
    expect(queries[0].get("price")).toBe("250000")
    expect(queries[0].get("return_pct")).toBe("4")
    expect(queries[0].get("horizon_years")).toBe("20")
  })

  it("impôt : la valeur de l'année vient du backend, une saisie la remplace", async () => {
    const queries = serve()
    const { user } = renderWithProviders(<BuyOrRent />, { auth: true })
    await screen.findByText(/Acheter l'emporte de/)

    const field = screen.getByLabelText(/Impôt sur la plus-value/)
    expect(queries[0].has("tax_pct")).toBe(false)
    expect(field).toHaveValue(31.4)

    await user.clear(field)
    await user.type(field, "17.2")

    await waitFor(() => expect(queries.slice(-1)[0].get("tax_pct")).toBe("17.2"))
  })

  it("modifier le loyer relance la comparaison", async () => {
    const queries = serve()
    const { user } = renderWithProviders(<BuyOrRent />, { auth: true })
    await screen.findByText(/Acheter l'emporte de/)

    const field = screen.getByLabelText("Loyer actuel (€/mois)")
    await user.clear(field)
    await user.type(field, "1200")

    await waitFor(() => expect(queries.slice(-1)[0].get("monthly_rent")).toBe("1200"))
  })

  it("un champ vidé n'envoie rien", async () => {
    const queries = serve()
    const { user } = renderWithProviders(<BuyOrRent />, { auth: true })
    await screen.findByText(/Acheter l'emporte de/)
    const before = queries.length

    await user.clear(screen.getByLabelText("Loyer actuel (€/mois)"))

    await new Promise((r) => setTimeout(r, 450))
    expect(queries.length).toBe(before)
  })

  it("louer gagne et acheter ne passe jamais devant", async () => {
    serve({ winner: "rent", difference: -5000, advantage: 5000, break_even_years: null })
    renderWithProviders(<BuyOrRent />, { auth: true })

    expect(await screen.findByText(/Louer l'emporte de/)).toBeInTheDocument()
    expect(screen.getByText(/acheter ne passe jamais devant/)).toBeInTheDocument()
  })

  it("erreur du backend : message affiché", async () => {
    server.use(http.get(apiUrl("/analytics/buy-or-rent"), () => HttpResponse.json({ detail: "Hypothèses incohérentes" }, { status: 422 })))
    renderWithProviders(<BuyOrRent />, { auth: true })

    expect(await screen.findByRole("alert")).toHaveTextContent("Hypothèses incohérentes")
  })
})
