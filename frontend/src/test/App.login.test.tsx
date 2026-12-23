/** Écran de connexion dans l'application réelle : ses messages s'affichent (l'écran est hors d'`AppLayout`). */
import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { App } from "@/App"
import { apiUrl } from "@/test/support/handlers"
import { server } from "@/test/support/server"

afterAll(() => window.history.replaceState(null, "", "/"))

it("identifiants refusés : le message du serveur est visible", async () => {
  server.use(http.post(apiUrl("/auth/token"), () => HttpResponse.json({ detail: "Identifiants invalides" }, { status: 401 })))
  window.history.replaceState(null, "", "/login")
  const user = userEvent.setup()
  render(<App />)

  await user.type(await screen.findByLabelText("Utilisateur"), "admin")
  await user.type(screen.getByLabelText("Mot de passe"), "faux")
  await user.click(screen.getByRole("button", { name: "Se connecter" }))

  expect(await screen.findByText("Identifiants invalides")).toBeInTheDocument()
})
