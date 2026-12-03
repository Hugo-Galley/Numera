/** Simulateur, événements de vie : supprimer un événement visible retire bien celui-là, même si un autre est masqué. */
import { screen } from "@testing-library/react"
import { renderWithProviders } from "@/test/support/render"
import { EventsTab } from "@/components/analytics/WealthSimulator/EventsTab"
import { Tabs } from "@/components/ui/tabs"

type Ctx = Parameters<typeof EventsTab>[0]["ctx"]

describe("EventsTab", () => {
  it("un événement au-delà de l'horizon est masqué ; supprimer le suivant passe son vrai rang", async () => {
    const handleRemoveEvent = vi.fn()
    const ctx = {
      activeEventsCount: 1,
      events: [{ year: 40, amount: 5000, label: "Héritage" }, { year: 3, amount: -20000, label: "Voiture" }],
      formatCurrency: (v: number) => `${v} €`,
      handleAddEvent: vi.fn(), handleRemoveEvent,
      newEvent: { year: 1, amount: 0, label: "" }, setNewEvent: vi.fn(),
      params: { years: 20 },
    } as unknown as Ctx
    const { user } = renderWithProviders(<Tabs value="events"><EventsTab ctx={ctx} /></Tabs>)

    expect(screen.queryByText("Héritage")).not.toBeInTheDocument()
    expect(screen.getByText("Voiture")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Supprimer" }))
    expect(handleRemoveEvent).toHaveBeenCalledWith(1)
  })
})
