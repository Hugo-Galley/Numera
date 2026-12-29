/** Dépenses par catégorie : mois d'une année, total de chaque année, drill-down, catégories sans dépense, erreur. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { LocationDisplay } from "@/test/support/LocationDisplay"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import CategorySpending from "@/pages/CategorySpending"

const months = (january: number, february: number) => [january, february, ...Array<null>(10).fill(null)]
const row = (id: number | null, name: string, monthly: (number | null)[], years: number[], monthly_average: number | null, percentage: number) => ({
  category: { id, name, role: null, icon: null, color: "#10b981", monthly_limit: null, annual_limit: null },
  months: monthly, years, total: years[years.length - 1], monthly_average, percentage, overall: years[0] + years[1],
})
const DATA = {
  year: 2026, base_currency: "EUR", current: { year: 2026, month: 2 }, years: [2025, 2026], average_months: 1,
  items: [
    row(1, "Courses", months(310, 120), [2400, 430], 310, 86),
    row(null, "Sans catégorie", months(0, 70), [0, 70], 0, 14),
    row(2, "Cadeaux", months(0, 0), [90, 0], 0, 0),
    row(3, "Animaux", months(0, 0), [0, 0], 0, 0),
  ],
  month_totals: months(310, 190), year_totals: [2490, 500], total: 500, overall_total: 2990, monthly_average: 310,
}

function serve(body: object = DATA) {
  const years: (string | null)[] = []
  server.use(http.get(apiUrl("/analytics/category-spending"), ({ request }) => {
    years.push(new URL(request.url).searchParams.get("year"))
    return HttpResponse.json(body)
  }))
  return years
}

const renderPage = (route = "/bilan/categories") => renderWithProviders(<><CategorySpending /><LocationDisplay /></>, { auth: true, route })
const address = () => screen.getByLabelText("adresse")
const text = (el: HTMLElement) => el.textContent?.replace(/\s/g, " ")

describe("CategorySpending", () => {
  it("par mois : montant de chaque mois, total et moyenne de chaque catégorie, total de l'année", async () => {
    serve()
    renderPage()
    const table = await screen.findByRole("table")
    const food = within(table).getByRole("row", { name: /Courses/ })
    expect(text(food)).toContain("310 €")
    expect(text(food)).toContain("120 €")
    expect(text(food)).toContain("430 €")
    const total = within(table).getByRole("row", { name: /^Total/ })
    expect(text(total)).toContain("500 €")
  })

  it("un montant ouvre les transactions de la catégorie pour ce mois", async () => {
    serve()
    const { user } = renderPage()
    const table = await screen.findByRole("table")
    await user.click(within(table).getByRole("button", { name: /Courses, Janvier 2026/ }))
    expect(address()).toHaveTextContent("dd_label=Courses&dd_m=1&dd_y=2026&dd_cat=1")
  })

  it("« Sans catégorie » ouvre les transactions sans catégorie", async () => {
    serve()
    const { user } = renderPage()
    const table = await screen.findByRole("table")
    await user.click(within(table).getByRole("button", { name: /Sans catégorie, Février 2026/ }))
    expect(address()).toHaveTextContent("dd_cat=none")
  })

  it("par année : total de chaque année ; un montant ouvre les mois de cette année", async () => {
    const years = serve()
    const { user } = renderPage()
    await user.click(await screen.findByRole("button", { name: "Par année" }))
    const table = await screen.findByRole("table")
    expect(within(table).getByRole("columnheader", { name: "2025" })).toBeInTheDocument()
    expect(text(within(table).getByRole("row", { name: /Courses/ }))).toContain("2 400 €")

    await user.click(within(table).getByRole("button", { name: /Courses, 2025/ }))
    await waitFor(() => expect(years).toContain("2025"))
    expect(address()).toHaveTextContent("/bilan/categories?year=2025")
  })

  it("les flèches changent d'année sans dépasser l'historique", async () => {
    const years = serve()
    const { user } = renderPage()
    await screen.findByRole("table")
    expect(screen.getByRole("button", { name: "Année suivante" })).toBeDisabled()
    await user.click(screen.getByRole("button", { name: "Année précédente" }))
    await waitFor(() => expect(years).toEqual([null, "2025"]))
    await waitFor(() => expect(screen.getByRole("button", { name: "Année précédente" })).toBeDisabled())
  })

  it("les catégories sans dépense sont repliées, puis affichées à la demande", async () => {
    serve()
    const { user } = renderPage()
    const table = await screen.findByRole("table")
    expect(within(table).queryByText("Animaux")).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Afficher 2 catégories sans dépense" }))
    expect(within(table).getByText("Animaux")).toBeInTheDocument()
  })

  it("mobile : une ligne par catégorie, ses mois se déplient et ouvrent les transactions", async () => {
    vi.spyOn(window, "matchMedia").mockImplementation((query) => ({
      matches: query.includes("max-width"), media: query, onchange: null, addListener: () => {}, removeListener: () => {},
      addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => false,
    }))
    serve()
    const { user } = renderPage()
    const food = await screen.findByRole("button", { name: /Courses/ })
    expect(text(food)).toContain("Moy. 310,00 € / mois")
    expect(screen.queryByRole("table")).not.toBeInTheDocument()
    await user.click(food)
    await user.click(screen.getByRole("button", { name: /janv\./ }))
    expect(address()).toHaveTextContent("dd_m=1&dd_y=2026&dd_cat=1")
    await user.click(screen.getByRole("button", { name: "Par année" }))
    expect(screen.getByText("Total 2025")).toBeInTheDocument()
    vi.restoreAllMocks()
  })

  it("passer aux marchands garde la vue et l'année, pas le reste", async () => {
    serve()
    renderPage("/bilan/categories?vue=annees&year=2025&dd_m=3")
    await screen.findByRole("table")
    expect(screen.getByRole("link", { name: "Marchands" })).toHaveAttribute("href", "/bilan/marchands?vue=annees&year=2025")
    expect(screen.getByRole("link", { name: "Catégories" })).toHaveAttribute("aria-current", "page")
  })

  it("aucune dépense : état vide", async () => {
    serve({ ...DATA, items: [], total: 0, month_totals: months(0, 0), year_totals: [0, 0] })
    renderPage()
    expect(await screen.findByText("Aucune dépense sur cette période.")).toBeInTheDocument()
  })

  it("échec du chargement : message et nouvel essai", async () => {
    server.use(http.get(apiUrl("/analytics/category-spending"), () => HttpResponse.json({ detail: "x" }, { status: 500 })))
    const { user } = renderPage()
    await screen.findByRole("alert")
    serve()
    await user.click(screen.getByRole("button", { name: "Réessayer" }))
    expect(await screen.findByRole("table")).toBeInTheDocument()
  })
})
