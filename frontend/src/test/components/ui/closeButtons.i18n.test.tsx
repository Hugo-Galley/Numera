/** Bouton de fermeture des dialogues et panneaux : nommé dans la langue de l'interface (plus « Close » en dur). */
import { screen } from "@testing-library/react"
import { setLanguage } from "@/i18n"
import { renderWithProviders } from "@/test/support/render"
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog"
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet"

const dialog = () => (
  <Dialog open><DialogContent><DialogTitle>Titre</DialogTitle><DialogDescription>Texte</DialogDescription></DialogContent></Dialog>
)
const sheet = () => (
  <Sheet open><SheetContent><SheetTitle>Titre</SheetTitle><SheetDescription>Texte</SheetDescription></SheetContent></Sheet>
)

describe("boutons de fermeture traduits", () => {
  afterEach(() => setLanguage("fr"))

  it.each([["dialogue", dialog], ["panneau", sheet]])("%s : « Fermer » en français, « Close » en anglais", async (_, ui) => {
    const { unmount } = renderWithProviders(ui())
    expect(screen.getByRole("button", { name: "Fermer" })).toBeInTheDocument()
    unmount()

    await setLanguage("en")
    renderWithProviders(ui())
    expect(screen.getByRole("button", { name: "Close" })).toBeInTheDocument()
  })
})
