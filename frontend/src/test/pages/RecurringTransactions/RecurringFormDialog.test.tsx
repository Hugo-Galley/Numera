/** Récurrence (Échéances) : guide de création en trois étapes et écran de modification replié. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { safeStorage } from "@/lib/storage"
import { apiUrl } from "@/test/support/handlers"
import { makeAccount } from "@/test/support/factories"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import RecurringTransactions from "@/pages/RecurringTransactions"

type Body = Record<string, unknown>

const courant = makeAccount({ id: 3, name: "Courant", type: "courant" })
const pea = makeAccount({ id: 5, name: "PEA", type: "investissement" })

/** Charge la page en vue « Liste » ; `onPost` répond au `POST /recurring-transactions/`. */
function setup(
  onPost: (body: Body) => Response | Promise<Response> = () => HttpResponse.json({ id: 1 }),
  { accounts = [courant], recurrences = [] }: { accounts?: object[]; recurrences?: object[] } = {},
) {
  const posted: Body[] = []
  server.use(
    http.get(apiUrl("/recurring-transactions/"), () => HttpResponse.json(recurrences)),
    http.get(apiUrl("/accounts"), () => HttpResponse.json(accounts)),
    http.get(apiUrl("/categories"), () => HttpResponse.json([])),
    http.get(apiUrl("/market/validate"), () => HttpResponse.json({ valid: true })),
    http.get(apiUrl("/analytics/subscriptions"), () => HttpResponse.json({ subscriptions: [] })),
    http.get(apiUrl("/analytics/asset-allocation/suggestions"), () => HttpResponse.json(null)),
    http.post(apiUrl("/recurring-transactions/"), async ({ request }) => {
      const body = (await request.json()) as Body
      posted.push(body)
      return onPost(body)
    }),
    http.patch(apiUrl("/recurring-transactions/:id"), async ({ request }) => {
      posted.push((await request.json()) as Body)
      return HttpResponse.json({ id: 1 })
    }),
  )
  safeStorage.setItem("recurring-view", "list")
  const view = renderWithProviders(<RecurringTransactions />, { auth: true })
  return { ...view, posted }
}

async function openForm(user: ReturnType<typeof setup>["user"]) {
  await waitFor(() => expect(screen.getAllByText("0 récurrence(s) configurée(s) au total.").length).toBeGreaterThan(0))
  await user.click(screen.getByRole("button", { name: "Nouvelle récurrence" }))
  return screen.getByRole("dialog", { name: "Nouvelle récurrence" })
}

async function pick(user: ReturnType<typeof setup>["user"], label: string, option: string) {
  await user.click(screen.getByRole("combobox", { name: label }))
  await user.click(await screen.findByRole("option", { name: option }))
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] })
  vi.setSystemTime(new Date("2026-06-15T10:00:00"))
})
afterEach(() => vi.useRealTimers())

type User = ReturnType<typeof setup>["user"]
const press = (user: User, name: string | RegExp) => user.click(within(screen.getByRole("dialog")).getByRole("button", { name }))
const field = (label: string) => within(screen.getByRole("dialog")).getByLabelText(label)

/** Étape 1 remplie, puis passage à l'étape 2. */
async function describeIt(user: User, name: string, amount: string) {
  await user.type(field("Nom / marchand"), name)
  await user.type(field("Montant"), amount)
  await press(user, "Suivant")
}

describe("Création guidée", () => {
  it("abonnement trimestriel : trois étapes, seuls les champs utiles", async () => {
    const { user, posted } = setup()
    const dialog = await openForm(user)

    expect(within(dialog).getByText("Étape 1 sur 3")).toBeInTheDocument()
    expect(within(dialog).queryByLabelText("Compte")).not.toBeInTheDocument()
    expect(within(dialog).queryByLabelText("Sens")).not.toBeInTheDocument()
    await describeIt(user, "Assurance habitation", "42.5")

    expect(within(dialog).getByRole("heading", { name: "Sur quel compte ?" })).toHaveFocus()
    expect(within(dialog).queryByText("Actif boursier / titre (ETF, action)")).not.toBeInTheDocument()
    expect(within(dialog).queryByLabelText(/Virement vers/)).not.toBeInTheDocument()
    await press(user, "Suivant")

    await pick(user, "Fréquence", "Trimestrielle")
    await user.clear(field("Jour du mois"))
    await user.type(field("Jour du mois"), "12")
    await press(user, "Enregistrer")

    expect(await screen.findByText("Transaction récurrente créée")).toBeInTheDocument()
    expect(posted).toHaveLength(1)
    expect(posted[0]).toMatchObject({
      kind: "subscriptions", name: "Assurance habitation", account_id: 3, type: "Sortie", amount: 42.5,
      frequency: "quarterly", day_of_month: 12, excluded_months: null, start_date: "2026-06-15T00:00:00",
      transfer_to_account_id: null, category_id: null, ticker: null,
    })
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
  })

  it("une étape incomplète bloque la suite et nomme ce qui manque", async () => {
    const { user, posted } = setup()
    const dialog = await openForm(user)

    expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument()
    await user.type(field("Montant"), "0")
    await press(user, "Suivant")

    expect(within(dialog).getByText("Étape 1 sur 3")).toBeInTheDocument()
    expect(within(dialog).getByText("Renseigne le nom.")).toBeInTheDocument()
    expect(within(dialog).getByText("Renseigne un montant supérieur à zéro.")).toBeInTheDocument()
    expect(posted).toHaveLength(0)
  })

  it("jour invalide à la dernière étape : rien n'est envoyé", async () => {
    const { user, posted } = setup()
    await openForm(user)
    await describeIt(user, "Loyer", "700")
    await press(user, "Suivant")

    await user.clear(field("Jour du mois"))
    await press(user, "Enregistrer")

    expect(await screen.findByText("Indique un jour entre 1 et 31.")).toBeInTheDocument()
    expect(posted).toHaveLength(0)
  })

  it("« Précédent » garde la saisie", async () => {
    const { user } = setup()
    await openForm(user)
    await describeIt(user, "Loyer", "700")
    await press(user, "Précédent")

    expect(field("Nom / marchand")).toHaveValue("Loyer")
    expect(field("Montant")).toHaveValue(700)
  })

  it("investissement vers le PEA : destination puis titre, envoyés comme virement", async () => {
    const { user, posted } = setup(undefined, { accounts: [courant, pea] })
    const dialog = await openForm(user)
    await pick(user, "Type", "Investissement")
    await describeIt(user, "DCA", "300")

    expect(within(dialog).queryByText("Actif boursier / titre (ETF, action)")).not.toBeInTheDocument()
    await pick(user, "Compte de destination", "PEA (EUR)")
    expect(within(dialog).getByText("Actif boursier / titre (ETF, action)")).toBeInTheDocument()
    await press(user, "Suivant")
    await press(user, "Enregistrer")

    await screen.findByText("Transaction récurrente créée")
    expect(posted[0]).toMatchObject({ kind: "investments", type: "Sortie", account_id: 3, transfer_to_account_id: 5 })
  })

  it("type changé en abonnement : le virement et le titre ne partent pas", async () => {
    const { user, posted } = setup(undefined, { accounts: [courant, pea] })
    await openForm(user)
    await pick(user, "Type", "Investissement")
    await describeIt(user, "DCA", "300")
    await pick(user, "Compte de destination", "PEA (EUR)")
    await press(user, "Précédent")
    await pick(user, "Type", "Abonnement")
    await press(user, "Suivant")
    await press(user, "Suivant")
    await press(user, "Enregistrer")

    await screen.findByText("Transaction récurrente créée")
    expect(posted[0]).toMatchObject({ kind: "subscriptions", type: "Sortie", transfer_to_account_id: null, ticker: null })
  })

  it("premier compte = compte titres : un abonnement prend le premier compte bancaire", async () => {
    const { user, posted } = setup(undefined, { accounts: [pea, courant] })
    await openForm(user)
    await describeIt(user, "Netflix", "15")
    await press(user, "Suivant")
    await press(user, "Enregistrer")

    await screen.findByText("Transaction récurrente créée")
    expect(posted[0]).toMatchObject({ account_id: 3, type: "Sortie" })
  })

  it("autre : le sens se choisit (salaire)", async () => {
    const { user, posted } = setup()
    await openForm(user)
    await pick(user, "Type", "Autre")
    await pick(user, "Sens", "Entrée")
    await describeIt(user, "Salaire", "2000")
    await press(user, "Suivant")
    await press(user, "Enregistrer")

    await screen.findByText("Transaction récurrente créée")
    expect(posted[0]).toMatchObject({ kind: "other", type: "Entree" })
  })

  it("mois exclus dans « Plus d'options », abandonnés si la fréquence n'est plus mensuelle", async () => {
    const { user, posted } = setup()
    await openForm(user)
    await describeIt(user, "Cantine", "80")
    await press(user, "Suivant")
    await press(user, /Plus d'options/)
    await press(user, "Août")
    await press(user, "Juil")
    await press(user, "Enregistrer")
    await screen.findByText("Transaction récurrente créée")
    expect(posted[0]).toMatchObject({ frequency: "monthly", excluded_months: [7, 8] })

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    await user.click(screen.getByRole("button", { name: "Nouvelle récurrence" }))
    await describeIt(user, "Taxe foncière", "900")
    await press(user, "Suivant")
    await press(user, /Plus d'options/)
    await press(user, "Mai")
    await pick(user, "Fréquence", "Annuelle")
    await press(user, "Enregistrer")
    await waitFor(() => expect(posted).toHaveLength(2))
    expect(posted[1]).toMatchObject({ frequency: "yearly", excluded_months: null })
  })

  it("désactive le bouton pendant l'envoi et n'envoie qu'une requête", async () => {
    let release!: () => void
    const gate = new Promise<void>((resolve) => (release = resolve))
    const { user, posted } = setup(async () => {
      await gate
      return HttpResponse.json({ id: 1 })
    })
    const dialog = await openForm(user)
    await describeIt(user, "Loyer", "700")
    await press(user, "Suivant")
    await press(user, "Enregistrer")

    const busy = await within(dialog).findByRole("button", { name: "Enregistrement…" })
    expect(busy).toBeDisabled()
    await user.click(busy)
    release()
    await screen.findByText("Transaction récurrente créée")
    expect(posted).toHaveLength(1)
  })

  it("affiche le détail renvoyé par le serveur quand l'enregistrement est refusé", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined)
    const { user } = setup(() => HttpResponse.json({ detail: "Compte inconnu" }, { status: 400 }))
    await openForm(user)
    await describeIt(user, "Loyer", "700")
    await press(user, "Suivant")
    await press(user, "Enregistrer")

    expect(await screen.findByText("Compte inconnu")).toBeInTheDocument()
    expect(screen.getByRole("dialog", { name: "Nouvelle récurrence" })).toBeInTheDocument()
  })
})

describe("Modification sur un écran", () => {
  const rent = {
    id: 10, account_id: 3, name: "Loyer", type: "Sortie", amount: 750, currency: "EUR", category_id: null, frequency: "monthly",
    day_of_month: 5, start_date: "2026-01-05T00:00:00", end_date: null, last_generated_date: null, is_active: true,
    auto_generate: true, note: null, kind: null, auto_kind: "subscriptions",
  }
  async function openEdit(recurrence: object = rent, accounts: object[] = [courant, pea]) {
    const view = setup(undefined, { accounts, recurrences: [recurrence] })
    const table = await screen.findByRole("table")
    await view.user.click(await within(table).findByRole("button", { name: "Modifier" }))
    return { ...view, dialog: await screen.findByRole("dialog", { name: "Modifier récurrence" }) }
  }

  it("sections repliées avec leur résumé, type automatique expliqué", async () => {
    const { user, dialog } = await openEdit()

    expect(within(dialog).getByRole("combobox", { name: "Type" })).toHaveTextContent("Automatique (Abonnement)")
    expect(within(dialog).getByRole("button", { name: /Compte et catégorie/ })).toHaveTextContent("Courant")
    expect(within(dialog).getByRole("button", { name: /Calendrier/ })).toHaveTextContent("le 5")
    expect(within(dialog).queryByRole("button", { name: /^Titre/ })).not.toBeInTheDocument()
    expect(within(dialog).queryByLabelText("Compte")).not.toBeInTheDocument()

    await press(user, /Compte et catégorie/)
    expect(field("Compte")).toBeInTheDocument()
  })

  it("laissé en automatique, le type reste vide ; choisi, il est envoyé", async () => {
    const { user, posted } = await openEdit()
    await press(user, "Enregistrer")
    await waitFor(() => expect(posted).toHaveLength(1))
    expect(posted[0]).toMatchObject({ kind: null, type: "Sortie", amount: 750, day_of_month: 5 })

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    await user.click(within(screen.getByRole("table")).getByRole("button", { name: "Modifier" }))
    await pick(user, "Type", "Autre")
    await press(user, "Enregistrer")
    await waitFor(() => expect(posted).toHaveLength(2))
    expect(posted[1]).toMatchObject({ kind: "other", type: "Sortie" })
  })

  it("une section repliée qui contient l'erreur s'ouvre", async () => {
    const { user, posted, dialog } = await openEdit()
    await press(user, /Calendrier/)
    await user.clear(field("Jour du mois"))
    await press(user, /Calendrier/)
    expect(within(dialog).queryByLabelText("Jour du mois")).not.toBeInTheDocument()

    await press(user, "Enregistrer")

    expect(field("Jour du mois")).toBeInTheDocument()
    expect(within(dialog).getByText("Indique un jour entre 1 et 31.")).toBeInTheDocument()
    expect(posted).toHaveLength(0)
  })

  it("ancien versement programmé avec titre : enregistré sans rien perdre", async () => {
    const { user, posted, dialog } = await openEdit({
      ...rent, account_id: 5, name: "DCA", type: "versement", ticker: "CW8.PA", isin: "LU1681043599", whole_shares: true,
      asset_class: "ETF", auto_kind: "other",
    })
    expect(within(dialog).getByRole("button", { name: /^Titre/ })).toHaveTextContent("CW8.PA")
    await press(user, "Enregistrer")
    await waitFor(() => expect(posted).toHaveLength(1))
    expect(posted[0]).toMatchObject({ kind: null, type: "versement", ticker: "CW8.PA", isin: "LU1681043599", whole_shares: true, asset_class: "ETF" })
  })
})
