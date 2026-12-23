/** Détail d'un jour du calendrier : le solde de fin de journée est dans la devise du compte affiché. */
import { screen } from "@testing-library/react"
import { formatCurrency } from "@/lib/utils"
import type { CalendarCtx } from "@/pages/Calendar/useCalendar"
import { DayDetailDialog } from "@/pages/Calendar/DayDetailDialog"
import { partial } from "@/test/support/factories"
import { renderWithProviders } from "@/test/support/render"

const plain = (text: string | null) => (text ?? "").replace(/\s/g, " ")

describe("DayDetailDialog", () => {
  it.each(["USD", "EUR"])("compte en %s : solde du jour dans cette devise, comme dans la grille", (currency) => {
    const ctx = partial<CalendarCtx>({
      balanceCurrency: currency, isPrivacyMode: false, isDayDetailOpen: true, selectedDay: "2026-11-10", selectedDayEvents: [],
      setIsDayDetailOpen: () => undefined, getBalanceForDay: () => 500, handleValidate: async () => undefined, validating: null,
    })
    renderWithProviders(<DayDetailDialog ctx={ctx} />)

    expect(plain(screen.getByRole("dialog").textContent)).toContain(plain(formatCurrency(500, currency)))
  })
})
