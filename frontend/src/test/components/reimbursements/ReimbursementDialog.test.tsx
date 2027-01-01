/** Créances sur une dépense (« On me doit ») : validation, ajout, répartition, erreurs serveur. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { ReimbursementDialog } from "@/components/reimbursements/ReimbursementDialog"
import { openSection } from "@/test/support/sections"

type Body = Record<string, unknown>

const expense = { id: 30, type: "Sortie", merchant: "Restaurant", date: "2026-06-10T20:00:00", amount: 100, currency: "EUR" }

function setup(onPost: () => Response | Promise<Response> = () => HttpResponse.json({ id: 1 })) {
  const posted: Body[] = []
  server.use(
    http.get(apiUrl("/reimbursements/expenses/:id/claims"), () => HttpResponse.json({ expense_id: 30, amount: 100, declared: 0, undeclared: 100, claims: [] })),
    http.post(apiUrl("/reimbursements/claims"), async ({ request }) => {
      posted.push((await request.json()) as Body)
      return onPost()
    }),
  )
  const onDone = vi.fn()
  const view = renderWithProviders(<ReimbursementDialog open transaction={expense} onOpenChange={vi.fn()} onDone={onDone} />, { auth: true })
  return { ...view, posted, onDone }
}

describe("ReimbursementDialog : dépense", () => {
  it("affiche le libellé de l'utilisateur, pas celui de la banque", async () => {
    server.use(http.get(apiUrl("/reimbursements/expenses/:id/claims"), () => HttpResponse.json({ expense_id: 30, amount: 100, declared: 0, undeclared: 100, claims: [] })))
    const transaction = { ...expense, merchant: "CB RESTO 1234", merchant_obj: { name: "Restaurant" } }
    renderWithProviders(<ReimbursementDialog open transaction={transaction} onOpenChange={vi.fn()} onDone={vi.fn()} />, { auth: true })

    expect(await screen.findByText(/Restaurant · 10\/06\/2026/)).toBeInTheDocument()
    expect(screen.queryByText(/CB RESTO 1234/)).not.toBeInTheDocument()
  })

  it("exige un débiteur et un montant positif", async () => {
    const { user, posted } = setup()
    await screen.findByText("Aucune créance sur cette dépense.")

    await user.type(screen.getByLabelText("Qui me doit"), "Denis")
    await user.type(screen.getByLabelText("Montant"), "-20")
    await user.click(screen.getByRole("button", { name: "Ajouter" }))

    expect(await screen.findByText("Indique un débiteur et un montant")).toBeInTheDocument()
    expect(posted).toHaveLength(0)
  })

  it("ajoute une créance (virgule décimale) et prévient le parent", async () => {
    const { user, posted, onDone } = setup()
    await screen.findByText("Aucune créance sur cette dépense.")

    await user.type(screen.getByLabelText("Qui me doit"), " Denis ")
    await user.type(screen.getByLabelText("Montant"), "33,50")
    await user.click(screen.getByRole("button", { name: "Ajouter" }))

    expect(await screen.findByText("Créance ajoutée")).toBeInTheDocument()
    expect(posted).toEqual([{ transaction_id: 30, debtor: "Denis", expected_amount: 33.5 }])
    expect(onDone).toHaveBeenCalled()
    expect(screen.getByLabelText("Qui me doit")).toHaveValue("")
  })

  it("répartit à parts égales : n − 1 créances arrondies au centime inférieur", async () => {
    const { user, posted } = setup()
    await screen.findByText("Aucune créance sur cette dépense.")

    await openSection(user, "Partager à parts égales")
    await user.clear(screen.getByLabelText("Partager à parts égales entre (toi compris)"))
    await user.type(screen.getByLabelText("Partager à parts égales entre (toi compris)"), "3")
    await user.click(screen.getByRole("button", { name: "Répartir" }))

    expect(await screen.findByText(/2 créances de 33,33\s€ ajoutées/)).toBeInTheDocument()
    expect(posted).toEqual([
      { transaction_id: 30, debtor: "Personne 1", expected_amount: 33.33 },
      { transaction_id: 30, debtor: "Personne 2", expected_amount: 33.33 },
    ])
  })

  it("affiche le détail de l'erreur serveur", async () => {
    const { user, onDone } = setup(() => HttpResponse.json({ detail: "Créance supérieure à la dépense" }, { status: 400 }))
    await screen.findByText("Aucune créance sur cette dépense.")

    await user.type(screen.getByLabelText("Qui me doit"), "Denis")
    await user.type(screen.getByLabelText("Montant"), "500")
    await user.click(screen.getByRole("button", { name: "Ajouter" }))

    expect(await screen.findByText("Créance supérieure à la dépense")).toBeInTheDocument()
    await waitFor(() => expect(onDone).not.toHaveBeenCalled())
  })

  it("désactive « Ajouter » et « Répartir » pendant l'envoi : une seule créance pour deux clics", async () => {
    let release = () => {}
    const pending = new Promise<void>((resolve) => (release = resolve))
    const { user, posted } = setup(async () => {
      await pending
      return HttpResponse.json({ id: 1 })
    })
    await screen.findByText("Aucune créance sur cette dépense.")

    await user.type(screen.getByLabelText("Qui me doit"), "Denis")
    await openSection(user, "Partager à parts égales")
    await user.type(screen.getByLabelText("Montant"), "20")
    const add = screen.getByRole("button", { name: "Ajouter" })
    await user.click(add)
    await waitFor(() => expect(add).toBeDisabled())
    expect(screen.getByRole("button", { name: "Répartir" })).toBeDisabled()
    await user.click(add)

    release()
    expect(await screen.findByText("Créance ajoutée")).toBeInTheDocument()
    expect(posted).toHaveLength(1)
  })
})
