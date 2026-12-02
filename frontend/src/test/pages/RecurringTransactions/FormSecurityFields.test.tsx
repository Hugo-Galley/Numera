/** Titre investi d'une récurrence (DCA) : estimation des parts, parts entières, saisie manuelle, classification. */
import { useState } from "react"
import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { server } from "@/test/support/server"
import { renderWithProviders } from "@/test/support/render"
import { partial } from "@/test/support/partial"
import { FormSecurityFields } from "@/pages/RecurringTransactions/FormSecurityFields"
import type { RecurringTransactionsCtx } from "@/pages/RecurringTransactions/useRecurringTransactions"

type Form = RecurringTransactionsCtx["formData"]

const baseForm = {
  name: "PEA mensuel", amount: "", ticker: "", isin: "", quantity: "", unit_price: "", whole_shares: false,
  asset_class: "", sector: "", geographic_zone: "", etf_profile_id: null,
}

/** Formulaire réel (état React) autour des champs, et dernier état lisible par le test. */
function setup(initial: Partial<Form> = {}, showSecurities = false) {
  const latest: { form?: Form } = {}
  // Le champ de recherche vérifie le titre saisi auprès du backend
  server.use(http.get(apiUrl("/market/validate"), () => HttpResponse.json({ valid: true })))
  function Harness() {
    const [formData, setFormData] = useState({ ...baseForm, ...initial } as Form)
    const [isManualQuantityOpen, setIsManualQuantityOpen] = useState(false)
    latest.form = formData
    const ctx = partial<RecurringTransactionsCtx>({
      formData, setFormData, isManualQuantityOpen, setIsManualQuantityOpen, showSecurities,
      suggestions: { asset_classes: ["Actions", "Obligations"], sectors: ["Tech"] } as RecurringTransactionsCtx["suggestions"],
    })
    return <FormSecurityFields ctx={ctx} />
  }
  const view = renderWithProviders(<Harness />, { auth: true })
  return { ...view, form: () => latest.form! }
}

describe("FormSecurityFields", () => {
  it("sans titre choisi, pas de bloc de calcul des parts", () => {
    setup()

    expect(screen.getByText("Actif boursier / titre (ETF, action)")).toBeInTheDocument()
    expect(screen.queryByText("Calcul automatique des parts (DCA)")).not.toBeInTheDocument()
  })

  it("avec un titre, un montant et un cours : estimation du nombre de parts", () => {
    setup({ ticker: "CW8.PA", amount: "500", unit_price: "125" })

    expect(screen.getByText("Calcul automatique des parts (DCA)")).toBeInTheDocument()
    expect(screen.getByText("~ 4.0000 parts")).toBeInTheDocument()
  })

  it("sans cours, pas d'estimation", () => {
    setup({ ticker: "CW8.PA", amount: "500", unit_price: "" })

    expect(screen.queryByText(/parts$/)).not.toBeInTheDocument()
  })

  it("« Parts entières (PEA) » se coche dans le formulaire", async () => {
    const { user, form } = setup({ ticker: "CW8.PA" })

    await user.click(screen.getByRole("checkbox"))

    expect(form().whole_shares).toBe(true)
  })

  it("un nombre de parts fixe masque l'option parts entières, « Revenir au calcul auto » l'efface", async () => {
    const { user, form } = setup({ ticker: "CW8.PA" })

    await user.click(screen.getByRole("button", { name: "Fixer un nombre de parts précis (optionnel)" }))
    await user.type(screen.getByLabelText("Nb de parts fixe"), "1.5")
    await user.type(screen.getByLabelText("Cours indicatif (€)"), "98")

    expect(form()).toMatchObject({ quantity: "1.5", unit_price: "98" })
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Revenir au calcul auto" }))

    expect(form().quantity).toBe("")
    expect(screen.queryByLabelText("Nb de parts fixe")).not.toBeInTheDocument()
    expect(screen.getByRole("checkbox")).toBeInTheDocument()
  })

  it("le bouton de saisie manuelle se replie", async () => {
    const { user } = setup({ ticker: "CW8.PA" })

    await user.click(screen.getByRole("button", { name: "Fixer un nombre de parts précis (optionnel)" }))
    await user.click(screen.getByRole("button", { name: "Masquer la saisie manuelle de parts" }))

    expect(screen.queryByLabelText("Nb de parts fixe")).not.toBeInTheDocument()
  })

  it("classification : classe d'actif, secteur et pays alimentent le formulaire", async () => {
    const { user, form } = setup({}, true)

    expect(screen.getByRole("heading", { name: "Répartition des actifs" })).toBeInTheDocument()
    await user.type(screen.getByLabelText("Classe d'actif"), "Actions")
    await user.type(screen.getByLabelText("Secteur"), "Tech")
    const comboboxes = screen.getAllByRole("combobox")
    await user.click(comboboxes[comboboxes.length - 1]) // après la recherche de titre : le pays
    await user.click(await screen.findByRole("option", { name: "France" }))

    expect(form()).toMatchObject({ asset_class: "Actions", sector: "Tech", geographic_zone: "FRA" })
  })
})
