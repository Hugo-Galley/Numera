/** Page Fiscalité : un chargement en échec se dit (état d'erreur + Réessayer), il ne ressemble ni à « aucun compte » ni à un squelette sans fin. */
import { screen, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import Tax from "@/pages/Tax"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { makeCard, makeOverview, makeReport } from "./data"

const overview = makeOverview()
const report = makeReport()

describe("Fiscalité : échecs de chargement", () => {
  it("enveloppes en échec : état d'erreur, puis Réessayer relit", async () => {
    let calls = 0
    server.use(
      http.get(apiUrl("/tax/overview"), () => {
        calls += 1
        return calls === 1 ? HttpResponse.json({ detail: "KO" }, { status: 500 }) : HttpResponse.json(overview)
      }),
      http.get(apiUrl("/tax/annual-report"), () => HttpResponse.json(report)),
    )
    const { user } = renderWithProviders(<Tax />, { route: "/tax", auth: true })

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("Impossible de charger les enveloppes fiscales")
    await user.click(within(alert).getByRole("button", { name: "Réessayer" }))
    expect(await screen.findByText(/Aucun compte n.a d.enveloppe/)).toBeInTheDocument()
    expect(calls).toBe(2)
  })

  it("récapitulatif annuel en échec : état d'erreur au lieu d'un squelette sans fin", async () => {
    let calls = 0
    server.use(
      http.get(apiUrl("/tax/overview"), () => HttpResponse.json(overview)),
      http.get(apiUrl("/tax/annual-report"), () => {
        calls += 1
        return calls === 1 ? HttpResponse.json({ detail: "KO" }, { status: 500 }) : HttpResponse.json(report)
      }),
    )
    const { user } = renderWithProviders(<Tax />, { route: "/tax", auth: true })

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent("Impossible de charger le récapitulatif annuel")
    await user.click(within(alert).getByRole("button", { name: "Réessayer" }))
    expect(await screen.findByText("Aucun compte CTO configuré.")).toBeInTheDocument()
    expect(calls).toBe(2)
  })
})

describe("Fiscalité : export CSV", () => {
  it("le bouton télécharge le CSV de l'année choisie", async () => {
    let requestedYear: string | null = null
    server.use(
      http.get(apiUrl("/tax/overview"), () => HttpResponse.json(overview)),
      http.get(apiUrl("/tax/annual-report"), () => HttpResponse.json(report)),
      http.get(apiUrl("/tax/export"), ({ request }) => {
        requestedYear = new URL(request.url).searchParams.get("year")
        return new HttpResponse("Section;Libellé\r\n", { headers: { "content-type": "text/csv" } })
      }),
    )
    const createObjectURL = vi.fn(() => "blob:csv")
    Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() })
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {})
    const { user } = renderWithProviders(<Tax />, { route: "/tax", auth: true })

    await user.click(await screen.findByRole("button", { name: "Exporter en CSV" }))

    await vi.waitFor(() => expect(click).toHaveBeenCalled())
    expect(requestedYear).toBe(String(new Date().getFullYear()))
    expect(createObjectURL).toHaveBeenCalled()
    click.mockRestore()
  })
})

const serve = (tax = overview, annual = report) =>
  server.use(
    http.get(apiUrl("/tax/overview"), () => HttpResponse.json(tax)),
    http.get(apiUrl("/tax/annual-report"), ({ request }) => {
      const year = Number(new URL(request.url).searchParams.get("year"))
      return HttpResponse.json(year === new Date().getFullYear() ? annual : { ...annual, year, estimated_pfu_eur: 999 })
    }),
  )

const cto = { account_id: 9, account_name: "CTO", dividends_gross_eur: 50, dividends_net_eur: 42, withholding_eur: 8, realized_eur: 400, proceeds_eur: 1900, sales: 1, unknown_cost_sales: 0 }

describe("Fiscalité : enveloppes et résumé", () => {
  it("une seule liste : plafond, place restante, taux, date clé et compte à suivre", async () => {
    let tracked: unknown = null
    serve(makeOverview({
      wrappers: [
        makeCard({ kind: "livret_a", account_id: 1, account_name: "Livret A", current: 8000, ceiling: 22950, remaining: 14950, used_pct: 34.9, rate: 0.017 }),
        makeCard({ kind: "pea", account_id: 2, account_name: "Mon plan", current: 1000, ceiling: 150000, remaining: 149000, used_pct: 0.7, milestone_years: 5, milestone_reached: false, milestone_date: "2030-06-01", alerts: ["Alerte du serveur"] }),
        makeCard({ kind: "per", account_id: 3, account_name: "PER", current: 2400, ceiling: 4710, remaining: 2310, used_pct: 51, estimated_tax_saving: 720 }),
      ],
      suggestions: [{ account_id: 7, account_name: "Mon LEP", kind: "lep" }],
      next_key_date: { date: "2030-06-01", event: "pea_milestone", account_id: 2, account_name: "Mon plan" },
    }), makeReport({ accounts: [cto], estimated_pfu_eur: 141.3 }))
    server.use(http.patch(apiUrl("/accounts/7"), async ({ request }) => { tracked = await request.json(); return HttpResponse.json({ id: 7 }) }))
    const { user } = renderWithProviders(<Tax />, { route: "/tax", auth: true })

    expect(await screen.findByRole("heading", { name: "Enveloppes" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Livret A" })).toHaveAttribute("href", "/accounts/1")
    expect(screen.getByText(/^1,7.% net par an$/)).toBeInTheDocument()
    expect(screen.getByText("5 ans le 1er juin 2030")).toBeInTheDocument()
    expect(screen.getByText("Mon plan : 5 ans, gains exonérés d'impôt sur le revenu")).toBeInTheDocument()
    expect(screen.getByText("Alerte du serveur")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Suivre comme LEP" }))
    expect(tracked).toEqual({ tax_wrapper: "lep" })
  })

  it("l'impôt estimé du résumé reste celui de l'année en cours quand on consulte une autre année", async () => {
    serve(makeOverview({ wrappers: [makeCard({ kind: "cto", account_id: 9, account_name: "CTO" })] }), makeReport({ accounts: [cto], estimated_pfu_eur: 141.3 }))
    const { user } = renderWithProviders(<Tax />, { route: "/tax", auth: true })

    expect(await screen.findAllByText(/^141,30/)).toHaveLength(2)
    await user.click(screen.getByRole("combobox", { name: "Année de déclaration" }))
    await user.click(await screen.findByRole("option", { name: String(new Date().getFullYear() - 1) }))
    expect(await screen.findByText(/^999,00/)).toBeInTheDocument()
    expect(screen.getAllByText(/^141,30/)).toHaveLength(1)
  })
})

describe("Fiscalité : barème", () => {
  const url = "https://www.service-public.gouv.fr/particuliers/vosdroits/F2365"

  it("chaque chiffre lu renvoie à sa source, avec la date de lecture", async () => {
    serve(makeOverview({ rules: { year: 2026, checked_at: "2026-12-30", figures: [
      { key: "livret_a_ceiling", value: 22950, official: true, url, published: "2026-08-01" },
      { key: "livret_a_rate", value: 0.017, official: true, url, published: "2026-08-01" },
      { key: "pfu_rate_dividends", value: 0.3, official: false, url: null, published: null },
      { key: "pfu_rate_gains", value: 0.314, official: false, url: null, published: null },
    ] } }))
    renderWithProviders(<Tax />, { route: "/tax", auth: true })

    expect(await screen.findByText("Relu le 30 décembre 2026 auprès de Service-Public et d'OpenFisca.")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Source officielle : Livret A" })).toHaveAttribute("href", url)
    expect(screen.getByText(/^22.950.€ · 1,7.%$/)).toBeInTheDocument()
    expect(screen.getByText("PFU sur les dividendes")).toBeInTheDocument()
    expect(screen.getByText("PFU sur les plus-values")).toBeInTheDocument()
  })

  it("sans lecture encore faite, la page le dit", async () => {
    serve()
    renderWithProviders(<Tax />, { route: "/tax", auth: true })
    expect(await screen.findByText(/^Valeurs intégrées à Numera/)).toBeInTheDocument()
  })
})
