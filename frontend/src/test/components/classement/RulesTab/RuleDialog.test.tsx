/** Formulaire de règle ouvert depuis le Centre d'Actions : suggestions préremplies, regroupement appliqué aussitôt. */
import { screen, waitFor, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { RuleDialog } from "@/components/classement/RulesTab/RuleDialog"
import { makeCategory } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

function setup(props: Partial<React.ComponentProps<typeof RuleDialog>>) {
  const calls: { path: string; body?: unknown }[] = []
  server.use(
    http.post(apiUrl("/categorization-rules/"), async ({ request }) => {
      calls.push({ path: "create", body: await request.json() })
      return HttpResponse.json({ id: 9 })
    }),
    http.post(apiUrl("/categorization-rules/9/apply"), () => {
      calls.push({ path: "apply" })
      return HttpResponse.json({ modified_count: 7 })
    }),
  )
  const onSaved = vi.fn()
  const onClose = vi.fn()
  const view = renderWithProviders(
    <RuleDialog categories={[makeCategory({ id: 3, name: "Courses" })]} onSaved={onSaved} onClose={onClose} {...props} />, { auth: true })
  return { calls, onSaved, onClose, ...view }
}

it("règle suggérée : texte, catégorie et sens préremplis", async () => {
  const { calls, onSaved, onClose, user } = setup({ initial: { patterns: ["CARREFOUR"], category_id: 3, direction: "Sortie" } })
  await user.click(screen.getByRole("button", { name: "Créer la règle" }))
  await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1))
  expect(onClose).toHaveBeenCalledTimes(1)
  expect(calls).toEqual([{ path: "create", body: {
    patterns: ["CARREFOUR"], is_reimbursement: false, category_id: 3, merchant_name: null, direction: "Sortie", transaction_type: null, priority: 0,
  } }])
})

it("écritures à regrouper : toutes reprises, règle appliquée aux anciennes avant de relire la liste", async () => {
  const { calls, onSaved, user } = setup({ applyOnSave: true, initial: { patterns: ["CB KFC 12", "KFC LILLE"], merchant_name: "KFC" } })
  const dialog = screen.getByRole("dialog")
  expect(within(dialog).getByText("KFC LILLE")).toBeInTheDocument()
  onSaved.mockImplementation(() => calls.push({ path: "reload" }))
  await user.click(screen.getByRole("button", { name: "Créer la règle" }))
  await waitFor(() => expect(onSaved).toHaveBeenCalled())
  expect(calls.map((c) => c.path)).toEqual(["create", "apply", "reload"])
  expect(await screen.findByText("7 transactions mises à jour")).toBeInTheDocument()
})
