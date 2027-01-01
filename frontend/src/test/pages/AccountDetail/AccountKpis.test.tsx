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

  it("recherche texte : la dépense moyenne vient du serveur, filtrée par la même recherche sur tout l'historique", async () => {
    serveAccount([
      makeTransaction({ id: 5, merchant: "Carrefour", amount: 30, type: "Sortie" }),
      makeTransaction({ id: 6, merchant: "Lidl", amount: 70, type: "Sortie" }),
    ])
    const searches: (string | null)[] = []
    server.use(http.get(apiUrl("/analytics/account-flow-summary"), ({ request }) => {
      const search = new URL(request.url).searchParams.get("search")
      searches.push(search)
      return HttpResponse.json({
        currency: "EUR", monthly_net_flow: 0, prev_monthly_net_flow: 0, monthly_variation: null,
        // Valeur qu'aucune moyenne des lignes chargées ne donnerait : le client ne recalcule rien
        avg_expense: search ? 41.17 : 50,
      })
    }))
    const { user } = renderAccount()
    expect(await screen.findByText(/50,00/)).toBeInTheDocument()

    await user.type(screen.getByPlaceholderText(/Rechercher/), "carre")

    expect(await screen.findByText(/41,17/)).toBeInTheDocument()
    expect(searches).toContain("carre")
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

  it("compte en dollars : net investi et gain s'affichent dans la devise du compte, pas en euros", async () => {
    serveAccount([], { ...makeAccount({ id: 1, name: "Ledger", type: "investissement" }), currency: "USD" })
    server.use(
      http.get(apiUrl("/accounts"), () => HttpResponse.json([])),
      http.get(apiUrl("/analytics/investments/1"), () => HttpResponse.json({
        totals: { current_value: 418.67, net_invested: 712.39, gain_eur: -293.72, performance_pct: -41.23 }, transactions: [], value_series: [],
      })),
      http.get(apiUrl("/analytics/investments/1/performance-history"), () => HttpResponse.json({ items: [] })),
      http.get(apiUrl("/holdings"), () => HttpResponse.json([])),
      http.get(apiUrl("/analytics/portfolio/1"), () => HttpResponse.json(null)),
      http.get(apiUrl("/analytics/dividends"), () => HttpResponse.json(null)),
      http.get(apiUrl("/analytics/diversity-scanner"), () => HttpResponse.json(null)),
    )
    renderAccount()
    expect(await screen.findByText(/712,39/)).toHaveTextContent("$")
    expect(screen.getByText(/293,72/)).toHaveTextContent("$")
  })
})

describe("AccountKpis : chargement du résumé de flux", () => {
  const summary = (variation: number) => ({ currency: "EUR", monthly_net_flow: -320, prev_monthly_net_flow: 150, monthly_variation: variation, avg_expense: 20 })

  it("une réponse lente d'un filtre précédent n'écrase pas celle du filtre courant", async () => {
    // Hors janvier : sinon « Ce mois-ci » et « Cette année » commencent le même jour
    vi.useFakeTimers({ toFake: ["Date"], now: new Date(2026, 5, 15) })
    onTestFinished(() => void vi.useRealTimers())
    serveAccount([makeTransaction({ id: 5, merchant: "Boulangerie" })])
    let releaseSlow!: () => void
    const slow = new Promise<void>((resolve) => (releaseSlow = resolve))
    server.use(
      http.get(apiUrl("/analytics/account-flow-summary"), async ({ request }) => {
        const start = new URL(request.url).searchParams.get("start_date")
        if (!start) return HttpResponse.json(summary(-11.1))
        // « Ce mois-ci » (début du mois) répond après « Cette année » (1er janvier)
        if (!start.includes("-01-01")) {
          await slow
          return HttpResponse.json(summary(-22.2))
        }
        return HttpResponse.json(summary(-33.3))
      }),
    )
    const { user } = renderAccount()
    expect(await screen.findByText(/11,1/)).toBeInTheDocument()

    // Le sélecteur affiche « Période rapide » tant qu'aucune période n'est choisie, puis la période choisie
    const quick = () => screen.getAllByRole("combobox").find((el) => /Période rapide|Ce mois-ci|Cette année/.test(el.textContent ?? ""))!
    await user.click(quick())
    await user.click(await screen.findByRole("option", { name: "Ce mois-ci" }))
    await user.click(quick())
    await user.click(await screen.findByRole("option", { name: "Cette année" }))
    expect(await screen.findByText(/33,3/)).toBeInTheDocument()

    releaseSlow()
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(screen.queryByText(/22,2/)).not.toBeInTheDocument()
    expect(screen.getByText(/33,3/)).toBeInTheDocument()
  })
})
