/** Rembourser ou investir : sélection du prêt, paramètres envoyés au backend, hypothèses et avertissement toujours affichés. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { PrepayOrInvest } from "@/components/tools/PrepayOrInvest"

const loans = [{ id: 3, name: "Prêt immo" }]

const comparison = {
  assumptions: { amount: 10000, date: "2026-06-01", mode: "reduce_duration", penalty_pct: 0, annual_return_pct: 5, tax_pct: 31.4 },
  amount_applied: 10000,
  penalty: 0,
  max_penalty: 300,
  interest_saved: 4200.5,
  months_saved: 20,
  final_prepay: 12000,
  final_invest: 12500,
  difference: 500,
  advantage: 500,
  winner: "invest",
  break_even_return_pct: 4.2,
  points: [{ date: "2026-06-01", prepay: -90000, invest: -90000 }, { date: "2040-06-01", prepay: 12000, invest: 12500 }],
}

function serve(overrides: Record<string, unknown> = {}, list: unknown[] = loans) {
  const queries: URLSearchParams[] = []
  server.use(
    http.get(apiUrl("/loans"), () => HttpResponse.json(list)),
    http.get(apiUrl("/loans/3/prepay-or-invest"), ({ request }) => {
      queries.push(new URL(request.url).searchParams)
      return HttpResponse.json({ ...comparison, ...overrides })
    }),
  )
  return queries
}

describe("PrepayOrInvest", () => {
  it("affiche le gagnant, les chiffres, l'avertissement et les hypothèses", async () => {
    const queries = serve()
    renderWithProviders(<PrepayOrInvest />, { auth: true })

    expect(await screen.findByText(/Investir l'emporte de/)).toBeInTheDocument()
    expect(screen.getByText(/Simulation, pas un conseil financier/)).toBeInTheDocument()
    expect(screen.getByText("Hypothèses de cette simulation")).toBeInTheDocument()
    expect(screen.getByText("20 mois")).toBeInTheDocument()
    expect(screen.getByText(/Rendement d'équilibre : 4,2/)).toBeInTheDocument()
    expect(queries[0].get("amount")).toBe("10000")
    expect(queries[0].get("annual_return_pct")).toBe("5")
    expect(queries[0].has("tax_pct")).toBe(false)
    expect(queries[0].has("date")).toBe(false)
  })

  it("impôt : la valeur de l'année vient du backend, une saisie la remplace", async () => {
    const queries = serve()
    const { user } = renderWithProviders(<PrepayOrInvest />, { auth: true })
    await screen.findByText(/Investir l'emporte de/)

    const field = screen.getByLabelText(/Impôt sur la plus-value/)
    expect(queries[0].has("tax_pct")).toBe(false)
    expect(field).toHaveValue(31.4)

    await user.clear(field)
    await user.type(field, "17.2")

    await waitFor(() => expect(queries.slice(-1)[0].get("tax_pct")).toBe("17.2"))
  })

  it("modifier le rendement relance la comparaison avec cette valeur", async () => {
    const queries = serve()
    const { user } = renderWithProviders(<PrepayOrInvest />, { auth: true })
    await screen.findByText(/Investir l'emporte de/)

    const field = screen.getByLabelText("Rendement brut annuel (%)")
    await user.clear(field)
    await user.type(field, "7")

    await waitFor(() => expect(queries.slice(-1)[0].get("annual_return_pct")).toBe("7"))
  })

  it("rembourser gagne : message dédié", async () => {
    serve({ winner: "prepay", difference: -300, advantage: 300, break_even_return_pct: null })
    renderWithProviders(<PrepayOrInvest />, { auth: true })

    expect(await screen.findByText(/Rembourser l'emporte de/)).toBeInTheDocument()
    expect(screen.getByText(/investir ne l'emporterait pas/)).toBeInTheDocument()
  })

  it("sans prêt : invite à en ajouter un", async () => {
    serve({}, [])
    renderWithProviders(<PrepayOrInvest />, { auth: true })

    expect(await screen.findByText(/Aucun prêt enregistré/)).toBeInTheDocument()
  })

  it("erreur du backend (plus de capital) : message affiché", async () => {
    server.use(
      http.get(apiUrl("/loans"), () => HttpResponse.json(loans)),
      http.get(apiUrl("/loans/3/prepay-or-invest"), () => HttpResponse.json({ detail: "Aucun capital à rembourser à cette date" }, { status: 422 })),
    )
    renderWithProviders(<PrepayOrInvest />, { auth: true })

    expect(await screen.findByRole("alert")).toHaveTextContent("Aucun capital à rembourser à cette date")
  })
})
