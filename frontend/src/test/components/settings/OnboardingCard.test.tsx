import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { Route, Routes } from "react-router-dom"
import { makeOnboarding } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { LocationDisplay } from "@/test/support/LocationDisplay"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { OnboardingCard } from "@/components/settings/OnboardingCard"
import { OnboardingProvider } from "@/providers/OnboardingProvider"

describe("OnboardingCard", () => {
  it("affiche l'état et rejoue l'assistant", async () => {
    server.use(http.get(apiUrl("/onboarding"), () => HttpResponse.json(makeOnboarding({ status: "done", show_on_start: false, focus: ["budget"] }))))
    const { user } = renderWithProviders(
      <OnboardingProvider>
        <Routes>
          <Route path="/settings" element={<OnboardingCard />} />
          <Route path="*" element={<LocationDisplay />} />
        </Routes>
      </OnboardingProvider>,
      { auth: true, route: "/settings" },
    )

    expect(await screen.findByText("Terminé")).toBeInTheDocument()
    expect(screen.getByText("Sections suivies : Budget")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Rejouer l'onboarding" }))

    expect(await screen.findByLabelText("adresse")).toHaveTextContent("/onboarding")
  })
})
