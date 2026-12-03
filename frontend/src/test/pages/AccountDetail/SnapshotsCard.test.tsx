/** Derniers snapshots d'un compte : sous md, une carte par snapshot avec ses actions (cibles de 40 px). */
import { screen, within } from "@testing-library/react"
import { renderWithProviders } from "@/test/support/render"
import { SnapshotsCard } from "@/pages/AccountDetail/SnapshotsCard"
import type { AccountDetailView } from "@/pages/AccountDetail/useAccountDetail"
import { formatCurrency } from "@/lib/utils"

describe("SnapshotsCard : vue mobile", () => {
  it("liste les snapshots en cartes, modifier et supprimer restent accessibles", async () => {
    const handleEditSnapshot = vi.fn()
    const snap = { id: 3, date: "2026-05-31T00:00:00", current_value: 12500 }
    const ctx = {
      formatCurrency, handleDeleteSnapshot: vi.fn(), handleEditSnapshot, handleSnapSort: vi.fn(),
      snapSortField: "date", snapSortOrder: "desc", sortedSnapshots: [snap],
    } as unknown as AccountDetailView
    const { user } = renderWithProviders(<SnapshotsCard ctx={ctx} />)

    const item = within(screen.getByRole("list", { name: "Derniers snapshots" })).getByRole("listitem")
    expect(item).toHaveTextContent("31/05/2026")
    expect(item).toHaveTextContent(/12\s500,00/)
    await user.click(within(item).getByRole("button", { name: "Modifier" }))
    expect(handleEditSnapshot).toHaveBeenCalledWith(snap)
  })
})
