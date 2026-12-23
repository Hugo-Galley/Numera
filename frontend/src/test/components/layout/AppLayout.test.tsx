/** Mise en page réelle après connexion : menu, barre mobile, confidentialité, hors-ligne, gestes de la PWA, réglage d'ouverture. */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { Route, Routes } from "react-router-dom"
import { AppLayout } from "@/components/layout/AppLayout"
import { makeOnboarding, makeProfile } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { LocationDisplay } from "@/test/support/LocationDisplay"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

function setup(route = "/settings") {
  server.use(
    http.get(apiUrl("/salary/work-time"), () => HttpResponse.json({ available: false })),
    http.get(apiUrl("/onboarding"), () => HttpResponse.json(makeOnboarding())),
    http.get(apiUrl("/health"), () => HttpResponse.json({ status: "ok", demo: true })),
    http.get(apiUrl("/admin/profile"), () => HttpResponse.json(makeProfile({ privacy_on_start: true }))),
  )
  return renderWithProviders(
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="*" element={<LocationDisplay />} />
      </Route>
    </Routes>,
    { route, auth: true },
  )
}

const mobileNav = () => screen.getByRole("navigation", { name: "Navigation principale" })

describe("AppLayout", () => {
  it("affiche la page, le bandeau de démo et masque les montants si le profil le demande", async () => {
    setup()

    expect(await screen.findByRole("status", { name: "adresse" })).toHaveTextContent("/settings")
    expect(await screen.findByText(/données fictives/)).toBeInTheDocument()
    expect((await screen.findAllByRole("button", { name: "Afficher les montants" })).length).toBeGreaterThan(0)
  })

  it("barre mobile : change de page et « Plus » ouvre le menu complet", async () => {
    const { user } = setup()
    await screen.findByRole("status", { name: "adresse" })

    await user.click(within(mobileNav()).getByRole("link", { name: "Comptes" }))
    expect(screen.getByRole("status", { name: "adresse" })).toHaveTextContent("/accounts")

    await user.click(within(mobileNav()).getByRole("button", { name: "Plus" }))
    expect(await screen.findByRole("dialog")).toBeInTheDocument()
  })

  it("connexion réseau perdue puis retrouvée : le bandeau hors-ligne suit", async () => {
    setup()
    await screen.findByRole("status", { name: "adresse" })
    const online = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false)

    act(() => { window.dispatchEvent(new Event("offline")) })
    expect(screen.getByText(/hors ligne/i)).toBeInTheDocument()

    online.mockReturnValue(true)
    act(() => { window.dispatchEvent(new Event("online")) })
    expect(screen.queryByText(/hors ligne/i)).not.toBeInTheDocument()
  })

  it("PWA installée : tirer la page vers le bas montre l'indicateur, relâcher trop tôt l'efface", async () => {
    vi.spyOn(window, "matchMedia").mockImplementation((query) => ({
      matches: query.includes("standalone"), media: query, onchange: null, addEventListener: () => undefined,
      removeEventListener: () => undefined, addListener: () => undefined, removeListener: () => undefined, dispatchEvent: () => false,
    }))
    const { container } = setup()
    await screen.findByRole("status", { name: "adresse" })
    const main = screen.getByRole("main")
    const indicator = () => container.querySelector(".lucide-refresh-cw")

    fireEvent.touchStart(main, { touches: [{ clientX: 200, clientY: 100 }] })
    fireEvent.touchMove(main, { touches: [{ clientX: 200, clientY: 160 }] })
    expect(indicator()).toBeInTheDocument()

    fireEvent.touchEnd(main)
    await waitFor(() => expect(indicator()).not.toBeInTheDocument())
  })
})
