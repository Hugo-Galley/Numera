/** Calendrier du télétravail : navigation entre mois, jours de semaine cliquables, week-ends bloqués, date du salaire. */
import { screen, within } from "@testing-library/react"
import { renderWithProviders } from "@/test/support/render"
import { TelecommutingCalendar } from "@/components/tools/TelecommutingCalendar"

// Novembre 2026 : le 1er est un dimanche
const NOVEMBER = new Date(2026, 10, 16)

function setup(props: Partial<Parameters<typeof TelecommutingCalendar>[0]> = {}) {
  const onDateChange = vi.fn()
  const onSalaryDateChange = vi.fn()
  const onToggleDay = vi.fn()
  const view = renderWithProviders(
    <TelecommutingCalendar currentDate={NOVEMBER} onDateChange={onDateChange} salaryDate={null}
      onSalaryDateChange={onSalaryDateChange} ttDays={[]} onToggleDay={onToggleDay} {...props} />,
  )
  return { ...view, onDateChange, onSalaryDateChange, onToggleDay }
}

/** Bouton d'un jour de la grille du mois (le sélecteur de date du salaire est fermé). */
const day = (n: number) => screen.getByRole("button", { name: String(n) })

describe("TelecommutingCalendar", () => {
  it("affiche le mois, ses 30 jours, et décale le 1er sous dimanche", () => {
    setup()

    expect(screen.getByText("novembre 2026")).toBeInTheDocument()
    expect(day(30)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "31" })).not.toBeInTheDocument()
    expect(day(1)).toBeDisabled() // dimanche
  })

  it("les week-ends sont bloqués, un jour ouvré bascule le télétravail", async () => {
    const { user, onToggleDay } = setup()

    expect(day(7)).toBeDisabled() // samedi
    expect(day(8)).toBeDisabled() // dimanche
    await user.click(day(9)) // lundi

    expect(onToggleDay).toHaveBeenCalledTimes(1)
    expect(onToggleDay.mock.calls[0][0]).toEqual(new Date(2026, 10, 9))
  })

  it("compte les jours de télétravail et autant de tickets", () => {
    setup({ ttDays: [new Date(2026, 10, 3), new Date(2026, 10, 10), new Date(2026, 10, 17)] })

    expect(screen.getByText((_, element) => element?.textContent?.trim() === "3 jours de TT = 3 tickets")).toBeInTheDocument()
  })

  it("mois précédent et suivant remontent la date décalée d'un mois", async () => {
    const { user, onDateChange } = setup()

    await user.click(screen.getByRole("button", { name: "Mois précédent" }))
    await user.click(screen.getByRole("button", { name: "Mois suivant" }))

    expect(onDateChange.mock.calls.map(([d]) => (d as Date).getMonth())).toEqual([9, 11])
  })

  it("la date du salaire s'affiche, ou « Choisir... » si elle manque", () => {
    const { unmount } = setup()
    expect(screen.getByRole("button", { name: /Choisir\.\.\./ })).toBeInTheDocument()
    unmount()

    setup({ salaryDate: new Date(2026, 10, 27) })
    expect(screen.getByRole("button", { name: /27\/11\/2026/ })).toBeInTheDocument()
  })

  it("choisir un jour dans le sélecteur remonte la date du salaire", async () => {
    const { user, onSalaryDateChange } = setup()

    await user.click(screen.getByRole("button", { name: /Choisir\.\.\./ }))
    const picker = within(await screen.findByRole("dialog"))
    await user.click(picker.getByRole("button", { name: /27 novembre 2026/ }))

    expect(onSalaryDateChange).toHaveBeenCalledTimes(1)
    expect((onSalaryDateChange.mock.calls[0][0] as Date).getDate()).toBe(27)
  })
})
