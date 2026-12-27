/** Section « Groupes du Sankey » : créer, modifier, ordonner et supprimer, l'ordre et les noms venant du backend. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { CategoriesTab } from "@/components/classement/CategoriesTab"
import type { CategoryGroup } from "@/components/classement/CategoriesTab/types"
import { makeCategory } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

const FIXE: CategoryGroup = { id: 1, name: "Fixe", color: "#6366f1", position: 1 }
const LOISIRS: CategoryGroup = { id: 2, name: "Loisirs", color: null, position: 2 }

async function setup(status = 200) {
  const sent: { method: string; path: string; body: unknown }[] = []
  const record = async ({ request }: { request: Request }) => {
    const body = request.method === "DELETE" ? null : await request.json()
    sent.push({ method: request.method, path: new URL(request.url).pathname.replace(/^.*(?=\/category-groups)/, ""), body })
    if (request.method === "DELETE") return new HttpResponse(null, { status: 204 })
    return HttpResponse.json(status === 200 ? FIXE : { detail: "KO" }, { status })
  }
  server.use(
    http.get(apiUrl("/categories"), () => HttpResponse.json([{ ...makeCategory({ id: 5, name: "Sport" }), group_id: 2, group: "Loisirs" }])),
    http.get(apiUrl("/category-groups"), () => HttpResponse.json([FIXE, LOISIRS])),
    http.post(apiUrl("/category-groups"), record),
    http.patch(apiUrl("/category-groups/:id"), record),
    http.delete(apiUrl("/category-groups/:id"), record),
  )
  const { user } = renderWithProviders(<CategoriesTab />, { route: "/classement", auth: true })
  const list = await screen.findByRole("list", { name: "Groupes du Sankey" })
  await within(list).findByText("Fixe")
  return { user, list, sent }
}

describe("GroupsSection", () => {
  it("liste les groupes dans l'ordre reçu, avec leur nombre de catégories", async () => {
    const { list } = await setup()
    const rows = within(list).getAllByRole("listitem").map((row) => row.textContent)
    expect(rows).toEqual(["Fixe0 catégorie", "Loisirs1 catégorie"])
    expect(screen.getByText(/n'a pas d'effet sur une catégorie de rôle Épargne ou Investissement/)).toBeInTheDocument()
  })

  it("monter et descendre envoient le rang voulu ; les extrémités sont bloquées", async () => {
    const { user, sent } = await setup()
    expect(screen.getByRole("button", { name: "Monter Fixe" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Descendre Loisirs" })).toBeDisabled()
    await user.click(screen.getByRole("button", { name: "Monter Loisirs" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "Descendre Fixe" })).toBeEnabled())
    await user.click(screen.getByRole("button", { name: "Descendre Fixe" }))
    await waitFor(() => expect(sent).toEqual([
      { method: "PATCH", path: "/category-groups/2", body: { position: 1 } },
      { method: "PATCH", path: "/category-groups/1", body: { position: 2 } },
    ]))
  })

  it("crée un groupe avec sa couleur", async () => {
    const { user, sent } = await setup()
    await user.click(screen.getByRole("button", { name: "Nouveau groupe" }))
    const dialog = await screen.findByRole("dialog")
    await user.click(within(dialog).getByLabelText("Nom"))
    await user.paste(" Voyages ")
    await user.click(within(dialog).getByRole("button", { name: "Orange" }))
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }))
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(sent).toEqual([{ method: "POST", path: "/category-groups", body: { name: "Voyages", color: "#f97316" } }])
  })

  it("nom déjà pris : message clair, le dialogue reste ouvert", async () => {
    const { user } = await setup(409)
    await user.click(screen.getByRole("button", { name: "Modifier le groupe Loisirs" }))
    await user.click(await screen.findByRole("button", { name: "Enregistrer" }))
    expect(await screen.findByText("Un groupe porte déjà ce nom")).toBeInTheDocument()
    expect(screen.getByRole("dialog")).toBeInTheDocument()
  })

  it("la suppression annonce les catégories concernées avant d'agir", async () => {
    const { user, sent } = await setup()
    await user.click(screen.getByRole("button", { name: "Supprimer le groupe Loisirs" }))
    const dialog = await screen.findByRole("dialog", { name: "Confirmer" })
    expect(dialog).toHaveTextContent("Supprimer le groupe « Loisirs » ? 1 catégorie restera, sans groupe.")
    expect(sent).toEqual([])
    await user.click(within(dialog).getByRole("button", { name: "Supprimer" }))
    await waitFor(() => expect(sent).toEqual([{ method: "DELETE", path: "/category-groups/2", body: null }]))
  })
})
