/** Détail d'une classe d'actif : chaque compte listé s'ouvre au clavier. */
import { screen } from "@testing-library/react"
import { renderWithProviders } from "@/test/support/render"
import { DrillDownDialog } from "@/pages/Investments/DrillDownDialog"
import type { InvestmentsCtx } from "@/pages/Investments/useInvestments"

describe("DrillDownDialog : clavier", () => {
  it("Entrée sur un compte ferme le dialogue et ouvre le compte", async () => {
    const setDrillDown = vi.fn()
    const handleAccountClick = vi.fn()
    const ctx = {
      drillDown: { title: "Actions", items: [{ account_id: 7, account_name: "PEA", value: 1000, percentage_of_group: 100 }] },
      setDrillDown, handleAccountClick,
    } as unknown as InvestmentsCtx
    const { user } = renderWithProviders(<DrillDownDialog ctx={ctx} />)

    screen.getByRole("button", { name: /PEA/ }).focus()
    await user.keyboard("{Enter}")
    expect(setDrillDown).toHaveBeenCalledWith(null)
    expect(handleAccountClick).toHaveBeenCalledWith(7)
  })
})
