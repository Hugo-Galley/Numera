/** Formulaire de récurrence : génération automatique en pause tant que le compte est relié à une banque. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { safeStorage } from "@/lib/storage"
import { apiUrl } from "@/test/support/handlers"
import { makeLink } from "@/test/support/banking"
import { makeAccount } from "@/test/support/factories"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import RecurringTransactions from "@/pages/RecurringTransactions"

const accounts = [
  makeAccount({ id: 3, name: "Courant", type: "courant" }),
  makeAccount({ id: 4, name: "Livret", type: "epargne" }),
  makeAccount({ id: 5, name: "PEA", type: "investissement" }),
]
const rent = {
  id: 20, account_id: 3, name: "Loyer", type: "Sortie", amount: 750, currency: "EUR", category_id: null, frequency: "monthly",
  day_of_month: 5, excluded_months: null, start_date: "2026-01-05T00:00:00", end_date: null, last_generated_date: null,
  is_active: true, auto_generate: true, note: null, kind: "other",
}
const PAUSED = /En pause : ce compte est relié à ta banque/
const USUAL = "Créer les transactions sans intervention."

/** Page ouverte, liens bancaires lus : `linked` = comptes reliés. */
async function open(linked: number[], recurrence: object = rent) {
  const patched: Record<string, unknown>[] = []
  let linksRead = false
  server.use(
    http.get(apiUrl("/recurring-transactions/"), () => HttpResponse.json([recurrence])),
    http.get(apiUrl("/accounts"), () => HttpResponse.json(accounts)),
    http.get(apiUrl("/categories"), () => HttpResponse.json([])),
    http.get(apiUrl("/market/validate"), () => HttpResponse.json({ valid: true })),
    http.get(apiUrl("/analytics/subscriptions"), () => HttpResponse.json({ subscriptions: [] })),
    http.get(apiUrl("/analytics/asset-allocation/suggestions"), () => HttpResponse.json(null)),
    http.get(apiUrl("/banking/links"), () => {
      linksRead = true
      return HttpResponse.json(linked.map((account_id) => makeLink({ account_id })))
    }),
    http.patch(apiUrl("/recurring-transactions/:id"), async ({ request }) => {
      patched.push((await request.json()) as Record<string, unknown>)
      return HttpResponse.json({ id: 20 })
    }),
  )
  safeStorage.setItem("recurring-view", "list")
  const { user } = renderWithProviders(<RecurringTransactions />, { auth: true })
  await screen.findAllByText("Loyer")
  await waitFor(() => expect(linksRead).toBe(true))
  const dialog = () => within(screen.getByRole("dialog"))
  const press = (name: string | RegExp) => user.click(dialog().getByRole("button", { name }))
  const edit = async () => {
    await user.click(screen.getAllByRole("button", { name: "Modifier" })[0])
    await press(/Calendrier/)
  }
  return { user, patched, dialog, press, edit }
}

describe("Génération en pause sur un compte relié", () => {
  it("modification : la pause est expliquée, le choix reste coché et enregistré", async () => {
    const { patched, dialog, press, edit } = await open([3])
    await edit()

    expect(await screen.findByText(PAUSED)).toBeInTheDocument()
    expect(screen.queryByText(USUAL)).not.toBeInTheDocument()
    const choice = dialog().getByLabelText("Génération automatique")
    expect(choice).toBeChecked()
    expect(choice).toHaveAccessibleDescription(PAUSED)
    await press("Enregistrer")
    await waitFor(() => expect(patched).toHaveLength(1))
    expect(patched[0].auto_generate).toBe(true)
  })

  it("compte non relié : texte habituel", async () => {
    const { edit } = await open([4])
    await edit()

    expect(screen.getByText(USUAL)).toBeInTheDocument()
    expect(screen.queryByText(PAUSED)).not.toBeInTheDocument()
  })

  it("création : la pause suit le compte choisi", async () => {
    const { user, dialog, press } = await open([4])
    await user.click(screen.getByRole("button", { name: "Nouvelle récurrence" }))
    await user.type(dialog().getByLabelText("Nom / marchand"), "Assurance")
    await user.type(dialog().getByLabelText("Montant"), "42")
    await press("Suivant")
    await press("Suivant")
    expect(screen.getByText(USUAL)).toBeInTheDocument()

    await press("Précédent")
    await user.click(screen.getByRole("combobox", { name: "Compte" }))
    await user.click(await screen.findByRole("option", { name: "Livret (EUR)" }))
    await press("Suivant")
    expect(screen.getByText(PAUSED)).toBeInTheDocument()
  })

  it("achat de titres sans virement : toujours généré", async () => {
    const { edit } = await open([5], { ...rent, account_id: 5, type: "versement", ticker: "CW8.PA", kind: "investments" })
    await edit()

    expect(screen.getByText(USUAL)).toBeInTheDocument()
    expect(screen.queryByText(PAUSED)).not.toBeInTheDocument()
  })
})
