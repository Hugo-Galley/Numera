/** Comparaison de deux mois : écarts, lignes par catégorie, drill-down, erreur et rechargement. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { LocationDisplay } from "@/test/support/LocationDisplay"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import Comparison from "@/pages/Comparison"

const row = (id: number, name: string, total_a: number, total_b: number, diff_pct: number | null, color = "#10b981") => ({
  category: { id, name, color, icon: null, monthly_limit: null, annual_limit: null },
  total_a, total_b, diff: total_a - total_b, diff_pct,
})
const period = (month: number, income: number, expenses: number, savings: number) => ({ month, year: 2026, income, expenses, savings })

/** Réponse du serveur pour juin 2026 (A) contre mai 2026 (B) : écarts déjà calculés et lignes déjà triées. */
const JUNE_VS_MAY = {
  period_a: period(6, 3000, 1500, 1500),
  period_b: period(5, 2000, 1800, 200),
  income: { diff: 1000, diff_pct: 50 },
  expenses: { diff: -300, diff_pct: -16.67 },
  savings: { diff: 1300, diff_pct: 650 },
  categories: [
    row(4, "Cadeaux", 50, 0, null),
    row(2, "Loisirs", 100, 100, 0),
    row(1, "Courses", 400, 500, -20),
    row(3, "Voyage", 0, 300, -100),
  ],
}
const EMPTY = { period_a: period(6, 0, 0, 0), period_b: period(5, 0, 0, 0), income: { diff: 0, diff_pct: null },
  expenses: { diff: 0, diff_pct: null }, savings: { diff: 0, diff_pct: null }, categories: [] }

/** Une seule requête : `/analytics/month-comparison`, consignée « A/année → B/année ». */
function serve({ body = JUNE_VS_MAY as object } = {}) {
  const requests: string[] = []
  server.use(
    http.get(apiUrl("/analytics/month-comparison"), ({ request }) => {
      const q = new URL(request.url).searchParams
      requests.push(`${q.get("month_a")}/${q.get("year_a")} vs ${q.get("month_b")}/${q.get("year_b")}`)
      return HttpResponse.json(body)
    }),
  )
  return requests
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] })
  vi.setSystemTime(new Date(2026, 5, 15))
})
afterEach(() => vi.useRealTimers())

const renderPage = (route = "/") => renderWithProviders(<><Comparison /><LocationDisplay /></>, { auth: true, route })

describe("Comparison : chiffres", () => {
  it("charge A (juin) et B (mai), affiche les trois écarts", async () => {
    const requests = serve()
    renderPage()

    expect(await screen.findAllByText("Courses")).not.toHaveLength(0)
    expect(requests).toContain("6/2026 vs 5/2026")
    const card = (label: string) => screen.getByText(label).closest("div[class*='rounded']")!.parentElement!
    expect(card("Écart revenus")).toHaveTextContent(/1\s000,00\s€/)
    expect(card("Écart revenus")).toHaveTextContent(/50,0\s?%/)
    expect(card("Écart dépenses")).toHaveTextContent(/300,00\s€/)
    expect(card("Écart dépenses")).toHaveTextContent(/-16,7\s?%/)
    expect(card("Écart épargne")).toHaveTextContent(/1\s300,00\s€/)
  })

  it("lignes par catégorie : triées par écart décroissant, « nouveau » sans montant en B, pourcentages signés", async () => {
    serve()
    renderPage()
    await screen.findAllByText("Courses")

    const table = screen.getByRole("table")
    const rows = within(table).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell").map((c) => c.textContent))
    expect(rows.map((r) => r[0])).toEqual(["Cadeaux", "Loisirs", "Courses", "Voyage"])
    expect(rows[0][4]).toBe("nouveau")
    expect(rows[1][4]).toMatch(/^0,0\s?%$/) // écart nul, mais base en B
    expect(rows[2][4]).toMatch(/-20,0\s?%/)
    expect(rows[3][4]).toMatch(/-100,0\s?%/)
  })

  it("montant d'une catégorie : ouvre le détail de la bonne période ; désactivé à zéro", async () => {
    serve()
    const { user } = renderPage()
    await screen.findAllByText("Courses")

    const table = screen.getByRole("table")
    const courses = within(table).getByRole("row", { name: /Courses/ })
    const [valA, valB] = within(courses).getAllByRole("button")
    await user.click(valB)
    await waitFor(() => expect(screen.getByLabelText("adresse")).toHaveTextContent(/dd_m=5/))
    expect(screen.getByLabelText("adresse")).toHaveTextContent(/dd_y=2026/)
    expect(screen.getByLabelText("adresse")).toHaveTextContent(/dd_cat=1/)

    await user.click(valA)
    await waitFor(() => expect(screen.getByLabelText("adresse")).toHaveTextContent(/dd_m=6/))

    // Cadeaux n'a rien en B : bouton B (2e colonne de montants) désactivé
    const gifts = within(table).getByRole("row", { name: /Cadeaux/ })
    expect(within(gifts).getAllByRole("button")[1]).toBeDisabled()
  })

  it("colonnes dans l'ordre des périodes choisies : A (juin) puis B (mai)", async () => {
    serve()
    renderPage()
    await screen.findAllByText("Courses")

    const headers = within(screen.getByRole("table")).getAllByRole("columnheader").map((h) => h.textContent)
    expect(headers[1]).toMatch(/juin 2026/i)
    expect(headers[2]).toMatch(/mai 2026/i)
  })

  it("changer la période A relance le chargement de cette période", async () => {
    const requests = serve()
    const { user } = renderPage()
    await screen.findAllByText("Courses")

    await user.click(screen.getAllByRole("combobox")[0])
    await user.click(await screen.findByRole("option", { name: /mars/i }))

    await waitFor(() => expect(requests).toContain("3/2026 vs 5/2026"))
  })

  it("sans aucune dépense : message d'invite", async () => {
    serve({ body: EMPTY })
    renderPage()

    expect((await screen.findAllByText(/Sélectionne deux périodes/i)).length).toBeGreaterThan(0)
  })

  it("revenus nuls en B : pas de pourcentage d'écart (tiret)", async () => {
    serve({ body: { ...EMPTY, income: { diff: 500, diff_pct: null } } })
    renderPage()

    const label = await screen.findByText("Écart revenus")
    await waitFor(() => expect(label.closest("div[class*='rounded']")!.parentElement).toHaveTextContent("—"))
  })

  it("écarts et variations affichés tels que le serveur les donne (aucun recalcul)", async () => {
    // Variation volontairement incohérente avec les montants : le client ne la recalcule pas
    serve({ body: { ...JUNE_VS_MAY, income: { diff: 1000, diff_pct: 12.3 } } })
    renderPage()

    const label = await screen.findByText("Écart revenus")
    await waitFor(() => expect(label.closest("div[class*='rounded']")!.parentElement).toHaveTextContent(/12,3\s?%/))
  })

  it("échec : erreur affichée, « Réessayer » recharge", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {})
    let failing = true
    server.use(
      http.get(apiUrl("/analytics/month-comparison"), () => (failing ? new HttpResponse(null, { status: 500 }) : HttpResponse.json(JUNE_VS_MAY))),
    )
    const { user } = renderPage()

    const retry = await screen.findByRole("button", { name: /Réessayer/ })
    failing = false
    await user.click(retry)

    expect(await screen.findAllByText("Courses")).not.toHaveLength(0)
    expect(screen.queryByRole("button", { name: /Réessayer/ })).not.toBeInTheDocument()
  })
})
