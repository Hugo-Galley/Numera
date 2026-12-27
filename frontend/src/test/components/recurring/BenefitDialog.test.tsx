/** Dialogue d'une aide perçue, seul : préréglages, champs pré-remplis en modification, annulation sans requête. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { recordRequests } from "@/test/support/recordRequests"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { BenefitDialog } from "@/components/recurring/BenefitDialog"
import type { Benefit } from "@/components/recurring/BenefitsSection"
import { nextStep, openSection } from "@/test/support/sections"

const accounts = [{ id: 1, name: "Courant" }, { id: 2, name: "Livret A" }]

const existing = {
  id: 7, name: "Prime d'activité", organization: "CAF", amount: 180.5, payment_day: 6, match_pattern: "CAF PRIME",
  account_id: 1, start_date: "2025-01-01", declaration_interval_months: 3, next_declaration_date: "2026-12-01",
  note: "Trimestre 4", logo: null, auto_generate: true,
} as Benefit

function setup(editing: Benefit | null = null) {
  const onOpenChange = vi.fn()
  const onSaved = vi.fn()
  const view = renderWithProviders(
    <BenefitDialog open editing={editing} accounts={accounts} onOpenChange={onOpenChange} onSaved={onSaved} />,
    { auth: true },
  )
  return { ...view, onOpenChange, onSaved, dialog: () => within(screen.getByRole("dialog")) }
}

describe("BenefitDialog", () => {
  it("le préréglage APL remplit nom, organisme et libellé, sans déclaration", async () => {
    const { user, dialog } = setup()

    await user.click(dialog().getByRole("button", { name: "APL" }))

    expect(dialog().getByLabelText("Nom")).toHaveValue("APL")
    expect(dialog().getByLabelText("Organisme")).toHaveValue("CAF")
    await user.type(dialog().getByLabelText("Montant mensuel (€)"), "250")
    await nextStep(user)
    expect(dialog().getByLabelText("Texte du libellé bancaire")).toHaveValue("CAF")
    await user.click(dialog().getByLabelText(/Ajouter l'entrée chaque mois/))
    await nextStep(user)
    expect(dialog().getByLabelText("Déclaration")).toHaveTextContent("Aucune")
    expect(dialog().queryByLabelText("Prochaine déclaration")).not.toBeInTheDocument()
  })

  it("« Autre aide » vide ce qu'un préréglage avait rempli", async () => {
    const { user, dialog } = setup()

    await user.click(dialog().getByRole("button", { name: "Prime d'activité" }))
    expect(dialog().getByLabelText("Nom")).toHaveValue("Prime d'activité")
    await user.click(dialog().getByRole("button", { name: "Autre aide" }))

    expect(dialog().getByLabelText("Nom")).toHaveValue("")
    expect(dialog().getByLabelText("Organisme")).toHaveValue("")

    await user.type(dialog().getByLabelText("Nom"), "Bourse")
    await user.type(dialog().getByLabelText("Organisme"), "Crous")
    await user.type(dialog().getByLabelText("Montant mensuel (€)"), "100")
    await nextStep(user)
    expect(dialog().getByLabelText("Texte du libellé bancaire")).toHaveValue("")
    await user.type(dialog().getByLabelText("Texte du libellé bancaire"), "CROUS")
    await user.click(dialog().getByLabelText(/Ajouter l'entrée chaque mois/))
    await nextStep(user)
    expect(dialog().queryByLabelText("Prochaine déclaration")).not.toBeInTheDocument()
  })

  it("en modification : titre, champs pré-remplis, pas de préréglages, PATCH du formulaire", async () => {
    let patched: unknown
    server.use(http.patch(apiUrl("/benefits/7"), async ({ request }) => { patched = await request.json(); return HttpResponse.json({ id: 7 }) }))
    const { user, dialog, onSaved, onOpenChange } = setup(existing)

    expect(screen.getByRole("dialog", { name: "Modifier l'aide" })).toBeInTheDocument()
    expect(dialog().queryByRole("button", { name: "APL" })).not.toBeInTheDocument()
    expect(dialog().getByLabelText("Montant mensuel (€)")).toHaveValue("180.5")
    expect(dialog().getByRole("button", { name: /^Versement/ })).toHaveTextContent("Courant · le 6")
    expect(dialog().queryByLabelText("Prochaine déclaration")).not.toBeInTheDocument()
    await openSection(user, "Déclaration", screen.getByRole("dialog"))
    await openSection(user, "Plus d'options", screen.getByRole("dialog"))
    expect(dialog().getByLabelText("Prochaine déclaration")).toHaveValue("2026-12-01")
    expect(dialog().getByLabelText("Note")).toHaveValue("Trimestre 4")

    await user.clear(dialog().getByLabelText("Note"))
    await user.click(dialog().getByRole("button", { name: "Enregistrer" }))

    await waitFor(() => expect(onSaved).toHaveBeenCalled())
    expect(onOpenChange).toHaveBeenCalledWith(false)
    expect(patched).toMatchObject({ name: "Prime d'activité", amount: 180.5, payment_day: 6, account_id: 1,
      declaration_interval_months: 3, next_declaration_date: "2026-12-01", note: null, auto_generate: true })
    expect(await screen.findByText("Aide mise à jour")).toBeInTheDocument()
  })

  it("en modification, une section repliée qui bloque l'enregistrement se déplie", async () => {
    const { user, dialog, onSaved } = setup({ ...existing, account_id: null })
    expect(dialog().queryByLabelText("Compte de réception")).not.toBeInTheDocument()

    await user.click(dialog().getByRole("button", { name: "Enregistrer" }))

    expect(await screen.findByText("Choisis le compte de réception pour générer les versements")).toBeInTheDocument()
    expect(dialog().getByLabelText("Compte de réception")).toBeInTheDocument()
    expect(onSaved).not.toHaveBeenCalled()
  })

  it("Annuler ferme sans rien envoyer", async () => {
    const requests = recordRequests()
    const { user, dialog, onOpenChange, onSaved } = setup()

    await user.click(dialog().getByRole("button", { name: "Annuler" }))

    expect(onOpenChange).toHaveBeenCalledWith(false)
    expect(onSaved).not.toHaveBeenCalled()
    expect(requests.filter((r) => r.method !== "GET")).toEqual([])
  })

  it("prévient que rien n'est ajouté sur un compte relié à une banque, le détail derrière « En savoir plus »", async () => {
    const { user } = setup()

    expect(screen.getByRole("dialog")).toHaveAccessibleDescription(/sauf sur un compte relié à ta banque/)
    await openSection(user, "En savoir plus")
    expect(screen.getByText(/Sur un compte relié à ta banque, rien n'est ajouté : le vrai versement est reconnu/)).toBeInTheDocument()
  })
})
