/** Connexions automatiques (alpha) : éteintes par défaut, avertissement visible, confirmation avant activation. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { AlphaConnectionsCard } from "@/components/settings/AlphaConnectionsCard"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

const TOGGLE = { name: "Connexions automatiques" }

function serve(initial: boolean) {
  const puts: unknown[] = []
  server.use(
    http.get(apiUrl("/connections/settings"), () => HttpResponse.json({ enabled: initial })),
    http.put(apiUrl("/connections/settings"), async ({ request }) => {
      const body = await request.json()
      puts.push(body)
      return HttpResponse.json(body)
    }),
  )
  return puts
}

async function readyToggle() {
  const toggle = await screen.findByRole("switch", TOGGLE)
  await waitFor(() => expect(toggle).toBeEnabled())
  return toggle
}

describe("AlphaConnectionsCard", () => {
  it("est éteinte par défaut, porte la pastille Alpha et cache la configuration bancaire", async () => {
    const { user } = renderWithProviders(<AlphaConnectionsCard />, { auth: true })

    expect(await readyToggle()).not.toBeChecked()
    expect(screen.getByText("Alpha")).toBeInTheDocument()
    expect(screen.getByText(/ça peut ne pas marcher/)).toBeInTheDocument()
    expect(screen.queryByText("Connexion bancaire (Enable Banking)")).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Ce que veut dire « alpha »" }))
    expect(await screen.findByText(/arriver en double/)).toBeInTheDocument()
  })

  it("ne s'active qu'après confirmation, puis montre la configuration bancaire", async () => {
    const puts = serve(false)
    const { user } = renderWithProviders(<AlphaConnectionsCard />, { auth: true })

    await user.click(await readyToggle())
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Annuler" }))
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(puts).toEqual([])
    expect(await readyToggle()).not.toBeChecked()

    await user.click(await readyToggle())
    await user.click(await screen.findByRole("button", { name: "Activer quand même" }))
    await waitFor(() => expect(puts).toEqual([{ enabled: true }]))
    expect(await screen.findByText("Connexion bancaire (Enable Banking)")).toBeInTheDocument()
  })

  it("se désactive sans confirmation", async () => {
    const puts = serve(true)
    const { user } = renderWithProviders(<AlphaConnectionsCard />, { auth: true })

    await user.click(await readyToggle())
    await waitFor(() => expect(puts).toEqual([{ enabled: false }]))
    await waitFor(() => expect(screen.queryByText("Connexion bancaire (Enable Banking)")).not.toBeInTheDocument())
  })
})
