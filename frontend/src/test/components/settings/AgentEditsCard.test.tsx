import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { AgentEditsCard } from "@/components/settings/AgentEditsCard"
import { useUI } from "@/providers/UIProvider"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

const base = { created_at: "2026-06-15T08:00:00", token_name: "Claude Code", touched_transactions: 1, undone_at: null, restored_rows: null, skipped_rows: null }
const corrected = { ...base, id: 2, summary: "« CARREFOUR » corrigée" }
const created = { ...base, id: 1, summary: "Catégorie « Animaux » créée", touched_transactions: 0 }

const detail = {
  ...corrected,
  changes: [{
    entity: "transactions", row_id: 7, label: "CARREFOUR CITY", date: "2026-06-03T00:00:00", currency: "EUR", created: false,
    fields: [
      { field: "amount", before: 10, after: 12.5 },
      { field: "category_id", before: null, after: "Courses" },
      { field: "splits", before: "A : 6,00", after: null },
      { field: "is_exceptional", before: false, after: true },
      { field: "date", before: "2026-06-02T00:00:00", after: "2026-06-03T00:00:00" },
    ],
  }],
}

function setup(items: object[] = [corrected, created], hasWritableToken = false) {
  const undone: number[][] = []
  server.use(
    http.get(apiUrl("/admin/agent-edits"), ({ request }) => {
      const offset = Number(new URL(request.url).searchParams.get("offset") ?? 0)
      return HttpResponse.json({ items: items.slice(offset, offset + 20), total: items.length })
    }),
    http.get(apiUrl("/admin/agent-edits/2"), () => HttpResponse.json(detail)),
    http.post(apiUrl("/admin/agent-edits/undo"), async ({ request }) => {
      undone.push(((await request.json()) as { ids: number[] }).ids)
      return HttpResponse.json({ restored: 3, skipped: [{ entity: "transactions", label: "SNCF", reason: "Modifiée depuis" }] })
    }),
  )
  return { ...renderWithProviders(<><PrivacyToggle /><AgentEditsCard hasWritableToken={hasWritableToken} /></>), undone }
}

function PrivacyToggle() {
  const { togglePrivacyMode } = useUI()
  return <button onClick={togglePrivacyMode}>confidentialité</button>
}

describe("AgentEditsCard", () => {
  it("reste absente tant que Claude ne peut rien modifier et n'a rien modifié", async () => {
    setup([])
    await waitFor(() => expect(screen.queryByText("Modifications faites par Claude")).not.toBeInTheDocument())
  })

  it("s'annonce dès qu'un token peut modifier", async () => {
    setup([], true)
    expect(await screen.findByText("Aucune modification pour l'instant.")).toBeInTheDocument()
  })

  it("montre l'avant et l'après, montants masqués en mode confidentialité", async () => {
    const { user } = setup()
    await user.click(await screen.findByRole("button", { name: "Détail de « CARREFOUR » corrigée" }))
    expect(await screen.findByText(/CARREFOUR CITY/)).toBeInTheDocument()
    expect(screen.getByText("Montant").parentElement).toHaveTextContent(/10,00.€ → 12,50.€/)
    expect(screen.getByText("Catégorie").parentElement).toHaveTextContent("aucun → Courses")
    expect(screen.getByText("Dépense exceptionnelle").parentElement).toHaveTextContent("non → oui")
    expect(screen.getByText("Date").parentElement).toHaveTextContent("02/06/2026 → 03/06/2026")

    await user.click(screen.getByRole("button", { name: "confidentialité" }))
    expect(screen.getByText("Montant").parentElement).toHaveTextContent("**** → ****")
    expect(screen.getByText("Découpage").parentElement).not.toHaveTextContent("6,00")
  })

  it("n'annule qu'après confirmation et dit ce qui est resté en place", async () => {
    const { user, undone } = setup()
    const undoButton = await screen.findByRole("button", { name: "Annuler la sélection" })
    expect(undoButton).toBeDisabled()
    await user.click(screen.getByRole("checkbox", { name: "Sélectionner « CARREFOUR » corrigée" }))
    await user.click(screen.getByRole("checkbox", { name: "Sélectionner Catégorie « Animaux » créée" }))
    await user.click(undoButton)
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Garder" }))
    expect(undone).toEqual([])

    await user.click(undoButton)
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Annuler les modifications" }))
    await waitFor(() => expect(undone).toEqual([[2, 1]]))
    expect(await screen.findByText("SNCF : Modifiée depuis")).toBeInTheDocument()
    await waitFor(() => expect(undoButton).toBeDisabled())
  })

  it("ne propose plus d'annuler ce qui l'est déjà", async () => {
    setup([{ ...corrected, undone_at: "2026-06-15T09:00:00", restored_rows: 1, skipped_rows: 2 }])
    expect(await screen.findByText(/Annulée/)).toHaveTextContent("2")
    expect(screen.getByRole("checkbox")).toBeDisabled()
  })

  it("charge la suite de la liste à la demande", async () => {
    const { user } = setup(Array.from({ length: 25 }, (_, i) => ({ ...base, id: 100 - i, summary: `Modification ${i}` })))
    await screen.findByText("Modification 0")
    expect(screen.queryByText("Modification 24")).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Afficher plus" }))
    expect(await screen.findByText("Modification 24")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Afficher plus" })).not.toBeInTheDocument()
  })
})
