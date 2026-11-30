/** KPI du mois d'un compte courant : la période en cours est signalée comme incomplète (audit visuel). */
import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { makeTransaction } from "@/test/support/factories"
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
})

describe("AccountKpis : chargement du résumé de flux", () => {
  const summary = (variation: number) => ({ currency: "EUR", monthly_net_flow: -320, prev_monthly_net_flow: 150, monthly_variation: variation, avg_expense: 20 })

  it("une réponse lente d'un filtre précédent n'écrase pas celle du filtre courant", async () => {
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
