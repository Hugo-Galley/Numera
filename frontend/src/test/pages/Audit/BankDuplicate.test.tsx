/** Centre d'Actions : opération bancaire importée dans le doute, « C'est la même » ou « Garder les deux ». */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { makeAccount, makeActionCenter, makeCategory } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import ActionCenter from "@/pages/Audit/index"
import type { ActionItem } from "@/pages/Audit/types"

const duplicate: ActionItem = {
  id: "bank-duplicate-5",
  type: "audit",
  severity: "medium",
  title: "Doublon possible avec ta saisie",
  description: "« CB BAR DU COIN » (2,50 €, le 12/11/2026) ressemble à ta saisie « Café » du 11/11/2026. C'est la même opération ?",
  action_label: "Vérifier",
  action_type: "modal_bank_duplicate",
  metadata: { bank_id: 5, manual_id: 4 },
  samples: [
    { merchant: "CB BAR DU COIN", date: "2026-11-12", amount: 2.5, currency: "EUR" },
    { merchant: "Café", date: "2026-11-11", amount: 2.5, currency: "EUR" },
  ],
}

function serve() {
  const state = { actions: [duplicate], writes: [] as string[] }
  const write = (path: string, response: Response) => { state.writes.push(path); state.actions = []; return response }
  server.use(
    http.get(apiUrl("/analytics/actions"), () => HttpResponse.json(makeActionCenter({ actions: state.actions }))),
    http.get(apiUrl("/categories"), () => HttpResponse.json([makeCategory()])),
    http.get(apiUrl("/accounts"), () => HttpResponse.json([makeAccount()])),
    http.post(apiUrl("/transactions/:id/merge-duplicate"), ({ params }) => write(`/transactions/${params.id}/merge-duplicate`, HttpResponse.json({ id: 4 }))),
    http.post(apiUrl("/transactions/:id/keep-both"), ({ params }) => write(`/transactions/${params.id}/keep-both`, new HttpResponse(null, { status: 204 }))),
  )
  return state
}

async function open() {
  const { user } = renderWithProviders(<ActionCenter />, { route: "/audit", auth: true })
  await user.click(await screen.findByRole("button", { name: /Vérifier/ }))
  const dialog = await screen.findByRole("dialog", { name: "Doublon possible avec ta saisie" })
  return { user, dialog }
}

describe("Centre d'Actions : doublon possible d'une saisie", () => {
  it("montre les deux lignes ; « C'est la même » fusionne et l'action disparaît", async () => {
    const state = serve()
    const { user, dialog } = await open()

    expect(within(dialog).getByText("CB BAR DU COIN")).toBeInTheDocument()
    expect(within(dialog).getByText("Café")).toBeInTheDocument()
    await user.click(within(dialog).getByRole("button", { name: "C'est la même" }))

    expect(await screen.findByText("Opérations rapprochées")).toBeInTheDocument()
    expect(state.writes).toEqual(["/transactions/5/merge-duplicate"])
    await waitFor(() => expect(screen.queryByRole("button", { name: /Vérifier/ })).not.toBeInTheDocument())
  })

  it("« Garder les deux » écarte le doublon", async () => {
    const state = serve()
    const { user, dialog } = await open()

    await user.click(within(dialog).getByRole("button", { name: "Garder les deux" }))

    expect(await screen.findByText("Les deux opérations sont gardées")).toBeInTheDocument()
    expect(state.writes).toEqual(["/transactions/5/keep-both"])
  })

  it("fermer la fenêtre ne décide rien", async () => {
    const state = serve()
    const { user } = await open()

    await user.keyboard("{Escape}")

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(state.writes).toEqual([])
  })
})
