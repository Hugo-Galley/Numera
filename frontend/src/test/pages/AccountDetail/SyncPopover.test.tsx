/** Pop-in « Synchro » de l'en-tête : connexion d'une xpub ou d'une clé Coinbase, synchro, déconnexion. */
import { screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { http, HttpResponse } from "msw"
import { toast } from "sonner"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { SyncPopover } from "@/pages/AccountDetail/SyncPopover"

const connected = { account_id: 9, provider: "bitcoin_xpub", hint: "zpub…tZYs", last_sync_at: "2026-12-07T10:00:00", last_error: null }

describe("SyncPopover", () => {
  it("connecte une xpub puis lance la première synchro", async () => {
    let listing: unknown[] = []
    const bodies: unknown[] = []
    const synced: string[] = []
    server.use(
      http.get(apiUrl("/connections"), () => HttpResponse.json(listing)),
      http.put(apiUrl("/connections/9"), async ({ request }) => {
        bodies.push(await request.json())
        listing = [connected]
        return HttpResponse.json(connected)
      }),
      http.post(apiUrl("/connections/9/sync"), () => { synced.push("9"); return HttpResponse.json(connected) }),
    )
    const onSynced = vi.fn()
    renderWithProviders(<SyncPopover accountId={9} onSynced={onSynced} />, { auth: true })

    await userEvent.click(await screen.findByRole("button", { name: "Synchronisation non configurée" }))
    await userEvent.type(await screen.findByLabelText("Clé publique étendue"), "zpub123")
    await userEvent.click(screen.getByRole("button", { name: "Connecter" }))

    expect(await screen.findByText("zpub…tZYs")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Synchronisé automatiquement" })).toBeInTheDocument()
    expect(bodies).toEqual([{ provider: "bitcoin_xpub", credentials: { xpub: "zpub123" } }])
    expect(synced).toEqual(["9"])
    expect(onSynced).toHaveBeenCalled()
  })

  it("demande le nom et la clé privée pour Coinbase", async () => {
    server.use(http.get(apiUrl("/connections"), () => HttpResponse.json([])))
    renderWithProviders(<SyncPopover accountId={9} onSynced={() => {}} />, { auth: true })

    await userEvent.click(await screen.findByRole("button", { name: "Synchronisation non configurée" }))
    await userEvent.click(await screen.findByRole("button", { name: "Coinbase" }))
    expect(screen.getByLabelText("Nom de la clé d'API")).toBeInTheDocument()
    expect(screen.getByLabelText("Clé privée")).toBeInTheDocument()
    expect(screen.queryByLabelText("Clé publique étendue")).not.toBeInTheDocument()
  })

  it("affiche l'erreur de la dernière synchro et permet de déconnecter", async () => {
    let listing: unknown[] = [{ ...connected, last_error: "Coinbase a refusé cette clé" }]
    server.use(
      http.get(apiUrl("/connections"), () => HttpResponse.json(listing)),
      http.delete(apiUrl("/connections/9"), () => { listing = []; return new HttpResponse(null, { status: 204 }) }),
    )
    renderWithProviders(<SyncPopover accountId={9} onSynced={() => {}} />, { auth: true })

    await userEvent.click(await screen.findByRole("button", { name: "Dernière synchro en échec" }))
    expect(await screen.findByText("Coinbase a refusé cette clé")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Déconnecter" }))
    expect(await screen.findByRole("button", { name: "Connecter" })).toBeInTheDocument()
  })

  it("une synchro en échec n'est pas annoncée comme réussie", async () => {
    const failed = { ...connected, last_error: "Service injoignable" }
    server.use(
      http.get(apiUrl("/connections"), () => HttpResponse.json([failed])),
      http.post(apiUrl("/connections/9/sync"), () => HttpResponse.json(failed)),
    )
    const success = vi.spyOn(toast, "success")
    const error = vi.spyOn(toast, "error")
    renderWithProviders(<SyncPopover accountId={9} onSynced={() => {}} />, { auth: true })

    await userEvent.click(await screen.findByRole("button", { name: "Dernière synchro en échec" }))
    await userEvent.click(await screen.findByRole("button", { name: "Synchroniser" }))
    await waitFor(() => expect(error).toHaveBeenCalledWith("Service injoignable"))
    expect(success).not.toHaveBeenCalled()
  })
})
