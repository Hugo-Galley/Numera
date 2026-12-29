/** Fiscalité et Audit en anglais : cartes d'enveloppes, libellés de type, constantes lues à l'affichage. */
import { screen } from "@testing-library/react"
import { setLanguage } from "@/i18n"
import { renderWithProviders } from "@/test/support/render"
import { severityLabel } from "@/pages/Audit/types"
import { KIND_LABELS } from "@/pages/Tax/types"
import { WrapperRow } from "@/pages/Tax/WrapperRow"
import { makeCard } from "./data"

const card = makeCard({
  kind: "assurance_vie", account_id: 4, account_name: "Mon contrat", age_years: 8.4, milestone_years: 8, milestone_reached: true, allowance: 4600,
})

describe("fiscalité et audit en anglais", () => {
  afterEach(() => setLanguage("fr"))

  it("libellés calculés à la lecture, pas figés à l'import", async () => {
    expect(KIND_LABELS.assurance_vie).toBe("Assurance-vie")
    expect(severityLabel.high).toBe("Priorité haute")
    await setLanguage("en")
    expect(KIND_LABELS.assurance_vie).toBe("Life insurance")
    expect(severityLabel.high).toBe("High priority")
    expect(severityLabel.low).toBe("Suggestion")
  })

  it("carte d'enveloppe : ancienneté et seuil atteint", async () => {
    await setLanguage("en")
    renderWithProviders(<WrapperRow card={card} year={2026} />)
    expect(screen.getByText("8 years reached")).toBeInTheDocument()
    expect(screen.getByText("Life insurance")).toBeInTheDocument()
  })

  it("carte d'enveloppe en français", () => {
    renderWithProviders(<WrapperRow card={card} year={2026} />)
    expect(screen.getByText("8 ans atteints")).toBeInTheDocument()
  })
})
