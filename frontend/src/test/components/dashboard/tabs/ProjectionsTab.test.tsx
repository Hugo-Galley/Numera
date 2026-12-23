/** Onglet Projections : solde projeté, point bas, prochains flux et analyse de trésorerie (chiffres du backend). */
import { screen } from "@testing-library/react"
import { partial } from "@/test/support/factories"
import { renderWithProviders } from "@/test/support/render"
import type { CashflowProjection } from "@/components/dashboard/types"
import { ProjectionsTab } from "@/components/dashboard/tabs/ProjectionsTab"

const event = (name: string, amount: number, is_income: boolean, date: string) => ({ name, amount, is_income, date })
const projection = partial<CashflowProjection>({
  // Écart du serveur, volontairement différent de la soustraction : le client ne le recalcule pas
  current_balance: 1000, projected_balance: 1450, projected_change: 444.44, low_point: 300, low_point_date: "2026-07-03T00:00:00",
  points: [{ date: "2026-07-01T00:00:00", balance: 1000 }, { date: "2026-07-03T00:00:00", balance: 300 }],
  events: [event("Salaire", 2000, true, "2026-07-01T00:00:00"), event("Loyer", 750, false, "2026-07-05T00:00:00")],
})

describe("ProjectionsTab", () => {
  it("affiche le solde projeté avec l'écart signé, le point bas daté et le nombre de flux attendus", () => {
    renderWithProviders(<ProjectionsTab projection={projection} displayCurrency="EUR" />, { auth: true })

    expect(screen.getByText("Solde projeté à 60 j")).toBeInTheDocument()
    expect(screen.getByText(/1\s450,00/)).toBeInTheDocument()
    expect(screen.getByText(/\+444,44/)).toBeInTheDocument()
    // Le point bas figure dans la carte et dans la phrase d'analyse
    expect(screen.getAllByText(/300,00/).length).toBeGreaterThan(0)
    expect(screen.getByText(/Prévu le 3 juillet/)).toBeInTheDocument()
    expect(screen.getByText("2")).toBeInTheDocument()
  })

  it("liste les prochains flux : revenus en « + », dépenses en « - »", () => {
    renderWithProviders(<ProjectionsTab projection={projection} displayCurrency="EUR" />, { auth: true })

    expect(screen.getByText("Salaire")).toBeInTheDocument()
    expect(screen.getByText(/\+2\s000,00/)).toBeInTheDocument()
    expect(screen.getByText("Loyer")).toBeInTheDocument()
    expect(screen.getByText(/-750,00/)).toBeInTheDocument()
  })

  it("point bas positif : analyse « reste positif » et conseil d'épargne si le solde progresse", () => {
    renderWithProviders(<ProjectionsTab projection={projection} displayCurrency="EUR" />, { auth: true })

    expect(screen.getByText(/devrait rester/)).toBeInTheDocument()
    expect(screen.getByText("Conseil")).toBeInTheDocument()
    expect(screen.getByText(/excédent de trésorerie prévu/)).toBeInTheDocument()
  })

  it("point bas négatif et solde en baisse : analyse « sous zéro », pas de conseil, écart sans signe +", () => {
    renderWithProviders(
      <ProjectionsTab projection={partial<CashflowProjection>({ ...projection, projected_balance: 800, projected_change: -222.22, low_point: -150 })} displayCurrency="EUR" />,
      { auth: true },
    )

    expect(screen.getByText(/sous zéro/)).toBeInTheDocument()
    expect(screen.queryByText("Conseil")).not.toBeInTheDocument()
    expect(screen.queryByText(/\+222,22/)).not.toBeInTheDocument()
    expect(screen.getByText(/-222,22/)).toBeInTheDocument()
  })

  it("aucune projection : valeurs à zéro, date « - », aucun flux, sans erreur", () => {
    renderWithProviders(<ProjectionsTab projection={null} displayCurrency="EUR" />, { auth: true })

    expect(screen.getByText(/Prévu le -/)).toBeInTheDocument()
    expect(screen.getByText("0")).toBeInTheDocument()
    expect(screen.queryByText("Salaire")).not.toBeInTheDocument()
  })

  it("devise d'affichage : les montants suivent la devise demandée", () => {
    renderWithProviders(<ProjectionsTab projection={projection} displayCurrency="USD" />, { auth: true })

    expect(screen.getAllByText(/\$/).length).toBeGreaterThan(0)
  })

  it("vue « Tous les comptes » : le solde projeté dit qu'il additionne tous les comptes", () => {
    renderWithProviders(<ProjectionsTab projection={projection} displayCurrency="EUR" allAccounts />, { auth: true })

    expect(screen.getByText("Solde projeté à 60 j · tous les comptes")).toBeInTheDocument()
    expect(screen.getByText(/Somme de tous tes comptes actifs/)).toBeInTheDocument()
  })

  it("point bas aujourd'hui : « aujourd'hui » plutôt qu'une date de prévision", () => {
    vi.useFakeTimers({ toFake: ["Date"] })
    vi.setSystemTime(new Date(2026, 10, 23, 10))
    try {
      renderWithProviders(
        <ProjectionsTab projection={partial<CashflowProjection>({ ...projection, low_point_date: "2026-11-23" })} displayCurrency="EUR" />,
        { auth: true },
      )
      expect(screen.getByText(/Aujourd'hui : le solde ne descend pas plus bas/)).toBeInTheDocument()
      expect(screen.queryByText(/Prévu le/)).not.toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })
})
