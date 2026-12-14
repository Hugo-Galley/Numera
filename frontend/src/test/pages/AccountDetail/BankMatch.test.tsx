/** Saisie d'une opération déjà reçue de la banque : fusion directe si sûr (avec Annuler), question si doute, Séparer. */
import { screen, waitFor, within } from "@testing-library/react"
import { makeTransaction } from "@/test/support/factories"
import { renderAccount, serveAccount } from "@/test/support/accountDetail"

const dialog = () => screen.getByRole("dialog")
const bankLine = makeTransaction({ id: 50, merchant: "CB CARREFOUR 1234", date: "2026-06-12T00:00:00", external_ref: "r1" })

async function enterExpense(user: ReturnType<typeof renderAccount>["user"]) {
  await screen.findByRole("heading", { name: /Compte joint/ })
  await user.click(screen.getByRole("button", { name: "Nouvelle opération" }))
  await user.type(within(dialog()).getByLabelText("Commerçant / Libellé"), "Courses")
  await user.type(within(dialog()).getByLabelText("Montant"), "42.5")
  await user.click(within(dialog()).getByRole("button", { name: "Enregistrer" }))
}

describe("AccountDetail : saisie d'une opération déjà reçue de la banque", () => {
  it("sûr : complète la ligne bancaire, toast avec Annuler qui sépare les lignes", async () => {
    const backend = serveAccount()
    backend.bankMatch = { confidence: "sure", candidate: bankLine }
    const { user } = renderAccount()

    await enterExpense(user)

    const toast = await screen.findByText("Rattachée à l'opération bancaire du 12/06/2026")
    expect(backend.writes).toEqual([
      { method: "POST", path: "/transactions", body: expect.objectContaining({ merchant: "Courses", merge_into_id: 50 }) },
    ])
    await user.click(within(toast.closest("li")!).getByRole("button", { name: "Annuler" }))
    await waitFor(() => expect(backend.writes[backend.writes.length - 1]).toEqual({ method: "POST", path: "/transactions/50/unmerge", body: null }))
  })

  it("doute : « C'est la même » complète la ligne bancaire", async () => {
    const backend = serveAccount()
    backend.bankMatch = { confidence: "doubt", candidate: bankLine }
    const { user } = renderAccount()

    await enterExpense(user)

    const question = await screen.findByRole("dialog", { name: "Déjà reçue de la banque ?" })
    expect(within(question).getByText(/CB CARREFOUR 1234/)).toBeInTheDocument()
    await user.click(within(question).getByRole("button", { name: "C'est la même" }))
    await waitFor(() => expect(backend.writes).toEqual([
      { method: "POST", path: "/transactions", body: expect.objectContaining({ merge_into_id: 50 }) },
    ]))
  })

  it("doute : « Ce n'est pas la même » crée la saisie, écartée du rapprochement", async () => {
    const backend = serveAccount()
    backend.bankMatch = { confidence: "doubt", candidate: bankLine }
    const { user } = renderAccount()

    await enterExpense(user)

    const question = await screen.findByRole("dialog", { name: "Déjà reçue de la banque ?" })
    await user.click(within(question).getByRole("button", { name: "Ce n'est pas la même" }))
    await waitFor(() => expect(backend.writes).toEqual([
      { method: "POST", path: "/transactions", body: expect.objectContaining({ ignore_bank_match: true }) },
    ]))
    expect((backend.writes[0].body as Record<string, unknown>).merge_into_id).toBeUndefined()
  })

  it("aucune : création normale, sans champ de rapprochement", async () => {
    const backend = serveAccount()
    const { user } = renderAccount()

    await enterExpense(user)

    expect(await screen.findByText("Transaction ajoutée")).toBeInTheDocument()
    const body = backend.writes[0].body as Record<string, unknown>
    expect([body.merge_into_id, body.ignore_bank_match]).toEqual([undefined, undefined])
  })

  it("ligne rapprochée : l'édition montre l'opération bancaire et « Séparer »", async () => {
    const merged = makeTransaction({
      id: 60, merchant: "Courses", external_ref: "r1",
      bank_merge: { merchant: "CB CARREFOUR 1234", date: "2026-06-12T00:00:00" },
    })
    const backend = serveAccount([merged])
    const { user } = renderAccount()
    await screen.findByRole("heading", { name: /Compte joint/ })
    const row = within(screen.getByRole("table")).getByText("Courses").closest("tr")!
    await user.click(within(row).getByTitle("Actions"))
    await user.click(await screen.findByRole("menuitem", { name: /Modifier/ }))

    expect(within(dialog()).getByText(/Rapprochée de l'opération bancaire « CB CARREFOUR 1234 » du 12\/06\/2026/)).toBeInTheDocument()
    await user.click(within(dialog()).getByRole("button", { name: "Séparer" }))

    expect(await screen.findByText("Opérations séparées")).toBeInTheDocument()
    expect(backend.writes).toEqual([{ method: "POST", path: "/transactions/60/unmerge", body: null }])
  })
})
