/** Retour de la banque : consentement enregistré une seule fois, liaison des comptes, erreurs. */
import { StrictMode } from "react"
import { screen } from "@testing-library/react"
import { Route, Routes } from "react-router-dom"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { listAccounts } from "@/test/support/handlers/accounts"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { makeAccount } from "@/test/support/factories"
import { LocationDisplay } from "@/test/support/LocationDisplay"
import { makeSession } from "@/test/support/banking"
import BankingCallback from "@/pages/BankingCallback"

const accounts = [
  { ...makeAccount({ id: 9, name: "Compte joint", type: "courant" }), active: true },
  { ...makeAccount({ id: 11, name: "Livret A", type: "epargne" }), active: true },
  { ...makeAccount({ id: 12, name: "PEA", type: "investissement" }), active: true },
  { ...makeAccount({ id: 13, name: "Ancien livret", type: "epargne" }), active: false },
]

function renderAt(search: string, strict = false) {
  const page = (
    <Routes>
      <Route path="/banking/callback" element={<BankingCallback />} />
      <Route path="*" element={<LocationDisplay />} />
    </Routes>
  )
  return renderWithProviders(strict ? <StrictMode>{page}</StrictMode> : page, { auth: true, route: `/banking/callback${search}` })
}

describe("BankingCallback", () => {
  it("n'échange le code qu'une fois (StrictMode) et pré-remplit les comptes déjà liés", async () => {
    const bodies: unknown[] = []
    server.use(
      http.post(apiUrl("/banking/sessions"), async ({ request }) => {
        bodies.push(await request.json())
        return HttpResponse.json(makeSession())
      }),
      listAccounts(accounts),
    )
    renderAt("?code=code-strict&state=st-1", true)

    const first = await screen.findByLabelText("Compte Numera pour Compte chèques")
    expect(first).toHaveValue("9")
    expect(screen.getByLabelText("Compte Numera pour Livret A")).toHaveValue("")
    const options = Array.from(first.querySelectorAll("option")).map((o) => o.textContent)
    expect(options).toEqual(["Ne pas lier", "Compte joint", "Livret A"])
    expect(bodies).toEqual([{ code: "code-strict", state: "st-1" }])
  })

  it("lie et synchronise chaque compte choisi puis ouvre le compte", async () => {
    const calls: string[] = []
    const linkBodies: unknown[] = []
    server.use(
      http.post(apiUrl("/banking/sessions"), () => HttpResponse.json(makeSession({ accounts: [{ ...makeSession().accounts[0], linked_account_id: null }, makeSession().accounts[1]] }))),
      listAccounts(accounts),
      http.put(apiUrl("/banking/links/:id"), async ({ request, params }) => {
        calls.push(`PUT ${params.id}`)
        linkBodies.push(await request.json())
        return HttpResponse.json({})
      }),
      http.post(apiUrl("/banking/links/:id/sync"), ({ params }) => { calls.push(`SYNC ${params.id}`); return HttpResponse.json({}) }),
    )
    const { user } = renderAt("?code=code-save&state=st-2")

    await user.selectOptions(await screen.findByLabelText("Compte Numera pour Livret A"), "11")
    await user.click(screen.getByRole("button", { name: "Enregistrer" }))

    expect(await screen.findByText("/accounts/11")).toBeInTheDocument()
    expect(calls).toEqual(["PUT 11", "SYNC 11"])
    expect(linkBodies).toEqual([{ session_id: 3, account_uid: "uid-2" }])
    expect(await screen.findByText("Comptes liés et synchronisés")).toBeInTheDocument()
  })

  it("plusieurs comptes liés : retour à la liste des comptes", async () => {
    server.use(
      http.post(apiUrl("/banking/sessions"), () => HttpResponse.json(makeSession())),
      listAccounts(accounts),
      http.put(apiUrl("/banking/links/:id"), () => HttpResponse.json({})),
      http.post(apiUrl("/banking/links/:id/sync"), () => HttpResponse.json({})),
    )
    const { user } = renderAt("?code=code-multi&state=st-3")

    await user.selectOptions(await screen.findByLabelText("Compte Numera pour Livret A"), "11")
    await user.click(screen.getByRole("button", { name: "Enregistrer" }))
    expect(await screen.findByText("/accounts")).toBeInTheDocument()
  })

  it("banque sans compte partagé : explique quoi faire chez Enable Banking", async () => {
    server.use(
      http.post(apiUrl("/banking/sessions"), () => HttpResponse.json(makeSession({ accounts: [] }))),
      listAccounts(accounts),
    )
    renderAt("?code=code-vide&state=st-5")
    expect(await screen.findByText(/Banque Test n'a partagé aucun compte/)).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Ouvrir Enable Banking" })).toBeInTheDocument()
  })

  it("refus de la banque : message clair et retour, sans appel au serveur", async () => {
    renderAt("?error=access_denied&error_description=L%27utilisateur%20a%20annul%C3%A9")

    expect(await screen.findByText("Ta banque n'a pas autorisé l'accès")).toBeInTheDocument()
    expect(screen.getByText(/L'utilisateur a annulé/)).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Retour aux paramètres" })).toHaveAttribute("href", "/settings?tab=data")
  })

  it("adresse sans code : demande de relancer la connexion", async () => {
    renderAt("")
    expect(await screen.findByText(/Adresse de retour incomplète/)).toBeInTheDocument()
  })

  it("échange refusé par le serveur : affiche son message", async () => {
    server.use(
      http.post(apiUrl("/banking/sessions"), () => HttpResponse.json({ detail: "Code déjà utilisé" }, { status: 400 })),
      listAccounts(accounts),
    )
    renderAt("?code=code-err&state=st-4")
    expect(await screen.findByText(/Code déjà utilisé/)).toBeInTheDocument()
  })
})
