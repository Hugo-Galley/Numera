/** Choix de la banque : recherche dans la liste d'Enable Banking puis redirection vers la banque choisie. */
import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { stubAssign } from "@/test/support/banking"
import { BankPickerDialog } from "@/components/banking/BankPickerDialog"
import { loadBankingCatalog } from "@/i18n/bankingCatalog"

const banks = [
  { name: "Banque Test", country: "FR", logo: "https://enablebanking.com/brands/FR/Test/", maximum_consent_validity: 15552000 },
  { name: "Crédit Exemple", country: "FR", logo: "", maximum_consent_validity: 7776000 },
]

// Le dialogue est toujours ouvert depuis un parent qui a chargé le catalogue
beforeAll(() => loadBankingCatalog())
afterEach(() => vi.unstubAllGlobals())

describe("BankPickerDialog", () => {
  it("filtre par nom puis envoie le navigateur vers la banque", async () => {
    const assign = stubAssign()
    const countries: (string | null)[] = []
    const bodies: unknown[] = []
    server.use(
      http.get(apiUrl("/banking/aspsps"), ({ request }) => {
        countries.push(new URL(request.url).searchParams.get("country"))
        return HttpResponse.json(banks)
      }),
      http.post(apiUrl("/banking/authorize"), async ({ request }) => {
        bodies.push(await request.json())
        return HttpResponse.json({ url: "https://bank.example/auth?x=1" })
      }),
    )
    const { user } = renderWithProviders(<BankPickerDialog open onOpenChange={() => {}} />, { auth: true })

    expect(await screen.findByRole("option", { name: "Crédit Exemple" })).toBeInTheDocument()
    await user.type(screen.getByLabelText("Rechercher une banque"), "test")
    expect(screen.queryByRole("option", { name: "Crédit Exemple" })).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Continuer vers ma banque" })).toBeDisabled()

    await user.click(screen.getByRole("option", { name: "Banque Test" }))
    await user.click(screen.getByRole("button", { name: "Continuer vers ma banque" }))

    await vi.waitFor(() => expect(assign).toHaveBeenCalledWith("https://bank.example/auth?x=1"))
    expect(countries).toEqual(["FR"])
    expect(bodies).toEqual([{ aspsp_name: "Banque Test", country: "FR" }])
  })

  it("recharge la liste quand le pays change et dit quand rien ne correspond", async () => {
    const countries: (string | null)[] = []
    server.use(http.get(apiUrl("/banking/aspsps"), ({ request }) => {
      countries.push(new URL(request.url).searchParams.get("country"))
      return HttpResponse.json([])
    }))
    const { user } = renderWithProviders(<BankPickerDialog open onOpenChange={() => {}} />, { auth: true })

    expect(await screen.findByText("Aucune banque trouvée")).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText("Pays"), "BE")
    await vi.waitFor(() => expect(countries).toEqual(["FR", "BE"]))
  })

  it("affiche l'erreur du serveur si la redirection échoue", async () => {
    server.use(
      http.get(apiUrl("/banking/aspsps"), () => HttpResponse.json(banks)),
      http.post(apiUrl("/banking/authorize"), () => HttpResponse.json({ detail: "Enable Banking indisponible" }, { status: 502 })),
    )
    const { user } = renderWithProviders(<BankPickerDialog open onOpenChange={() => {}} />, { auth: true })

    await user.click(await screen.findByRole("option", { name: "Banque Test" }))
    await user.click(screen.getByRole("button", { name: "Continuer vers ma banque" }))
    expect(await screen.findByText("Enable Banking indisponible")).toBeInTheDocument()
  })

  it("dit pourquoi la liste ne charge pas, sans prétendre qu'aucune banque n'existe, et permet de réessayer", async () => {
    let calls = 0
    server.use(http.get(apiUrl("/banking/aspsps"), () => {
      calls += 1
      return calls === 1 ? HttpResponse.json({ detail: "Clé privée refusée" }, { status: 422 }) : HttpResponse.json(banks)
    }))
    const { user } = renderWithProviders(<BankPickerDialog open onOpenChange={() => {}} />, { auth: true })

    expect(await screen.findByText("Clé privée refusée")).toBeInTheDocument()
    expect(screen.queryByText("Aucune banque trouvée")).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Réessayer" }))
    expect(await screen.findByRole("option", { name: "Banque Test" })).toBeInTheDocument()
  })
})
