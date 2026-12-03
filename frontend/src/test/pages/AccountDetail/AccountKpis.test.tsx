/** KPI du mois d'un compte courant : la période en cours est signalée comme incomplète (audit visuel). */
import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { makeAccount, makeTransaction } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { server } from "@/test/support/server"
import { renderAccount, serveAccount } from "@/test/support/accountDetail"

describe("AccountKpis", () => {
  it("flux net et variation mensuelle : mention « mois en cours » sous les deux indicateurs", async () => {
    serveAccount([makeTransaction({ id: 5, merchant: "Boulangerie" })])
    server.use(http.get(apiUrl("/analytics/account-flow-summary"), () => HttpResponse.json({
      currency: "EUR", monthly_net_flow: -320, prev_monthly_net_flow: 150, monthly_variation: -303.6, avg_expense: 20,
    })))
    renderAccount()
    expect(await screen.findByText(/303,6/)).toBeInTheDocument()
    expect(screen.getAllByText("Mois en cours, pas encore terminé")).toHaveLength(2)
  })

  it("assurance-vie : parts fonds euros et UC affichées telles que le serveur les calcule", async () => {
    serveAccount([], { ...makeAccount({ id: 1, name: "AV Linxea", type: "assurance_vie" }), fonds_euros_pct: 70, fonds_investis_pct: 30 })
    server.use(
      http.get(apiUrl("/accounts"), () => HttpResponse.json([])),
      // Valeurs volontairement différentes de 70 % / 30 % de current_value : le client ne recalcule rien
      http.get(apiUrl("/analytics/investments/1"), () => HttpResponse.json({
        totals: { current_value: 10000, gain_eur: 0, euro_fund_value: 6543.21, uc_value: 1234.56 }, transactions: [], value_series: [],
      })),
      http.get(apiUrl("/analytics/investments/1/performance-history"), () => HttpResponse.json({ items: [] })),
      http.get(apiUrl("/holdings"), () => HttpResponse.json([])),
      http.get(apiUrl("/analytics/portfolio/1"), () => HttpResponse.json(null)),
      http.get(apiUrl("/analytics/dividends"), () => HttpResponse.json(null)),
      http.get(apiUrl("/analytics/diversity-scanner"), () => HttpResponse.json(null)),
    )
    renderAccount()
    expect(await screen.findByText(/6\s?543,21/)).toBeInTheDocument()
    expect(screen.getByText(/1\s?234,56/)).toBeInTheDocument()
  })
})
