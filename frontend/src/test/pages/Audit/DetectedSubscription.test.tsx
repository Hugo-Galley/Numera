/** Centre d'Actions : « c'est un abonnement ? » pour une dépense récurrente repérée. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { makeDetected } from "@/test/support/detected"
import { makeActionCenter } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import ActionCenter from "@/pages/Audit/index"
import type { ActionItem } from "@/pages/Audit/types"

const title = "EDF, environ 61,00 € tous les mois : c'est un abonnement ?"
const action: ActionItem = {
  id: "subscription-question-3-abc", type: "subscription", severity: "low", title, description: "Repéré sur Courant.",
  action_label: "Répondre", action_type: "modal_detected_subscription", metadata: makeDetected({ name: "EDF", amount: 61, amount_varies: true }), samples: [],
}

async function open() {
  const state = { actions: [action], bodies: [] as unknown[] }
  server.use(
    http.get(apiUrl("/analytics/actions"), () => HttpResponse.json(makeActionCenter({ actions: state.actions }))),
    http.get(apiUrl("/categories"), () => HttpResponse.json([])),
    http.get(apiUrl("/accounts"), () => HttpResponse.json([])),
    http.post(apiUrl("/recurring-transactions/detected/answer"), async ({ request }) => {
      state.bodies.push(await request.json())
      state.actions = []
      return HttpResponse.json({ recurring_id: 12 })
    }),
  )
  const { user } = renderWithProviders(<ActionCenter />, { route: "/audit", auth: true })
  await user.click(await screen.findByRole("button", { name: /Répondre/ }))
  return { state, user, dialog: within(await screen.findByRole("dialog", { name: title })) }
}

describe("Centre d'Actions : dépense récurrente repérée", () => {
  it("une réponse ferme la fenêtre et retire la question", async () => {
    const { state, user, dialog } = await open()
    expect(dialog.getByText(/environ 61,00/, { selector: "p" })).toBeInTheDocument()

    await user.click(dialog.getByRole("button", { name: "Récurrent, mais pas un abonnement" }))

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(state.bodies).toEqual([{ account_id: 3, key: "3-abc", answer: "recurring" }])
    await waitFor(() => expect(screen.queryByRole("button", { name: /Répondre/ })).not.toBeInTheDocument())
  })

  it("fermer la fenêtre ne décide rien", async () => {
    const { state, user } = await open()

    await user.keyboard("{Escape}")

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(state.bodies).toEqual([])
  })
})
