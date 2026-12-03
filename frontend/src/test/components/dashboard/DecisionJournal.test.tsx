/** Journal des décisions : liste, ajout daté du jour, modification, suppression confirmée, erreurs. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { DecisionJournal } from "@/components/dashboard/DecisionJournal"
import type { FinancialEvent } from "@/components/dashboard/useDashboardData"

const events: FinancialEvent[] = [
  { id: 1, date: "2026-10-01", title: "+200 €/mois sur le PEA", note: "Virement automatique", account_id: 2, account_name: "PEA" },
  { id: 2, date: "2026-09-15", title: "Résiliation salle de sport", note: null, account_id: null, account_name: null },
]
const accounts = [{ id: 1, name: "Courant" }, { id: 2, name: "PEA" }, { id: 3, name: "Ancien livret", active: false }]

function setup(list = events) {
  const onChanged = vi.fn()
  const view = renderWithProviders(<DecisionJournal events={list} accounts={accounts} onChanged={onChanged} />, { auth: true })
  return { ...view, onChanged }
}

function serveWrites() {
  const writes: { method: string; path: string; body: unknown }[] = []
  server.use(
    http.post(apiUrl("/financial-events"), async ({ request }) => { writes.push({ method: "POST", path: "/financial-events", body: await request.json() }); return HttpResponse.json({ id: 9 }) }),
    http.patch(apiUrl("/financial-events/:id"), async ({ request, params }) => { writes.push({ method: "PATCH", path: `/financial-events/${params.id}`, body: await request.json() }); return HttpResponse.json({}) }),
    http.delete(apiUrl("/financial-events/:id"), ({ params }) => { writes.push({ method: "DELETE", path: `/financial-events/${params.id}`, body: null }); return new HttpResponse(null, { status: 204 }) }),
  )
  return writes
}

const itemOf = (title: string) => within(screen.getAllByRole("listitem").find((li) => within(li).queryByText(title))!)

describe("DecisionJournal", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] })
    vi.setSystemTime(new Date("2026-11-16T10:00:00"))
  })
  afterEach(() => vi.useRealTimers())

  it("liste les décisions avec leur date, leur compte et leur note", () => {
    setup()

    expect(itemOf("+200 €/mois sur le PEA").getByText(/1 oct\. 2026/)).toBeInTheDocument()
    expect(itemOf("+200 €/mois sur le PEA").getByText(/· PEA/)).toBeInTheDocument()
    expect(itemOf("+200 €/mois sur le PEA").getByText("Virement automatique")).toBeInTheDocument()
    expect(itemOf("Résiliation salle de sport").getByText(/15 sept\. 2026/)).toBeInTheDocument()
  })

  it("sans décision, invite à en noter une", () => {
    setup([])

    expect(screen.getByText("Note tes décisions pour retrouver plus tard pourquoi une courbe a changé.")).toBeInTheDocument()
  })

  it("ajoute une décision datée du jour, intitulé et note nettoyés", async () => {
    const writes = serveWrites()
    const { user, onChanged } = setup()

    await user.click(screen.getByRole("button", { name: "Ajouter" }))
    const dialog = within(screen.getByRole("dialog", { name: "Nouvelle décision" }))
    expect(dialog.getByLabelText("Date")).toHaveValue("2026-11-16")
    await user.type(dialog.getByLabelText("Intitulé"), "  Hausse du loyer  ")
    await user.type(dialog.getByLabelText("Note (facultatif)"), "   ")
    await user.click(dialog.getByRole("button", { name: "Enregistrer" }))

    await waitFor(() => expect(onChanged).toHaveBeenCalled())
    expect(writes).toEqual([{ method: "POST", path: "/financial-events",
      body: { date: "2026-11-16", title: "Hausse du loyer", note: null, account_id: null } }])
    expect(await screen.findByText("Décision ajoutée au journal")).toBeInTheDocument()
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
  })

  it("refuse un intitulé vide sans requête", async () => {
    const writes = serveWrites()
    const { user } = setup()

    await user.click(screen.getByRole("button", { name: "Ajouter" }))
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Enregistrer" }))

    expect(await screen.findByText("Indique une date et un intitulé")).toBeInTheDocument()
    expect(writes).toEqual([])
  })

  it("modifie une décision pré-remplie, compte inclus ; un compte inactif n'est pas proposé", async () => {
    const writes = serveWrites()
    const { user, onChanged } = setup()

    await user.click(itemOf("+200 €/mois sur le PEA").getByRole("button", { name: "Modifier" }))
    const dialog = within(screen.getByRole("dialog", { name: "Modifier la décision" }))
    expect(dialog.getByLabelText("Intitulé")).toHaveValue("+200 €/mois sur le PEA")
    expect(dialog.getByLabelText("Note (facultatif)")).toHaveValue("Virement automatique")
    await user.click(dialog.getByRole("combobox"))
    expect(screen.queryByRole("option", { name: "Ancien livret" })).not.toBeInTheDocument()
    await user.click(screen.getByRole("option", { name: "Courant" }))
    await user.click(dialog.getByRole("button", { name: "Enregistrer" }))

    await waitFor(() => expect(onChanged).toHaveBeenCalled())
    expect(writes).toEqual([{ method: "PATCH", path: "/financial-events/1",
      body: { date: "2026-10-01", title: "+200 €/mois sur le PEA", note: "Virement automatique", account_id: 1 } }])
    expect(await screen.findByText("Décision modifiée")).toBeInTheDocument()
  })

  it("supprime après confirmation seulement", async () => {
    const writes = serveWrites()
    const { user, onChanged } = setup()

    await user.click(itemOf("Résiliation salle de sport").getByRole("button", { name: "Supprimer" }))
    const confirmDialog = within(await screen.findByRole("dialog", { name: "Confirmer" }))
    expect(confirmDialog.getByText("Supprimer « Résiliation salle de sport » du journal ?")).toBeInTheDocument()
    await user.click(confirmDialog.getByRole("button", { name: "Supprimer" }))

    await waitFor(() => expect(onChanged).toHaveBeenCalled())
    expect(writes).toEqual([{ method: "DELETE", path: "/financial-events/2", body: null }])
  })

  it("une erreur d'enregistrement garde le dialogue ouvert et affiche le détail", async () => {
    server.use(http.post(apiUrl("/financial-events"), () => HttpResponse.json({ detail: "Compte introuvable" }, { status: 404 })))
    const { user, onChanged } = setup()

    await user.click(screen.getByRole("button", { name: "Ajouter" }))
    await user.type(within(screen.getByRole("dialog")).getByLabelText("Intitulé"), "Test")
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Enregistrer" }))

    expect(await screen.findByText("Compte introuvable")).toBeInTheDocument()
    expect(screen.getByRole("dialog")).toBeInTheDocument()
    expect(onChanged).not.toHaveBeenCalled()
  })
})
