/** Échéances : récurrences suivies par la banque (questions, échéances non reçues, opérations reconnues). */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { safeStorage } from "@/lib/storage"
import { apiUrl } from "@/test/support/handlers"
import { makeExpected, makeMissing, makeOperation } from "@/test/support/expected"
import { makeAccount } from "@/test/support/factories"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import RecurringTransactions from "@/pages/RecurringTransactions"

const insurance = {
  id: 10, account_id: 3, name: "Assurance auto", type: "Sortie", amount: 42, currency: "EUR", category_id: null, frequency: "monthly",
  day_of_month: 5, excluded_months: null, start_date: "2026-01-05T00:00:00", end_date: null, last_generated_date: null,
  is_active: true, auto_generate: true, note: null,
}
const gym = { ...insurance, id: 12, name: "Salle de sport" }

/** Le serveur garde l'état : chaque écriture le remplace par `after`, consignée dans `writes`. */
function serve(before = makeExpected(), after = makeExpected()) {
  const state = { expected: before, recurrences: [insurance, gym], writes: [] as { method: string; path: string; body: unknown }[], reads: 0 }
  const write = async (request: Request, response: () => Response) => {
    const text = await request.text()
    state.writes.push({ method: request.method, path: new URL(request.url).pathname.replace(/^\/api/, ""), body: text ? JSON.parse(text) : null })
    state.expected = after
    return response()
  }
  server.use(
    http.get(apiUrl("/recurring-transactions/"), () => HttpResponse.json(state.recurrences)),
    http.get(apiUrl("/recurring-transactions/expected"), () => { state.reads += 1; return HttpResponse.json(state.expected) }),
    http.get(apiUrl("/accounts"), () => HttpResponse.json([makeAccount({ id: 3, name: "Courant" })])),
    http.get(apiUrl("/categories"), () => HttpResponse.json([])),
    http.get(apiUrl("/analytics/subscriptions"), () => HttpResponse.json({ subscriptions: [], totals_by_kind: {} })),
    http.get(apiUrl("/analytics/asset-allocation/suggestions"), () => HttpResponse.json(null)),
    http.post(apiUrl("/recurring-transactions/:id/expected/answer"), ({ request }) => write(request, () => HttpResponse.json(after))),
    http.delete(apiUrl("/recurring-transactions/expected/:id"), ({ request }) => write(request, () => HttpResponse.json(after))),
    http.post(apiUrl("/analytics/actions/dismiss"), ({ request }) => write(request, () => HttpResponse.json({ status: "ok" }))),
  )
  return state
}

const view = () => {
  safeStorage.setItem("recurring-view", "list")
  return renderWithProviders(<RecurringTransactions />, { route: "/recurring", auth: true })
}
const card = () => screen.findByRole("region", { name: "À confirmer" })
/** Le conteneur des toasts est aussi une région : seule la carte porte un de ces noms. */
const anyCard = () => screen.queryByRole("region", { name: /À confirmer|Reconnu par ta banque/ })
const answerPath = expect.stringMatching(/\/recurring-transactions\/10\/expected\/answer$/)

describe("Échéances : carte « À confirmer »", () => {
  it("rien à montrer : pas de carte", async () => {
    const state = serve(makeExpected({ tracked_recurring_ids: [10] }))
    view()

    await within(await screen.findByRole("table")).findByText("Assurance auto")
    await waitFor(() => expect(state.reads).toBe(1))
    expect(anyCard()).not.toBeInTheDocument()
  })

  it("une question montre la récurrence, le libellé de la banque, la date et le montant", async () => {
    serve(makeExpected({ questions: [makeOperation()] }))
    view()

    const region = within(await card())
    expect(region.getByText("Assurance auto")).toBeInTheDocument()
    expect(region.getByText("PRLV SEPA MAIF 8842")).toBeInTheDocument()
    expect(region.getByText(/7 déc\. 2026/)).toBeInTheDocument()
    expect(region.getByText(/42,00/)).toBeInTheDocument()
    expect(region.queryByText(/au lieu de/)).not.toBeInTheDocument()
    expect(region.queryByRole("button", { name: "Oui, c'est le nouveau montant" })).not.toBeInTheDocument()
  })

  it("« Oui » envoie l'acceptation et la question disparaît", async () => {
    const state = serve(makeExpected({ questions: [makeOperation()] }))
    const { user } = view()

    await user.click(within(await card()).getByRole("button", { name: "Oui" }))

    expect(await screen.findByText("C'est noté : opération reconnue")).toBeInTheDocument()
    expect(state.writes).toEqual([{ method: "POST", path: answerPath, body: { transaction_id: 501, accepted: true, update_amount: false } }])
    await waitFor(() => expect(anyCard()).not.toBeInTheDocument())
  })

  it("« Non » envoie le refus ; la question suivante renvoyée par le serveur s'affiche", async () => {
    const next = makeOperation({ transaction_id: 502, label: "PRLV MACIF" })
    const state = serve(makeExpected({ questions: [makeOperation()] }), makeExpected({ questions: [next] }))
    const { user } = view()

    await user.click(within(await card()).getByRole("button", { name: "Non" }))

    expect(await screen.findByText("PRLV MACIF")).toBeInTheDocument()
    expect(screen.queryByText("PRLV SEPA MAIF 8842")).not.toBeInTheDocument()
    expect(state.writes[0].body).toEqual({ transaction_id: 501, accepted: false, update_amount: false })
  })

  it("montant changé : montant attendu affiché, « nouveau montant » l'enregistre et la liste est relue", async () => {
    const state = serve(makeExpected({ questions: [makeOperation({ amount: 47.5, amount_changed: true })] }))
    const { user } = view()
    const region = within(await card())
    expect(region.getByText(/au lieu de 42,00/)).toBeInTheDocument()

    state.recurrences = [{ ...insurance, amount: 47.5 }, gym]
    await user.click(region.getByRole("button", { name: "Oui, c'est le nouveau montant" }))

    await waitFor(() => expect(state.writes[0]?.body).toEqual({ transaction_id: 501, accepted: true, update_amount: true }))
    expect(await within(await screen.findByRole("table")).findByText(/47,50/)).toBeInTheDocument()
  })

  it("salaire au montant changé : pas de bouton « nouveau montant »", async () => {
    serve(makeExpected({ questions: [makeOperation({ amount: 47.5, amount_changed: true, can_update_amount: false })] }))
    view()

    const region = within(await card())
    expect(region.getByText(/au lieu de/)).toBeInTheDocument()
    expect(region.queryByRole("button", { name: "Oui, c'est le nouveau montant" })).not.toBeInTheDocument()
  })

  it("réponse refusée : message du serveur, la question reste", async () => {
    serve(makeExpected({ questions: [makeOperation()] }))
    server.use(http.post(apiUrl("/recurring-transactions/:id/expected/answer"), () => HttpResponse.json({ detail: "Cette opération n'attend pas de réponse" }, { status: 422 })))
    const { user } = view()

    await user.click(within(await card()).getByRole("button", { name: "Oui" }))

    expect(await screen.findByText("Cette opération n'attend pas de réponse")).toBeInTheDocument()
    expect(within(await card()).getByRole("button", { name: "Oui" })).toBeEnabled()
  })

  it("une lecture lente partie avant la réponse suivante ne fait pas revenir la question", async () => {
    const [first, second] = [makeOperation(), makeOperation({ recurring_id: 10, transaction_id: 502, label: "PRLV EDF" })]
    serve(makeExpected({ questions: [first, second] }))
    let reads = 0
    let release: () => void = () => {}
    const gate = new Promise<void>((resolve) => { release = resolve })
    let answers = 0
    server.use(
      http.get(apiUrl("/recurring-transactions/expected"), async () => {
        reads += 1
        if (reads === 1) return HttpResponse.json(makeExpected({ questions: [first, second] }))
        if (reads > 2) return HttpResponse.json(makeExpected())
        await gate
        return HttpResponse.json(makeExpected({ questions: [second] })) // lue avant la seconde réponse
      }),
      http.post(apiUrl("/recurring-transactions/:id/expected/answer"), () => {
        answers += 1
        return HttpResponse.json(makeExpected({ questions: answers === 1 ? [second] : [] }))
      }),
    )
    const { user } = view()

    await user.click(within(await card()).getAllByRole("button", { name: "Oui" })[0])
    await waitFor(() => expect(reads).toBe(2))
    await waitFor(() => expect(screen.getByRole("button", { name: "Oui" })).toBeEnabled())
    await user.click(screen.getByRole("button", { name: "Oui" }))
    await waitFor(() => expect(anyCard()).not.toBeInTheDocument())
    release()
    await waitFor(() => expect(reads).toBe(3))
    await new Promise((resolve) => setTimeout(resolve, 50))

    expect(anyCard()).not.toBeInTheDocument()
  })

  it("lecture en échec : erreur avec Réessayer, la liste reste utilisable", async () => {
    let calls = 0
    serve()
    server.use(http.get(apiUrl("/recurring-transactions/expected"), () => {
      calls += 1
      return calls === 1 ? HttpResponse.json({ detail: "KO" }, { status: 500 }) : HttpResponse.json(makeExpected({ questions: [makeOperation()] }))
    }))
    const { user } = view()

    expect(await screen.findByRole("alert")).toHaveTextContent("Impossible de lire ce que ta banque a reçu")
    expect(await within(await screen.findByRole("table")).findByText("Assurance auto")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Réessayer" }))

    expect(within(await card()).getByText("PRLV SEPA MAIF 8842")).toBeInTheDocument()
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })
})

describe("Échéances : non reçues", () => {
  it("« Écarter » masque l'alerte du Centre d'Actions puis relit", async () => {
    const state = serve(makeExpected({ missing: [makeMissing()] }))
    const { user } = view()
    const region = within(await card())
    expect(region.getByText("Loyer")).toBeInTheDocument()
    expect(region.getByText(/750,00/)).toBeInTheDocument()

    await user.click(region.getByRole("button", { name: "Écarter : Loyer" }))

    await waitFor(() => expect(anyCard()).not.toBeInTheDocument())
    expect(state.writes).toEqual([{ method: "POST", path: expect.stringMatching(/\/analytics\/actions\/dismiss$/), body: { id: "recurring-missing-11-2026-12-01" } }])
  })
})

describe("Échéances : opérations reconnues", () => {
  const recognized = () => makeExpected({ recognized: [makeOperation()] })
  const open = async (user: ReturnType<typeof view>["user"]) => {
    const toggle = await screen.findByRole("button", { name: /1 opération reconnue/ })
    expect(toggle).toHaveAttribute("aria-expanded", "false")
    expect(screen.queryByText("PRLV SEPA MAIF 8842")).not.toBeInTheDocument()
    await user.click(toggle)
    await user.click(screen.getByRole("button", { name: "Ce n'est pas ça : Assurance auto" }))
    return within(await screen.findByRole("dialog"))
  }

  it("seules, elles ne demandent rien : la carte ne s'appelle pas « À confirmer »", async () => {
    serve(recognized())
    view()

    expect(await screen.findByRole("region", { name: "Reconnu par ta banque" })).toBeInTheDocument()
  })

  it("« Ce n'est pas ça » confirmé détache l'opération", async () => {
    const state = serve(recognized())
    const { user } = view()

    await user.click((await open(user)).getByRole("button", { name: "Détacher" }))

    expect(await screen.findByText("Opération détachée")).toBeInTheDocument()
    expect(state.writes).toEqual([{ method: "DELETE", path: expect.stringMatching(/\/recurring-transactions\/expected\/501$/), body: null }])
  })

  it("« Ce n'est pas ça » annulé n'envoie rien", async () => {
    const state = serve(recognized())
    const { user } = view()

    await user.click((await open(user)).getByRole("button", { name: "Annuler" }))

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(state.writes).toEqual([])
  })

  it("opération liée à un virement : le message du serveur s'affiche", async () => {
    serve(recognized())
    server.use(http.delete(apiUrl("/recurring-transactions/expected/:id"), () => HttpResponse.json({ detail: "Délie d'abord le virement" }, { status: 422 })))
    const { user } = view()

    await user.click((await open(user)).getByRole("button", { name: "Détacher" }))

    expect(await screen.findByText("Délie d'abord le virement")).toBeInTheDocument()
  })
})

describe("Échéances : mention de suivi", () => {
  it("seules les récurrences suivies portent « Suivie par ta banque »", async () => {
    serve(makeExpected({ tracked_recurring_ids: [10] }))
    view()

    const table = within(await screen.findByRole("table"))
    expect(await table.findByText("Suivie par ta banque")).toBeInTheDocument()
    const row = (name: string) => within(table.getAllByRole("row").find((r) => within(r).queryByText(name))!)
    expect(row("Assurance auto").getByText("Suivie par ta banque")).toBeInTheDocument()
    expect(row("Salle de sport").queryByText("Suivie par ta banque")).not.toBeInTheDocument()
  })
  it("la génération d'une récurrence suivie s'affiche « En pause », les autres restent automatiques", async () => {
    const manual = { ...gym, id: 13, name: "Journal", auto_generate: false }
    const state = serve(makeExpected({ tracked_recurring_ids: [10, 13] }))
    state.recurrences = [insurance, gym, manual]
    view()

    const table = within(await screen.findByRole("table"))
    await table.findAllByText("Suivie par ta banque")
    const row = (name: string) => within(table.getAllByRole("row").find((r) => within(r).queryByText(name))!)
    expect(row("Assurance auto").getByText("En pause")).toBeInTheDocument()
    expect(row("Salle de sport").queryByText("En pause")).not.toBeInTheDocument()
    expect(row("Journal").queryByText("En pause")).not.toBeInTheDocument()
    // Carte mobile et ligne du tableau
    expect(screen.getAllByText("En pause")).toHaveLength(2)
  })
})
