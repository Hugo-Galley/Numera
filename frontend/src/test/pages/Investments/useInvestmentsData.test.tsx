/** Données de la page Investissements : chargement, scanner sans position, actualisation des compositions, drill-down. */
import type { ReactNode } from "react"
import { act, renderHook, screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { MemoryRouter, Route, Routes } from "react-router-dom"
import { Toaster } from "@/components/ui/sonner"
import { useInvestmentsData } from "@/pages/Investments/useInvestmentsData"
import { LocationDisplay } from "@/test/support/LocationDisplay"
import { apiUrl } from "@/test/support/handlers"
import { server } from "@/test/support/server"

const allocation = { total_current_value: 15000, items: [
  { account_id: 4, account_name: "PEA", current_value: 10000, percentage: 66.67 },
  { account_id: 5, account_name: "CTO", current_value: 5000, percentage: 33.33 },
] }
const advanced = { by_asset_class: [] }
const scanner = (count: number) => ({ totals: { holdings_count: count }, alerts: [] })

const wrapper = ({ children }: { children: ReactNode }) => (
  <MemoryRouter initialEntries={["/investments"]}>
    <Routes><Route path="*" element={<>{children}<LocationDisplay /></>} /></Routes>
    <Toaster />
  </MemoryRouter>
)

function serve({ scannerCount = 2, allocationStatus = 200 } = {}) {
  let scannerLoads = 0
  server.use(
    http.get(apiUrl("/analytics/investments-allocation"), () =>
      allocationStatus === 200 ? HttpResponse.json(allocation) : new HttpResponse(null, { status: allocationStatus })),
    http.get(apiUrl("/analytics/investments-allocation-advanced"), () => HttpResponse.json(advanced)),
    http.get(apiUrl("/analytics/diversity-scanner"), () => { scannerLoads++; return HttpResponse.json(scanner(scannerCount)) }),
  )
  return { scannerLoads: () => scannerLoads }
}

describe("useInvestmentsData", () => {
  it("charge les allocations, le scanner, et prépare les données du graphique", async () => {
    serve()
    const { result } = renderHook(() => useInvestmentsData(), { wrapper })

    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.advancedAllocation).toEqual(advanced)
    expect(result.current.diversity?.totals.holdings_count).toBe(2)
    expect(result.current.chartData).toEqual([
      { name: "PEA", value: 10000, percentage: 66.67, id: 4 },
      { name: "CTO", value: 5000, percentage: 33.33, id: 5 },
    ])
  })

  it("sans position, le scanner reste vide sans erreur", async () => {
    serve({ scannerCount: 0 })
    const { result } = renderHook(() => useInvestmentsData(), { wrapper })

    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.diversity).toBeNull()
    expect(result.current.allocation).not.toBeNull()
  })

  it("un échec du chargement de l'allocation est signalé et termine le chargement", async () => {
    serve({ allocationStatus: 500 })
    const { result } = renderHook(() => useInvestmentsData(), { wrapper })

    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.allocation).toBeNull()
    // L'échec se lit dans l'état d'erreur de la page (avec « Réessayer »), pas dans un toast
    expect(result.current.failed).toBe(true)
  })

  it("actualiser les compositions relance l'émetteur puis relit le scanner", async () => {
    const loads = serve()
    let posted = 0
    server.use(http.post(apiUrl("/etf-profiles/refresh-held"), () => { posted++; return HttpResponse.json({ refreshed: 3 }) }))
    const { result } = renderHook(() => useInvestmentsData(), { wrapper })
    await waitFor(() => expect(result.current.loading).toBe(false))

    await act(() => result.current.refreshCompositions())

    expect(posted).toBe(1)
    expect(loads.scannerLoads()).toBe(2)
    expect(result.current.refreshingCompositions).toBe(false)
    expect(await screen.findByText("3 compositions actualisées")).toBeInTheDocument()
  })

  it("une actualisation en échec prévient l'utilisateur", async () => {
    serve()
    server.use(http.post(apiUrl("/etf-profiles/refresh-held"), () => new HttpResponse(null, { status: 502 })))
    const { result } = renderHook(() => useInvestmentsData(), { wrapper })
    await waitFor(() => expect(result.current.loading).toBe(false))

    await act(() => result.current.refreshCompositions())

    expect(await screen.findByText("Impossible d'actualiser les compositions")).toBeInTheDocument()
    expect(result.current.refreshingCompositions).toBe(false)
  })

  it("un clic sur un compte ouvre sa page", async () => {
    serve()
    const { result } = renderHook(() => useInvestmentsData(), { wrapper })
    await waitFor(() => expect(result.current.loading).toBe(false))

    act(() => result.current.handleAccountClick(4))

    expect(screen.getByLabelText("adresse")).toHaveTextContent("/accounts/4")
  })

  it("le drill-down lit les lignes et le nom où que Recharts les place", async () => {
    serve()
    const { result } = renderHook(() => useInvestmentsData(), { wrapper })
    await waitFor(() => expect(result.current.loading).toBe(false))
    const items = [{ account_id: 4, account_name: "PEA", value: 10 }]
    const { getDrilldownItems, getDrilldownTitle } = result.current

    expect(getDrilldownItems({ items })).toEqual(items)
    expect(getDrilldownItems({ payload: { items } })).toEqual(items)
    expect(getDrilldownItems({ payload: { payload: { items } } })).toEqual(items)
    expect(getDrilldownItems(null)).toEqual([])
    expect(getDrilldownTitle("Secteur", { payload: { payload: { name: "Technologie" } } })).toBe("Secteur : Technologie")
    expect(getDrilldownTitle("Secteur", null)).toBe("Secteur")
  })
})
