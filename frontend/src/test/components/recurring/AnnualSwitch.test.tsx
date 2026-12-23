/** Passage d'un abonnement mensuel à l'annuel : simulation par le backend, puis bascule de la récurrence. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { describe, expect, it, vi } from "vitest"
import { AnnualSwitchButton } from "@/components/recurring/AnnualSwitch"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

const simulation = (overrides: Record<string, unknown> = {}) => ({
  recurring_id: 7, name: "Spotify", currency: "EUR", monthly_amount: 12.99, annual_amount: 129.99,
  remaining_amount: 0, billed_months: 12, current_annual_cost: 155.88, annual_monthly_equivalent: 10.83, first_year_cost: 129.99,
  annual_saving: 25.89, first_year_saving: 25.89, saving_pct: 16.6, free_months: 2, verdict: "worth_it",
  ...overrides,
})

function serve(sim = simulation()) {
  const queries: string[] = []
  const posts: unknown[] = []
  server.use(
    http.get(apiUrl("/recurring-transactions/:id/annual-switch"), ({ request }) => {
      queries.push(new URL(request.url).search)
      return HttpResponse.json(sim)
    }),
    http.post(apiUrl("/recurring-transactions/:id/annual-switch"), async ({ request }) => {
      posts.push(await request.json())
      return HttpResponse.json({})
    }),
  )
  return { queries, posts }
}

const onSwitched = vi.fn()

async function openAndType(annual: string) {
  const rendered = renderWithProviders(
    <AnnualSwitchButton sub={{ name: "Spotify", recurring_id: 7, frequency: "monthly" }} onSwitched={onSwitched} />,
    { auth: true },
  )
  await rendered.user.click(screen.getByRole("button", { name: /Passer en annuel/ }))
  await rendered.user.type(screen.getByLabelText("Prix annuel"), annual)
  return rendered
}

describe("AnnualSwitchButton", () => {
  it("n'apparaît que pour une récurrence mensuelle", () => {
    renderWithProviders(
      <AnnualSwitchButton sub={{ name: "Assurance", recurring_id: 3, frequency: "yearly" }} onSwitched={() => {}} />,
      { auth: true },
    )
    expect(screen.queryByRole("button", { name: /Passer en annuel/ })).not.toBeInTheDocument()
  })

  it("affiche l'économie calculée par le backend et le verdict", async () => {
    const { queries } = serve()
    await openAndType("129.99")

    expect(await screen.findByText("Rentable dès la première année")).toBeInTheDocument()
    expect(screen.getByText(/25,89/)).toBeInTheDocument()
    expect(queries[queries.length - 1]).toContain("annual_amount=129.99")
  })

  it("compare au nombre de mensualités prélevées, hors mois exclus", async () => {
    serve(simulation({ billed_months: 10, current_annual_cost: 100, annual_saving: -10, first_year_saving: -10, saving_pct: -10, free_months: -1, verdict: "not_worth_it" }))
    await openAndType("110")

    expect(await screen.findByText("10 mensualités")).toBeInTheDocument()
  })

  it("signale une perte quand l'annuel coûte plus cher", async () => {
    serve(simulation({ annual_saving: -4, first_year_saving: -4, saving_pct: -4.2, free_months: -0.5, verdict: "not_worth_it" }))
    await openAndType("100")

    expect(await screen.findByText("Pas rentable : l'annuel coûte plus cher")).toBeInTheDocument()
  })

  it("bascule la récurrence et prévient la page", async () => {
    const { posts } = serve()
    const { user } = await openAndType("129.99")
    await screen.findByText("Rentable dès la première année")

    await user.click(screen.getByRole("button", { name: "Passer à l'annuel" }))

    await waitFor(() => expect(onSwitched).toHaveBeenCalled())
    expect(posts).toHaveLength(1)
    expect(posts[0]).toMatchObject({ annual_amount: 129.99 })
    expect((posts[0] as { switch_date: string }).switch_date).toMatch(/^\d{4}-\d{2}-\d{2}T00:00:00$/)
  })
})
