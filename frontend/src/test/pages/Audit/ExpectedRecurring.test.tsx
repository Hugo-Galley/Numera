/** Centre d'Actions : « c'est bien cette opération ? » pour une récurrence suivie par la banque. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { makeExpected, makeOperation } from "@/test/support/expected"
import { makeActionCenter } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import ActionCenter from "@/pages/Audit/index"
import type { ActionItem } from "@/pages/Audit/types"

const title = "Assurance auto : c'est bien cette opération ?"
const question = makeOperation({ amount: 47.5, amount_changed: true })
const action: ActionItem = {
  id: "recurring-question-10-501", type: "audit", severity: "medium", title, description: "PRLV SEPA MAIF 8842, 47,50 € le 07/12/2026",
  action_label: "Répondre", action_type: "modal_expected_recurring", metadata: question, samples: [],
}

function serve(answer?: () => Response) {
  const state = { actions: [action], bodies: [] as unknown[] }
  server.use(
    http.get(apiUrl("/analytics/actions"), () => HttpResponse.json(makeActionCenter({ actions: state.actions }))),
    http.get(apiUrl("/categories"), () => HttpResponse.json([])),
    http.get(apiUrl("/accounts"), () => HttpResponse.json([])),
    http.post(apiUrl("/recurring-transactions/10/expected/answer"), async ({ request }) => {
      state.bodies.push(await request.json())
      if (answer) return answer()
      state.actions = []
      return HttpResponse.json(makeExpected())
    }),
  )
  return state
}

async function open() {
  const { user } = renderWithProviders(<ActionCenter />, { route: "/audit", auth: true })
  await user.click(await screen.findByRole("button", { name: /Répondre/ }))
  return { user, dialog: within(await screen.findByRole("dialog", { name: title })) }
}

describe("Centre d'Actions : récurrence à confirmer", () => {
  it.each([
    ["Oui", { accepted: true, update_amount: false }],
    ["Non", { accepted: false, update_amount: false }],
    ["Oui, c'est le nouveau montant", { accepted: true, update_amount: true }],
  ])("« %s » envoie la réponse, ferme la fenêtre et retire l'action", async (name, body) => {
    const state = serve()
    const { user, dialog } = await open()
    expect(dialog.getByText("PRLV SEPA MAIF 8842")).toBeInTheDocument()
    expect(dialog.getByText(/au lieu de 42,00/)).toBeInTheDocument()

    await user.click(dialog.getByRole("button", { name }))

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(state.bodies).toEqual([{ transaction_id: 501, ...body }])
    await waitFor(() => expect(screen.queryByRole("button", { name: /Répondre/ })).not.toBeInTheDocument())
  })

  it("réponse refusée : message du serveur, la fenêtre reste ouverte", async () => {
    serve(() => HttpResponse.json({ detail: "Cette opération n'attend pas de réponse" }, { status: 422 }))
    const { user, dialog } = await open()

    await user.click(dialog.getByRole("button", { name: "Oui" }))

    expect(await screen.findByText("Cette opération n'attend pas de réponse")).toBeInTheDocument()
    expect(screen.getByRole("dialog", { name: title })).toBeInTheDocument()
  })

  it("fermer la fenêtre ne décide rien", async () => {
    const state = serve()
    const { user } = await open()

    await user.keyboard("{Escape}")

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(state.bodies).toEqual([])
  })
})
