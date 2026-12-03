/** Carte Dividendes : un chargement en échec reste visible (état d'erreur + Réessayer) au lieu de faire disparaître la carte. */
import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { DividendsCard } from "@/components/investments/DividendsCard"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

const empty = {
  totals: { count: 0, net_eur: 0, withholding_eur: 0, gross_eur: 0, last_12m_eur: 0 },
  by_month: [], by_year: [], by_ticker: [], unlinked: { count: 0, total_eur: 0 },
}

describe("DividendsCard : échec de chargement", () => {
  it("état d'erreur, puis Réessayer relit sans cache", async () => {
    let calls = 0
    server.use(
      http.get(apiUrl("/analytics/dividends"), () => {
        calls += 1
        return calls === 1 ? HttpResponse.json({ detail: "KO" }, { status: 500 }) : HttpResponse.json(empty)
      }),
    )
    const { user } = renderWithProviders(<DividendsCard accountId={3} />, { auth: true })

    expect(await screen.findByRole("alert")).toHaveTextContent("Impossible de charger les dividendes")
    await user.click(screen.getByRole("button", { name: "Réessayer" }))
    expect(await screen.findByText("Dividendes")).toBeInTheDocument()
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
    expect(calls).toBe(2)
  })
})
