/** Paramètres → Données : identifiants Enable Banking (mot de passe exigé) et banques connectées. */
import { screen, within } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { listAccounts } from "@/test/support/handlers/accounts"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { makeAccount } from "@/test/support/factories"
import { CONFIGURED, inDays, makeSession, stubAssign } from "@/test/support/banking"
import { BankingCard } from "@/components/settings/BankingCard"

afterEach(() => vi.unstubAllGlobals())

function configured(sessions: unknown[]) {
  server.use(
    http.get(apiUrl("/banking/settings"), () => HttpResponse.json(CONFIGURED)),
    http.get(apiUrl("/banking/sessions"), () => HttpResponse.json(sessions)),
    listAccounts([makeAccount({ id: 9, name: "Compte joint" })]),
  )
}

describe("BankingCard", () => {
  it("non configuré : enregistre l'Application ID et la clé après confirmation du mot de passe", async () => {
    let settings: object = { app_id: null, has_private_key: false, redirect_url: "", configured: false }
    const bodies: unknown[] = []
    server.use(
      http.get(apiUrl("/banking/settings"), () => HttpResponse.json(settings)),
      http.put(apiUrl("/banking/settings"), async ({ request }) => {
        bodies.push(await request.json())
        settings = { ...CONFIGURED }
        return HttpResponse.json(settings)
      }),
      http.get(apiUrl("/banking/sessions"), () => HttpResponse.json([])),
      listAccounts([]),
    )
    const { user } = renderWithProviders(<BankingCard />, { auth: true })

    expect(await screen.findByText(/Renseigne l'adresse de ton instance Numera/)).toBeInTheDocument()
    expect(screen.queryByText("Banques connectées")).not.toBeInTheDocument()
    await user.type(screen.getByLabelText("Application ID"), "app-123")
    await user.type(screen.getByLabelText("Clé privée (PEM)"), "cle-pem-de-test")
    await user.click(screen.getByRole("button", { name: "Enregistrer" }))
    await user.type(await screen.findByLabelText("Mot de passe actuel"), "admin")
    await user.click(screen.getByRole("button", { name: "Confirmer" }))

    expect(await screen.findByText("Connexion bancaire enregistrée")).toBeInTheDocument()
    expect(bodies).toEqual([{ app_id: "app-123", private_key: "cle-pem-de-test", current_password: "admin" }])
    expect(await screen.findByText(/Clé enregistrée/)).toBeInTheDocument()
    expect(screen.getByLabelText("Clé privée (PEM)")).toHaveValue("")
    expect(screen.getByText("https://numera.example/banking/callback")).toBeInTheDocument()
    expect(screen.getByText("Aucune banque connectée pour l'instant.")).toBeInTheDocument()
  })

  it("n'envoie rien si le mot de passe est annulé, et pas de clé si le champ reste vide", async () => {
    const bodies: unknown[] = []
    configured([])
    server.use(http.put(apiUrl("/banking/settings"), async ({ request }) => { bodies.push(await request.json()); return HttpResponse.json(CONFIGURED) }))
    const { user } = renderWithProviders(<BankingCard />, { auth: true })

    await user.click(await screen.findByRole("button", { name: "Enregistrer" }))
    await user.click(await screen.findByRole("button", { name: "Annuler" }))
    expect(bodies).toEqual([])

    await user.click(screen.getByRole("button", { name: "Enregistrer" }))
    await user.type(await screen.findByLabelText("Mot de passe actuel"), "admin")
    await user.click(screen.getByRole("button", { name: "Confirmer" }))
    await vi.waitFor(() => expect(bodies).toEqual([{ app_id: "app-123", current_password: "admin" }]))
  })

  it("liste les banques : échéance, comptes liés, alerte proche, expiration", async () => {
    configured([
      makeSession(),
      makeSession({ id: 4, aspsp_name: "Banque Bientôt", valid_until: inDays(3), accounts: [] }),
      makeSession({ id: 5, aspsp_name: "Banque Finie", status: "expired", valid_until: inDays(-2), accounts: [] }),
    ])
    renderWithProviders(<BankingCard />, { auth: true })

    const list = await screen.findByRole("region", { name: "Banques connectées" })
    expect(within(list).getByText(/Expire dans 120 jours/)).toBeInTheDocument()
    expect(within(list).getByText("→ Compte joint")).toBeInTheDocument()
    expect(within(list).getByText("Non lié")).toBeInTheDocument()
    expect(within(list).getByText("FR76 •••• 1234")).toHaveClass("amount-blur")
    expect(within(list).getByText("Expire dans 3 jours")).toHaveClass("text-amber-700")
    expect(within(list).getByText("Consentement expiré")).toHaveClass("text-rose-700")
  })

  it("renouvelle un consentement en repassant par la banque", async () => {
    const assign = stubAssign()
    const bodies: unknown[] = []
    configured([makeSession()])
    server.use(http.post(apiUrl("/banking/authorize"), async ({ request }) => {
      bodies.push(await request.json())
      return HttpResponse.json({ url: "https://bank.example/renew" })
    }))
    const { user } = renderWithProviders(<BankingCard />, { auth: true })

    await user.click(await screen.findByRole("button", { name: "Renouveler" }))
    await vi.waitFor(() => expect(assign).toHaveBeenCalledWith("https://bank.example/renew"))
    expect(bodies).toEqual([{ aspsp_name: "Banque Test", country: "FR", renew_session_id: 3 }])
  })

  it("supprime une banque après confirmation", async () => {
    let sessions = [makeSession()]
    const deleted: string[] = []
    configured([])
    server.use(
      http.get(apiUrl("/banking/sessions"), () => HttpResponse.json(sessions)),
      http.delete(apiUrl("/banking/sessions/:id"), ({ params }) => {
        deleted.push(String(params.id))
        sessions = []
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user } = renderWithProviders(<BankingCard />, { auth: true })

    await user.click(await screen.findByRole("button", { name: "Supprimer" }))
    const dialog = await screen.findByRole("dialog")
    expect(within(dialog).getByText(/Supprimer la connexion à Banque Test/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole("button", { name: "Supprimer" }))

    expect(await screen.findByText("Banque supprimée")).toBeInTheDocument()
    expect(deleted).toEqual(["3"])
    expect(await screen.findByText("Aucune banque connectée pour l'instant.")).toBeInTheDocument()
  })

  it("copie l'URL de retour", async () => {
    configured([])
    const { user } = renderWithProviders(<BankingCard />, { auth: true })
    const writeText = vi.spyOn(navigator.clipboard, "writeText")

    await user.click(await screen.findByRole("button", { name: "Copier l'URL de retour" }))
    expect(writeText).toHaveBeenCalledWith("https://numera.example/banking/callback")
    expect(await screen.findByText("URL copiée")).toBeInTheDocument()
  })

  it("un échec de chargement propose de réessayer", async () => {
    server.use(http.get(apiUrl("/banking/settings"), () => HttpResponse.json({ detail: "boom" }, { status: 500 })))
    renderWithProviders(<BankingCard />, { auth: true })
    expect(await screen.findByText("Impossible de charger la connexion bancaire")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Réessayer" })).toBeInTheDocument()
  })
})
