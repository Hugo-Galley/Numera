/** Section « Bilan » : cinq onglets en sous-routes ; « Dépenses » couvre les catégories et les marchands. */
import { screen, within } from "@testing-library/react"
import { Route, Routes } from "react-router-dom"
import { renderWithProviders } from "@/test/support/render"
import { stubPage } from "@/test/support/LocationDisplay"
import ReportHub from "@/pages/ReportHub"

const PAGES = ["mois", "annee", "categories", "marchands", "revue", "comparaison"]

function renderHub(route: string) {
  return renderWithProviders(
    <Routes>
      <Route path="/bilan" element={<ReportHub />}>
        {PAGES.map((path) => <Route key={path} path={path} element={<h2>Page {path}</h2>} />)}
      </Route>
      <Route path="*" element={stubPage("ailleurs")()} />
    </Routes>,
    { route },
  )
}
const activeTab = () => within(screen.getByRole("navigation", { name: "Bilan" })).getByRole("link", { current: "page" })

describe("ReportHub", () => {
  it("propose les cinq onglets et affiche la sous-page de l'adresse", async () => {
    renderHub("/bilan/revue")

    expect(await screen.findByText("Page revue")).toBeInTheDocument()
    expect(screen.getAllByRole("link").map((link) => link.textContent)).toEqual(["Mois", "Année", "Dépenses", "Revue", "Comparaison"])
  })

  it.each([
    ["mois", "Mois"], ["annee", "Année"], ["categories", "Dépenses"], ["marchands", "Dépenses"], ["revue", "Revue"], ["comparaison", "Comparaison"],
  ])("/bilan/%s : seul l'onglet %s est mis en évidence", async (path, tab) => {
    renderHub(`/bilan/${path}`)
    await screen.findByText(`Page ${path}`)

    expect(activeTab()).toHaveTextContent(tab)
    expect(activeTab()).toHaveClass("bg-white")
  })

  it("changer d'onglet change de sous-page", async () => {
    const { user } = renderHub("/bilan/mois")
    await screen.findByText("Page mois")

    await user.click(screen.getByRole("link", { name: "Dépenses" }))

    expect(await screen.findByText("Page categories")).toBeInTheDocument()
    expect(activeTab()).toHaveTextContent("Dépenses")
  })
})
