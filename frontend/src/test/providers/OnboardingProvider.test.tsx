/** Redirection du premier lancement et masquage des sections décochées. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { makeOnboarding } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { LocationDisplay } from "@/test/support/LocationDisplay"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { Sidebar } from "@/components/layout/Sidebar"
import { OnboardingProvider } from "@/providers/OnboardingProvider"

const serve = (state: ReturnType<typeof makeOnboarding>) =>
  server.use(http.get(apiUrl("/onboarding"), () => HttpResponse.json(state)))

describe("OnboardingProvider", () => {
  it("premier lancement : redirige vers l'assistant", async () => {
    serve(makeOnboarding())
    renderWithProviders(<OnboardingProvider><LocationDisplay /></OnboardingProvider>, { auth: true, route: "/accounts" })

    await waitFor(() => expect(screen.getByLabelText("adresse")).toHaveTextContent("/onboarding"))
  })

  it("instance qui a déjà des comptes : aucune redirection", async () => {
    serve(makeOnboarding({ show_on_start: false, has_accounts: true }))
    renderWithProviders(<OnboardingProvider><LocationDisplay /></OnboardingProvider>, { auth: true, route: "/accounts" })

    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(screen.getByLabelText("adresse")).toHaveTextContent("/accounts")
  })

  it("lecture impossible : l'application n'est pas bloquée", async () => {
    server.use(http.get(apiUrl("/onboarding"), () => HttpResponse.json({ detail: "boom" }, { status: 500 })))
    renderWithProviders(<OnboardingProvider><LocationDisplay /></OnboardingProvider>, { auth: true, route: "/accounts" })

    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(screen.getByLabelText("adresse")).toHaveTextContent("/accounts")
  })

  it("masque du menu les sections décochées", async () => {
    serve(makeOnboarding({ show_on_start: false, focus: ["budget", "savings"] }))
    renderWithProviders(<OnboardingProvider><Sidebar /></OnboardingProvider>, { auth: true, route: "/accounts" })

    await waitFor(() => expect(screen.queryByRole("link", { name: "Investissements" })).not.toBeInTheDocument())
    expect(screen.queryByRole("link", { name: "Fiscalité" })).not.toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Épargne" })).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Échéances" })).toBeInTheDocument()
  })

  it("sans fournisseur, le menu reste complet", () => {
    renderWithProviders(<Sidebar />, { auth: true })

    expect(screen.getByRole("link", { name: "Investissements" })).toBeInTheDocument()
  })
})
