/** Règles de classement : liste, création, modification, remboursement, plusieurs textes, application, suppression. */
import { screen, waitFor, within } from "@testing-library/react"
import type { UserEvent } from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { makeCategory } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { RulesTab } from "@/components/classement/RulesTab"
import { openSection } from "@/test/support/sections"

interface Rule {
  id: number
  patterns: string[]
  is_reimbursement: boolean
  category_id: number | null
  merchant_name: string | null
  direction: string | null
  transaction_type: string | null
  priority: number
}

const CATEGORIES = [
  makeCategory({ id: 3, name: "Transport" }),
  makeCategory({ id: 12, name: "Rendu par les proches", type: "revenu", role: "remboursement" }),
  makeCategory({ id: 22, name: "Rendu aux proches", type: "depense", role: "remboursement" }),
  makeCategory({ id: 40, name: "Vieille catégorie", archived: true }),
]

/** Règles en mémoire ; les écritures sont consignées. */
function serveRules(initial: Rule[] = []) {
  const state = { rules: [...initial], writes: [] as { method: string; path: string; body: unknown }[] }
  server.use(
    http.get(apiUrl("/categorization-rules/"), () => HttpResponse.json(state.rules)),
    http.get(apiUrl("/categories"), () => HttpResponse.json(CATEGORIES)),
    http.post(apiUrl("/categorization-rules/"), async ({ request }) => {
      const body = (await request.json()) as Omit<Rule, "id">
      state.writes.push({ method: "POST", path: "/categorization-rules/", body })
      state.rules.push({ id: 50, ...body })
      return HttpResponse.json({ id: 50, ...body })
    }),
    http.patch(apiUrl("/categorization-rules/:id"), async ({ request, params }) => {
      const body = (await request.json()) as Omit<Rule, "id">
      state.writes.push({ method: "PATCH", path: `/categorization-rules/${params.id}`, body })
      state.rules = state.rules.map((r) => (String(r.id) === params.id ? { ...r, ...body } : r))
      return HttpResponse.json({ id: Number(params.id), ...body })
    }),
    http.post(apiUrl("/categorization-rules/:id/apply"), ({ params }) => {
      state.writes.push({ method: "POST", path: `/categorization-rules/${params.id}/apply`, body: null })
      return HttpResponse.json({ modified_count: 2 })
    }),
    http.delete(apiUrl("/categorization-rules/:id"), ({ params }) => {
      state.writes.push({ method: "DELETE", path: `/categorization-rules/${params.id}`, body: null })
      state.rules = state.rules.filter((r) => String(r.id) !== params.id)
      return new HttpResponse(null, { status: 204 })
    }),
  )
  return state
}

const UBER: Rule = { id: 1, patterns: ["UBER"], is_reimbursement: false, category_id: 3, merchant_name: "Taxi", direction: "Sortie", transaction_type: "Sortie", priority: 5 }
const MUM: Rule = { id: 2, patterns: ["MARIE DUPONT", "Dupont Marie"], is_reimbursement: true, category_id: null, merchant_name: "Maman", direction: null, transaction_type: null, priority: 0 }

async function openTab(initial: Rule[] = []) {
  const state = serveRules(initial)
  const { user } = renderWithProviders(<RulesTab />, { auth: true })
  await screen.findByRole("button", { name: "Nouvelle règle" })
  return { state, user }
}

async function openNew(user: UserEvent) {
  await user.click(screen.getByRole("button", { name: "Nouvelle règle" }))
  return screen.getByRole("dialog", { name: "Nouvelle règle" })
}

const textField = (dialog: HTMLElement) => within(dialog).getByRole("textbox", { name: "Texte du relevé" })

async function pickCategory(user: UserEvent, dialog: HTMLElement, name: string) {
  await user.click(within(dialog).getByRole("combobox", { name: "Catégorie" }))
  await user.click(screen.getByRole("option", { name }))
}

describe("liste des règles", () => {
  it("montre le nom, les textes et où vont les opérations ; rien d'inutile sur une règle simple", async () => {
    await openTab([UBER, MUM])

    const taxi = screen.getByRole("button", { name: "Modifier la règle Taxi" })
    for (const text of ["UBER", "Transport", "Sorties seulement", "Type → Sortie", "Priorité : 5"]) expect(taxi).toHaveTextContent(text)
    const mum = screen.getByRole("button", { name: "Modifier la règle Maman" })
    expect(mum).toHaveTextContent("MARIE DUPONT · Dupont Marie")
    expect(mum).toHaveTextContent("Remboursement")
    expect(mum).not.toHaveTextContent("Priorité")
  })

  it("aucune règle : état vide", async () => {
    await openTab()
    expect(screen.getByText(/Aucune règle pour l'instant/)).toBeInTheDocument()
  })

  it("échec du chargement : alerte avec « Réessayer », jamais l'état vide", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined)
    serveRules([UBER])
    server.use(http.get(apiUrl("/categorization-rules/"), () => HttpResponse.json({ detail: "boom" }, { status: 500 }), { once: true }))
    const { user } = renderWithProviders(<RulesTab />, { auth: true })

    expect(await screen.findByRole("alert")).toHaveTextContent("Impossible de charger les règles.")
    await user.click(screen.getByRole("button", { name: "Réessayer" }))
    expect(await screen.findByText("UBER")).toBeInTheDocument()
  })
})

describe("création", () => {
  it("plusieurs textes, un nom et une catégorie ; un texte encore dans le champ est pris aussi", async () => {
    const { state, user } = await openTab()
    const dialog = await openNew(user)

    await user.type(textField(dialog), "NETFLIX{Enter}")
    await user.type(textField(dialog), "  NFLX  ")
    await user.type(within(dialog).getByRole("textbox", { name: "Nom affiché" }), "Netflix")
    await pickCategory(user, dialog, "Transport")
    await user.click(within(dialog).getByRole("button", { name: "Créer la règle" }))

    expect(await screen.findByText("Règle créée")).toBeInTheDocument()
    expect(state.writes).toEqual([{ method: "POST", path: "/categorization-rules/", body: {
      patterns: ["NETFLIX", "NFLX"], is_reimbursement: false, category_id: 3, merchant_name: "Netflix", direction: null, transaction_type: null, priority: 0,
    } }])
    expect(await screen.findByText("NETFLIX · NFLX")).toBeInTheDocument()
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
  })

  it("remboursement : annonce les deux catégories, masque catégorie, sens et type, et n'en envoie aucun", async () => {
    const { state, user } = await openTab()
    const dialog = await openNew(user)
    await user.type(textField(dialog), "THOMAS")
    await pickCategory(user, dialog, "Transport")

    await user.click(within(dialog).getByRole("radio", { name: "Remboursement" }))
    expect(dialog).toHaveTextContent("Rendu par les proches")
    expect(dialog).toHaveTextContent("Rendu aux proches")
    expect(within(dialog).queryByRole("combobox")).not.toBeInTheDocument()
    await openSection(user, "Plus d'options", dialog)
    expect(within(dialog).queryByRole("combobox")).not.toBeInTheDocument()
    await user.click(within(dialog).getByRole("button", { name: "Créer la règle" }))

    await screen.findByText("Règle créée")
    expect(state.writes[0].body).toEqual({
      patterns: ["THOMAS"], is_reimbursement: true, category_id: null, merchant_name: null, direction: null, transaction_type: null, priority: 0,
    })
  })

  it("options : sens, type et priorité", async () => {
    const { state, user } = await openTab()
    const dialog = await openNew(user)
    await user.type(textField(dialog), "REMB")
    await openSection(user, "Plus d'options", dialog)
    await user.click(within(dialog).getByRole("combobox", { name: "Opérations concernées" }))
    await user.click(screen.getByRole("option", { name: "Sorties seulement" }))
    await user.click(within(dialog).getByRole("combobox", { name: "Type" }))
    await user.click(screen.getByRole("option", { name: "Forcer en entrée" }))
    await user.clear(within(dialog).getByRole("spinbutton"))
    await user.type(within(dialog).getByRole("spinbutton"), "2")
    await user.click(within(dialog).getByRole("button", { name: "Créer la règle" }))

    await screen.findByText("Règle créée")
    expect(state.writes[0].body).toMatchObject({ category_id: null, direction: "Sortie", transaction_type: "Entree", priority: 2 })
  })

  it("sans texte : rien ne part, le champ le dit", async () => {
    const { state, user } = await openTab()
    const dialog = await openNew(user)
    await user.click(within(dialog).getByRole("button", { name: "Créer la règle" }))

    expect(within(dialog).getByRole("alert")).toHaveTextContent("Indique au moins un texte du relevé.")
    expect(state.writes).toEqual([])
  })

  it("un texte ajouté par erreur se retire ; un doublon n'est pas ajouté", async () => {
    const { user } = await openTab()
    const dialog = await openNew(user)
    await user.type(textField(dialog), "UBER{Enter}uber{Enter}LYFT{Enter}")
    expect(within(dialog).getAllByRole("button", { name: /^Retirer/ })).toHaveLength(2)
    await user.click(within(dialog).getByRole("button", { name: "Retirer UBER" }))
    expect(within(dialog).queryByText("UBER")).not.toBeInTheDocument()
    expect(within(dialog).getByText("LYFT")).toBeInTheDocument()
  })

  it("refus du serveur : son message s'affiche, la fenêtre reste ouverte", async () => {
    const { user } = await openTab()
    server.use(http.post(apiUrl("/categorization-rules/"), () => HttpResponse.json({ detail: "Nom déjà pris" }, { status: 409 })))
    const dialog = await openNew(user)
    await user.type(textField(dialog), "UBER")
    await user.click(within(dialog).getByRole("button", { name: "Créer la règle" }))

    expect(await screen.findByText("Nom déjà pris")).toBeInTheDocument()
    expect(screen.getByRole("dialog", { name: "Nouvelle règle" })).toBeInTheDocument()
  })
})

describe("modification", () => {
  it("le formulaire est prérempli ; seul ce qui est changé change, et l'ancien suit sur demande", async () => {
    const { state, user } = await openTab([UBER])
    await user.click(screen.getByRole("button", { name: "Modifier la règle Taxi" }))
    const dialog = screen.getByRole("dialog", { name: "Modifier la règle" })
    expect(within(dialog).getByText("UBER")).toBeInTheDocument()
    expect(within(dialog).getByRole("combobox", { name: "Catégorie" })).toHaveTextContent("Transport")
    expect(dialog).toHaveTextContent("gardent leur catégorie")

    const name = within(dialog).getByRole("textbox", { name: "Nom affiché" })
    expect(name).toHaveValue("Taxi")
    await user.clear(name)
    await user.type(name, "VTC")
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }))

    expect(await screen.findByText("Règle modifiée")).toBeInTheDocument()
    expect(state.writes).toEqual([{ method: "PATCH", path: "/categorization-rules/1", body: {
      patterns: ["UBER"], is_reimbursement: false, category_id: 3, merchant_name: "VTC", direction: "Sortie", transaction_type: "Sortie", priority: 5,
    } }])
    expect(await screen.findByRole("button", { name: "Modifier la règle VTC" })).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Appliquer aux anciennes" }))
    expect(await screen.findByText("2 transactions mises à jour")).toBeInTheDocument()
    expect(state.writes[1].path).toBe("/categorization-rules/1/apply")
  })

  it("une catégorie archivée reste celle de la règle tant qu'on n'en choisit pas une autre", async () => {
    const { state, user } = await openTab([{ ...UBER, category_id: 40 }])
    await user.click(screen.getByRole("button", { name: "Modifier la règle Taxi" }))
    const dialog = screen.getByRole("dialog")
    expect(within(dialog).getByRole("combobox", { name: "Catégorie" })).toHaveTextContent("Vieille catégorie")
    await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }))
    await screen.findByText("Règle modifiée")
    expect(state.writes[0].body).toMatchObject({ category_id: 40 })
  })

  it("« Annuler » ne garde rien pour l'ouverture suivante", async () => {
    const { state, user } = await openTab([UBER, MUM])
    await user.click(screen.getByRole("button", { name: "Modifier la règle Taxi" }))
    await user.type(screen.getByRole("textbox", { name: "Nom affiché" }), "XXX")
    await user.click(screen.getByRole("button", { name: "Annuler" }))
    await user.click(screen.getByRole("button", { name: "Modifier la règle Maman" }))
    expect(screen.getByRole("textbox", { name: "Nom affiché" })).toHaveValue("Maman")
    expect(screen.getByRole("radio", { name: "Remboursement" })).toBeChecked()
    expect(state.writes).toEqual([])
  })
})

describe("suppression et application", () => {
  it("suppression confirmée : DELETE, toast, règle retirée", async () => {
    const { state, user } = await openTab([UBER])
    await user.click(screen.getByRole("button", { name: "Supprimer la règle Taxi" }))
    const confirmDialog = await screen.findByRole("dialog", { name: "Confirmer" })
    await user.click(within(confirmDialog).getByRole("button", { name: "Supprimer" }))

    expect(await screen.findByText("Règle supprimée")).toBeInTheDocument()
    expect(state.writes).toEqual([{ method: "DELETE", path: "/categorization-rules/1", body: null }])
    await waitFor(() => expect(screen.queryByText("UBER")).not.toBeInTheDocument())
  })

  it("suppression annulée : aucune requête", async () => {
    const { state, user } = await openTab([UBER])
    await user.click(screen.getByRole("button", { name: "Supprimer la règle Taxi" }))
    await user.click(within(await screen.findByRole("dialog", { name: "Confirmer" })).getByRole("button", { name: "Annuler" }))
    expect(state.writes).toEqual([])
    expect(screen.getByText("UBER")).toBeInTheDocument()
  })

  it("« Appliquer à l'existant » : nombre de transactions modifiées", async () => {
    const { user } = await openTab([UBER])
    server.use(http.post(apiUrl("/categorization-rules/apply-all"), () => HttpResponse.json({ modified_count: 12 })))
    await user.click(screen.getByRole("button", { name: "Appliquer à l'existant" }))
    expect(await screen.findByText("12 transactions mises à jour")).toBeInTheDocument()
  })
})
