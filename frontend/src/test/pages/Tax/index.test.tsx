/** Page Fiscalité : un chargement en échec se dit (état d'erreur + Réessayer), il ne ressemble ni à « aucun compte » ni à un squelette sans fin. */
import { screen, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import Tax from "@/pages/Tax"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

const overview = {
  year: 2026, wrappers: [], suggestions: [], allocation_advice: [], precaution_months: null,
  settings: { tmi_pct: 30, prior_year_pro_income: 0, household: "single", gross_annual_salary: 0 },
}
const report = { year: 2026, pfu_rate_dividends: 0.3, pfu_rate_gains: 0.3, accounts: [], box_2dc: 0, box_3vg: 0, box_3vh: 0, estimated_pfu_eur: 0, warnings: [] }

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
