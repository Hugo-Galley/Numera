/** Onglet Catégories : un chargement en échec se dit (état d'erreur + Réessayer), il ne ressemble pas à une grille vide. */
import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { CategoriesTab } from "@/components/classement/CategoriesTab"
import { makeCategory } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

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
