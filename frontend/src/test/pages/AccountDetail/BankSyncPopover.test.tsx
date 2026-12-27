/** Pop-in « Synchro » bancaire de l'en-tête d'un compte courant / d'épargne : lié, non lié, expiré, non configuré. */
import { screen, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { CONFIGURED, inDays, makeLink, makeSession, stubAssign } from "@/test/support/banking"
import BankSyncPopover from "@/pages/AccountDetail/BankSyncPopover"
import type { BankLink } from "@/lib/api/banking"
import { openSection } from "@/test/support/sections"

afterEach(() => vi.unstubAllGlobals())

function configured(links: unknown[], sessions: unknown[] = [makeSession()]) {
  server.use(
    http.get(apiUrl("/banking/settings"), () => HttpResponse.json(CONFIGURED)),
    http.get(apiUrl("/banking/links"), () => HttpResponse.json(links)),
    http.get(apiUrl("/banking/sessions"), () => HttpResponse.json(sessions)),
  )
}

const render = (onSynced = () => {}) => renderWithProviders(<BankSyncPopover accountId={9} currency="EUR" onSynced={onSynced} />, { auth: true })

describe("BankSyncPopover", () => {
  it("opérations rapprochées de tes saisies : compte affiché, rien quand il n'y en a pas", async () => {
    configured([makeLink({ last_merged: 2 })])
    const { user } = render()

    await user.click(await screen.findByRole("button", { name: "Synchronisé avec ta banque" }))
    const panel = await screen.findByRole("dialog")
    await openSection(user, "Détails et connexion", panel)
    expect(within(panel).getByText("2 opérations rapprochées de tes saisies")).toBeInTheDocument()
  })


  it("compte lié : détail de la synchro et synchronisation manuelle", async () => {
    configured([makeLink()])
    const synced: string[] = []
    server.use(http.post(apiUrl("/banking/links/9/sync"), () => { synced.push("9"); return HttpResponse.json(makeLink()) }))
    const onSynced = vi.fn()
    const { user } = render(onSynced)

    await user.click(await screen.findByRole("button", { name: "Synchronisé avec ta banque" }))
    const panel = await screen.findByRole("dialog")
    expect(within(panel).getByText("FR76 •••• 1234")).toHaveClass("amount-blur")
    await openSection(user, "Détails et connexion", panel)
    expect(within(panel).getByText("4 transactions importées à la dernière synchro")).toBeInTheDocument()
    expect(within(panel).queryByText(/rapprochée/)).not.toBeInTheDocument()
    expect(within(panel).getByText(/Consentement valable jusqu'au/)).toBeInTheDocument()

    await user.click(within(panel).getByRole("button", { name: "Synchroniser" }))
    expect(await screen.findByText("Synchronisation terminée")).toBeInTheDocument()
    expect(synced).toEqual(["9"])
    expect(onSynced).toHaveBeenCalled()
  })

  it("écart de solde ou erreur : pastille ambre, montant du backend affiché", async () => {
    configured([makeLink({ balance_gap: -12.5, last_error: "La banque ne répond pas" })])
    const { user } = render()

    await user.click(await screen.findByRole("button", { name: "Synchro bancaire à vérifier" }))
    expect(await screen.findByText(/Écart avec le solde de la banque : -12,50/)).toBeInTheDocument()
    expect(screen.getByText("La banque ne répond pas")).toBeInTheDocument()
  })

  it("consentement expiré : pastille rouge et renouvellement par la banque", async () => {
    const assign = stubAssign()
    const bodies: unknown[] = []
    configured([makeLink({ valid_until: inDays(-1) })])
    server.use(http.post(apiUrl("/banking/authorize"), async ({ request }) => {
      bodies.push(await request.json())
      return HttpResponse.json({ url: "https://bank.example/renew" })
    }))
    const { user } = render()

    await user.click(await screen.findByRole("button", { name: "Consentement bancaire expiré" }))
    await user.click(await screen.findByRole("button", { name: "Renouveler" }))
    await vi.waitFor(() => expect(assign).toHaveBeenCalledWith("https://bank.example/renew"))
    expect(bodies).toEqual([{ aspsp_name: "Banque Test", country: "FR", renew_session_id: 3 }])
  })

  it("délie le compte après confirmation", async () => {
    let links = [makeLink()]
    const deleted: string[] = []
    configured([])
    server.use(
      http.get(apiUrl("/banking/links"), () => HttpResponse.json(links)),
      http.delete(apiUrl("/banking/links/9"), () => { deleted.push("9"); links = []; return new HttpResponse(null, { status: 204 }) }),
    )
    const { user } = render()

    await user.click(await screen.findByRole("button", { name: "Synchronisé avec ta banque" }))
    await openSection(user, "Détails et connexion", await screen.findByRole("dialog"))
    await user.click(await screen.findByRole("button", { name: "Délier" }))
    await user.click(within(await screen.findByRole("dialog", { name: "Confirmer" })).getByRole("button", { name: "Délier" }))

    expect(await screen.findByText("Compte délié")).toBeInTheDocument()
    expect(deleted).toEqual(["9"])
  })

  it("non lié : lie un compte bancaire libre d'une banque autorisée puis synchronise", async () => {
    let links: BankLink[] = []
    const calls: unknown[] = []
    configured([])
    server.use(
      http.get(apiUrl("/banking/links"), () => HttpResponse.json(links)),
      http.put(apiUrl("/banking/links/9"), async ({ request }) => {
        calls.push(await request.json())
        links = [makeLink({ account_uid: "uid-2" })]
        return HttpResponse.json(links[0])
      }),
      http.post(apiUrl("/banking/links/9/sync"), () => { calls.push("sync"); return HttpResponse.json(links[0]) }),
    )
    const { user } = render()

    await user.click(await screen.findByRole("button", { name: "Banque non connectée" }))
    const select = await screen.findByLabelText("Compte bancaire")
    expect(Array.from(select.querySelectorAll("option")).map((o) => o.textContent)).toEqual(["Banque Test · Livret A"])
    await user.click(screen.getByRole("button", { name: "Lier" }))

    expect(await screen.findByText("Compte lié et synchronisé")).toBeInTheDocument()
    expect(calls).toEqual([{ session_id: 3, account_uid: "uid-2" }, "sync"])
  })

  it("non lié sans compte libre : propose de connecter une banque", async () => {
    configured([], [makeSession({ accounts: [] })])
    server.use(http.get(apiUrl("/banking/aspsps"), () => HttpResponse.json([])))
    const { user } = render()

    await user.click(await screen.findByRole("button", { name: "Banque non connectée" }))
    expect(await screen.findByText("Aucun compte bancaire libre : connecte une banque.")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Connecter une banque" }))
    expect(await screen.findByRole("dialog", { name: "Choisis ta banque" })).toBeInTheDocument()
  })

  it("Enable Banking non configuré : lien vers les Paramètres", async () => {
    const { user } = render()

    await user.click(await screen.findByRole("button", { name: "Banque non connectée" }))
    expect(await screen.findByText("Configure d'abord Enable Banking dans les Paramètres.")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Ouvrir les paramètres" })).toHaveAttribute("href", "/settings?tab=data")
  })
})
