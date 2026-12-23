/** Tableau de bord d'un compte en dollars : chaque montant porte la devise dans laquelle le backend le renvoie. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import Dashboard from "@/pages/Dashboard"
import { WorkTimeProvider } from "@/providers/WorkTimeProvider"
import { safeStorage } from "@/lib/storage"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

vi.mock("@/components/month-review/MonthReviewReminder", () => ({ MonthReviewReminder: () => null }))

const DOLLAR_ACCOUNT = { id: 2, name: "Compte US", type: "courant", currency: "USD", active: true, last_verified_at: "2026-06-14T00:00:00" }

/** Backend : devise du compte avec `account_id`, euros sans ; les abonnements sont toujours en euros. */
function serveDashboard({ accounts = () => HttpResponse.json([DOLLAR_ACCOUNT]) as Response } = {}) {
  const view = (request: Request) => (new URL(request.url).searchParams.get("account_id") ? "USD" : "EUR")
  server.use(
    http.get(apiUrl("/salary/work-time"), () => HttpResponse.json({ available: false })),
    http.get(apiUrl("/accounts"), accounts),
    http.get(apiUrl("/analytics/budget-period"), () => HttpResponse.json({ current: { year: 2026, month: 6 }, start: "2026-06-01", end: "2026-06-30" })),
    http.get(apiUrl("/analytics/budget"), ({ request }) =>
      HttpResponse.json({ base_currency: view(request), revenus_totaux: 1111, depenses_totales: 222, depenses_reelles: 222, solde_actuel: 333, solde_du_mois: 889, mis_de_cote: 0 })),
    http.get(apiUrl("/analytics/subscriptions"), () =>
      HttpResponse.json({
        total_monthly: 44.44, total_annual: 533.28, price_changes: [],
        subscriptions: [{ name: "Netflix", category_name: "Abonnement", monthly_cost: 44.44, annual_cost: 533.28, status: "active", amount: 50, frequency: "monthly", is_recurring_entity: true, counts_in_total: true }],
      })),
    http.get(apiUrl("/analytics/insights"), () =>
      HttpResponse.json({
        health_score: { total_score: 50, metrics: [{ name: "Trésorerie", value: 1480.99, unit: "$", status: "good", score: 1, max_score: 20 }] },
        insights: [
          { key: "a", type: "anomaly", title: "Grosse dépense", description: "", value: 777, unit: "$", severity: "high" },
          { key: "b", type: "anomaly", title: "Abonnements en hausse", description: "", value: 66, unit: "€", severity: "medium" },
        ],
      })),
    http.get(apiUrl("/analytics/:route"), ({ params }) =>
      HttpResponse.json(["kpi-history", "budget-alerts", "tags"].includes(String(params.route)) ? [] : { items: [], nodes: [], links: [], points: [], events: [] })),
    http.get(apiUrl("/month-review/closures"), () => HttpResponse.json([])),
    http.get(apiUrl("/financial-events"), () => HttpResponse.json([])),
  )
}

/** Textes affichés, espaces insécables remplacées. */
const text = () => (document.body.textContent ?? "").replace(/\s/g, " ")

describe("Dashboard : devise des montants", () => {
  it("compte en dollars : les indicateurs sont en dollars", async () => {
    safeStorage.setItem("dashboard-account", "2")
    serveDashboard()
    renderWithProviders(<WorkTimeProvider><Dashboard /></WorkTimeProvider>, { auth: true })

    await waitFor(() => expect(text()).toContain("1 111,00 $"))
    expect(text()).not.toContain("1 111,00 €")
  })

  it("liste des comptes indisponible : la devise vient de la réponse (`base_currency`)", async () => {
    safeStorage.setItem("dashboard-account", "2")
    serveDashboard({ accounts: () => HttpResponse.json({ detail: "KO" }, { status: 500 }) })
    renderWithProviders(<WorkTimeProvider><Dashboard /></WorkTimeProvider>, { auth: true })

    await waitFor(() => expect(text()).toContain("1 111,00 $"))
  })

  it("vue globale : euros, même avec un compte en dollars", async () => {
    serveDashboard()
    renderWithProviders(<WorkTimeProvider><Dashboard /></WorkTimeProvider>, { auth: true })

    await waitFor(() => expect(text()).toContain("1 111,00 €"))
    expect(text()).not.toContain("$")
  })

  it("onglet Dépenses d'un compte en dollars : les abonnements, renvoyés en euros, restent en euros", async () => {
    safeStorage.setItem("dashboard-account", "2")
    serveDashboard()
    const { user } = renderWithProviders(<WorkTimeProvider><Dashboard /></WorkTimeProvider>, { auth: true })
    await waitFor(() => expect(text()).toContain("1 111,00 $"))

    await user.click(screen.getByRole("tab", { name: "Dépenses" }))

    await waitFor(() => expect(text()).toContain("44,44 €"))
    expect(text()).not.toContain("44,44 $")
  })

  it("onglet Analyse d'un compte en dollars : chaque valeur suit son unité", async () => {
    safeStorage.setItem("dashboard-account", "2")
    serveDashboard()
    const { user } = renderWithProviders(<WorkTimeProvider><Dashboard /></WorkTimeProvider>, { auth: true })
    await waitFor(() => expect(text()).toContain("1 111,00 $"))

    await user.click(screen.getByRole("tab", { name: "Analyse" }))

    await waitFor(() => expect(text()).toContain("+777,00 $"))
    expect(text()).toContain("+66,00 €")
    expect(text()).toContain("1 480,99 $")
  })
})
