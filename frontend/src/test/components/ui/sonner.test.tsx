/** Notifications (sonner) : suivent le thème choisi dans l'application (UIProvider), pas celui du système. */
import { screen, waitFor } from "@testing-library/react"
import { toast } from "sonner"
import { safeStorage } from "@/lib/storage"
import { renderWithProviders } from "@/test/support/render"

describe("Toaster", () => {
  it("thème sombre choisi dans l'application : notifications sombres, même si le système est clair", async () => {
    safeStorage.setItem("theme", "dark")
    renderWithProviders(<p>page</p>)

    toast.success("Enregistré")
    expect(await screen.findByText("Enregistré")).toBeInTheDocument()
    // Le thème est porté par la liste des notifications (attribut de sonner, sans rôle dédié)
    await waitFor(() => expect(document.querySelector("[data-sonner-toaster]")).toHaveAttribute("data-sonner-theme", "dark"))
  })
})
