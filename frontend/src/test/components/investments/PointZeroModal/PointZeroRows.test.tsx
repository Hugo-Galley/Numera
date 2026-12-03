/** Lignes du Point Zéro, seules : chargement, état vide, valeur estimée, suggestion, saisie des parts et retrait. */
import { fireEvent, screen } from "@testing-library/react"
import { renderWithProviders } from "@/test/support/render"
import { partial } from "@/test/support/partial"
import { PointZeroRows } from "@/components/investments/PointZeroModal/PointZeroRows"
import type { BaselineRow } from "@/components/investments/PointZeroModal/types"
import type { PointZeroModalCtx } from "@/components/investments/PointZeroModal/usePointZeroModal"

const world: BaselineRow = { ticker: "CW8.PA", asset_name: "Amundi MSCI World", isin: "LU1681043599", quantity: 4,
  currency: "EUR", is_etf: true, current_price: 500, current_price_eur: 500 }
const apple: BaselineRow = { ticker: "AAPL", asset_name: "Apple", isin: null, quantity: 0, currency: "USD", is_etf: false,
  current_price: 270, current_price_eur: 250, is_suggestion: true }

function setup(rows: BaselineRow[] = [world, apple], loadingSuggestions = false) {
  const handleRemoveRow = vi.fn()
  const handleUpdateRow = vi.fn()
  const ctx = partial<PointZeroModalCtx>({ rows, loadingSuggestions, handleRemoveRow, handleUpdateRow })
  const view = renderWithProviders(<PointZeroRows ctx={ctx} />)
  return { ...view, handleRemoveRow, handleUpdateRow }
}

describe("PointZeroRows", () => {
  it("pendant la détection des actifs, un message d'attente remplace le tableau", () => {
    setup([], true)

    expect(screen.getByText("Détection automatique de tes actifs...")).toBeInTheDocument()
    expect(screen.queryByText("Aucun actif dans cet état des lieux.")).not.toBeInTheDocument()
  })

  it("sans ligne, invite à rechercher un titre", () => {
    setup([])

    expect(screen.getByText("Aucun actif dans cet état des lieux.")).toBeInTheDocument()
    expect(screen.getByText("Recherche tes actions et ETF ci-dessus pour les ajouter.")).toBeInTheDocument()
  })

  it("chaque ligne montre son cours, sa valeur estimée et son type ; une suggestion à 0 part est signalée", () => {
    setup()

    expect(screen.getAllByText(/2\s000,00\s€/).length).toBeGreaterThan(0) // 4 parts × 500 €
    expect(screen.getAllByText(/^270,00\s\$US$/).length).toBeGreaterThan(0)
    expect(screen.getByText(/~250,00\s€/)).toBeInTheDocument() // cours converti, bureau seulement
    expect(screen.getAllByText("Suggéré")).toHaveLength(2) // carte mobile + ligne de bureau, Apple seulement
    expect(screen.getAllByText("ETF")).toHaveLength(2)
  })

  it("la saisie des parts remonte un nombre, vide = 0", () => {
    const { handleUpdateRow } = setup()
    const [worldParts] = screen.getAllByLabelText("Parts")

    fireEvent.change(worldParts, { target: { value: "7.5" } })
    fireEvent.change(worldParts, { target: { value: "" } })

    expect(handleUpdateRow.mock.calls).toEqual([[0, "quantity", 7.5], [0, "quantity", 0]])
  })

  it("retirer une ligne (mobile ou bureau) remonte son rang", async () => {
    const { user, handleRemoveRow } = setup()

    await user.click(screen.getAllByRole("button", { name: "Retirer cette ligne" })[1])
    await user.click(screen.getAllByRole("button", { name: "Supprimer" })[0])

    expect(handleRemoveRow.mock.calls).toEqual([[1], [0]])
  })
})
