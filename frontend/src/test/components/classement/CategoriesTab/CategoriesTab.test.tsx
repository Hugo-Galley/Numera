/** Onglet Catégories : un chargement en échec se dit (état d'erreur + Réessayer), il ne ressemble pas à une grille vide. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { CategoriesTab } from "@/components/classement/CategoriesTab"
import { makeCategory } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { openSection } from "@/test/support/sections"

describe("CategoriesTab : échec de chargement", () => {
  it("état d'erreur, puis Réessayer relit la liste", async () => {
    let calls = 0
    server.use(
      http.get(apiUrl("/categories"), () => {
        calls += 1
        return calls === 1 ? HttpResponse.json({ detail: "KO" }, { status: 500 }) : HttpResponse.json([makeCategory({ id: 1, name: "Courses" })])
      }),
    )
    const { user } = renderWithProviders(<CategoriesTab />, { route: "/classement", auth: true })

    expect(await screen.findByRole("alert")).toHaveTextContent("Erreur chargement catégories")
    await user.click(screen.getByRole("button", { name: "Réessayer" }))
    expect(await screen.findByText("Courses")).toBeInTheDocument()
  })
})

describe("CategoriesTab : rôle d'une catégorie", () => {
  const serve = (categories: ReturnType<typeof makeCategory>[]) => {
    const sent: Record<string, unknown>[] = []
    const record = async ({ request }: { request: Request }) => {
      sent.push((await request.json()) as Record<string, unknown>)
      return HttpResponse.json(categories[0] ?? makeCategory())
    }
    server.use(http.get(apiUrl("/categories"), () => HttpResponse.json(categories)), http.post(apiUrl("/categories"), record), http.patch(apiUrl("/categories/:id"), record))
    return sent
  }

  it("à la création, `role` n'est pas envoyé si personne n'y a touché", async () => {
    const sent = serve([])
    const { user } = renderWithProviders(<CategoriesTab />, { route: "/classement", auth: true })

    await user.click(await screen.findByRole("button", { name: "Nouvelle catégorie" }))
    await user.click(screen.getByLabelText("Nom"))
    await user.paste("Épargne")
    await openSection(user, "Rôle et groupe")
    expect(screen.getByRole("combobox", { name: "Rôle" })).toHaveTextContent("Selon le nom")
    await user.click(screen.getByRole("button", { name: "Créer la catégorie" }))
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).not.toHaveProperty("role")
  })

  it("choisir « Aucun » à la création envoie `role: null`", async () => {
    const sent = serve([])
    const { user } = renderWithProviders(<CategoriesTab />, { route: "/classement", auth: true })

    await user.click(await screen.findByRole("button", { name: "Nouvelle catégorie" }))
    await user.click(screen.getByLabelText("Nom"))
    await user.paste("Livrets")
    await openSection(user, "Rôle et groupe")
    await user.click(screen.getByRole("combobox", { name: "Rôle" }))
    await user.click(await screen.findByRole("option", { name: "Aucun" }))
    await user.click(screen.getByRole("button", { name: "Créer la catégorie" }))
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).toHaveProperty("role", null)
  })

  it("le rôle s'affiche sur la carte et se change à la modification", async () => {
    const sent = serve([makeCategory({ id: 7, name: "Livrets", role: "epargne" })])
    const { user } = renderWithProviders(<CategoriesTab />, { route: "/classement", auth: true })

    expect(await screen.findByText("Épargne")).toBeInTheDocument()
    await user.click(screen.getAllByRole("button", { name: "Modifier" })[0])
    await openSection(user, "Rôle et groupe")
    await user.click(screen.getByRole("combobox", { name: "Rôle" }))
    await user.click(await screen.findByRole("option", { name: "Investissement" }))
    expect(screen.getByText("Compté comme investi, jamais comme une dépense.")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Enregistrer les modifications" }))
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).toHaveProperty("role", "investissement")
  })
})
