/** Assistant de premier lancement : parcours complet, passage, rejeu ; l'état part toujours au serveur. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { Route, Routes } from "react-router-dom"
import { makeOnboarding } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { LocationDisplay } from "@/test/support/LocationDisplay"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import Onboarding from "@/pages/Onboarding"
import { OnboardingProvider } from "@/providers/OnboardingProvider"

type Body = Record<string, unknown>

function setup(state = makeOnboarding()) {
  const puts: Body[] = []
  const posts: { categories: Body[]; accounts: Body[] } = { categories: [], accounts: [] }
  server.use(
    http.get(apiUrl("/onboarding"), () => HttpResponse.json(state)),
    http.put(apiUrl("/onboarding"), async ({ request }) => {
      const body = (await request.json()) as Body
      puts.push(body)
      state = { ...state, ...body } as typeof state
      return HttpResponse.json(state)
    }),
    http.post(apiUrl("/onboarding/categories"), async ({ request }) => {
      posts.categories.push((await request.json()) as Body)
      return HttpResponse.json({ created: 8 })
    }),
    http.post(apiUrl("/accounts"), async ({ request }) => {
      posts.accounts.push((await request.json()) as Body)
      return HttpResponse.json({ id: 1 })
    }),
  )
  const view = renderWithProviders(
    <OnboardingProvider>
      <Routes>
        <Route path="/onboarding" element={<Onboarding />} />
        <Route path="*" element={<LocationDisplay />} />
      </Routes>
    </OnboardingProvider>,
    { auth: true, route: "/onboarding" },
  )
  return { ...view, puts, posts }
}

describe("Onboarding", () => {
  it("parcourt les étapes, enregistre chaque choix côté serveur puis termine", async () => {
    const { user, puts, posts } = setup()

    await user.click(await screen.findByRole("checkbox", { name: /Investissements/ }))
    await user.click(screen.getByRole("button", { name: "Continuer" }))
    await waitFor(() => expect(puts).toEqual([{ focus: ["budget", "loans", "savings"] }]))

    await user.click(await screen.findByRole("radio", { name: /Détaillé/ }))
    await user.click(screen.getByRole("button", { name: "Appliquer et continuer" }))
    await waitFor(() => expect(posts.categories).toEqual([{ preset: "detaille" }]))

    await user.type(await screen.findByLabelText("Nom du compte"), "Boursorama")
    await user.click(screen.getByRole("button", { name: "Créer le compte" }))
    await waitFor(() => expect(posts.accounts).toHaveLength(1))
    expect(posts.accounts[0]).toMatchObject({ name: "Boursorama", type: "courant", currency: "EUR" })
    await user.click(screen.getByRole("button", { name: "Continuer" }))

    expect(await screen.findByRole("link", { name: "Ouvrir l'import" })).toHaveAttribute("href", "/accounts?import=1")
    await user.click(screen.getByRole("button", { name: "Terminer et ouvrir le tableau de bord" }))

    await waitFor(() => expect(puts[puts.length - 1]).toEqual({ status: "done" }))
    expect(await screen.findByLabelText("adresse")).toHaveTextContent("/")
  })

  it("« Passer » marque l'onboarding comme passé et ramène à l'accueil", async () => {
    const { user, puts } = setup()

    await user.click(await screen.findByRole("button", { name: "Passer l'onboarding" }))

    await waitFor(() => expect(puts).toEqual([{ status: "skipped" }]))
    expect(await screen.findByLabelText("adresse")).toHaveTextContent("/")
  })

  it("sans la section budget, l'étape des catégories est sautée", async () => {
    const { user } = setup(makeOnboarding({ focus: ["investments"] }))

    await screen.findByRole("checkbox", { name: /Investissements/ })
    await user.click(screen.getByRole("checkbox", { name: /Investissements/ })) // décoche : plus rien
    expect(screen.getByRole("button", { name: "Continuer" })).toBeDisabled()
    await user.click(screen.getByRole("checkbox", { name: /Épargne/ }))
    await user.click(screen.getByRole("button", { name: "Continuer" }))

    expect(await screen.findByRole("heading", { name: "Créez votre premier compte" })).toBeInTheDocument()
    expect(screen.getByText(/Étape 2 sur 3/)).toBeInTheDocument()
  })

  it("un nom de compte vide est refusé sans appel serveur", async () => {
    const { user, posts } = setup(makeOnboarding({ focus: ["savings"] }))
    await user.click(await screen.findByRole("button", { name: "Continuer" }))

    await user.click(await screen.findByRole("button", { name: "Créer le compte" }))

    expect(await screen.findByText("Donnez un nom au compte")).toBeInTheDocument()
    expect(posts.accounts).toHaveLength(0)
  })
})
