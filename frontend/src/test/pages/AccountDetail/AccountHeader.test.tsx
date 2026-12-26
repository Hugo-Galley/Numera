/** Boutons « Synchro » de l'en-tête : présents seulement si les connexions automatiques (alpha) sont activées. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { AccountHeader } from "@/pages/AccountDetail/AccountHeader"
import type { AccountDetailView } from "@/pages/AccountDetail/useAccountDetail"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

vi.mock("@/pages/AccountDetail/TransactionDialog", () => ({ TransactionDialog: () => null }))
vi.mock("@/pages/AccountDetail/InvestmentTxDialog", () => ({ InvestmentTxDialog: () => null }))
vi.mock("@/pages/AccountDetail/SnapshotDialog", () => ({ SnapshotDialog: () => null }))
vi.mock("@/pages/AccountDetail/ZeroPointDialog", () => ({ ZeroPointDialog: () => null }))

const view = (type: string) => ({
  account: { id: 9, name: "Compte", type, currency: "EUR", valuation_mode: "snapshot", logo: null },
  isInvestment: type === "investissement",
  loadData: vi.fn(), setImportOpen: vi.fn(), setReconcileOpen: vi.fn(),
}) as unknown as AccountDetailView

describe("AccountHeader", () => {
  it.each(["courant", "investissement"])("compte %s : pas de bouton Synchro tant que l'alpha est éteinte", async (type) => {
    let read = 0
    server.use(http.get(apiUrl("/connections/settings"), () => { read += 1; return HttpResponse.json({ enabled: false }) }))
    renderWithProviders(<AccountHeader ctx={view(type)} />, { auth: true })

    await waitFor(() => expect(read).toBe(1))
    expect(screen.queryByText("Synchro")).not.toBeInTheDocument()
  })

  it.each(["courant", "investissement"])("compte %s : bouton Synchro et pastille Alpha une fois activée", async (type) => {
    server.use(
      http.get(apiUrl("/connections/settings"), () => HttpResponse.json({ enabled: true })),
      http.get(apiUrl("/connections"), () => HttpResponse.json([])),
    )
    const { user } = renderWithProviders(<AccountHeader ctx={view(type)} />, { auth: true })

    await user.click(await screen.findByText("Synchro"))
    expect(await screen.findByText("Alpha")).toBeInTheDocument()
  })
})
