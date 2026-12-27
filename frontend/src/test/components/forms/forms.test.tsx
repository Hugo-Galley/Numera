/** Briques des pop-ins allégées : section repliable, création en étapes, « En savoir plus ». */
import { screen } from "@testing-library/react"
import { FormSection } from "@/components/forms/FormSection"
import { LearnMore } from "@/components/forms/LearnMore"
import { StepGuide } from "@/components/forms/StepGuide"
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog"
import { renderWithProviders } from "@/test/support/render"
import { nextStep, openSection } from "@/test/support/sections"

describe("FormSection", () => {
  it("repliée : titre et résumé seulement ; dépliée : le contenu remplace le résumé", async () => {
    const { user } = renderWithProviders(<FormSection title="Options" summary="Logo, note"><p>Contenu</p></FormSection>)
    expect(screen.getByText("Logo, note")).toBeInTheDocument()
    expect(screen.queryByText("Contenu")).not.toBeInTheDocument()

    await openSection(user, "Options")

    expect(screen.getByRole("button", { expanded: true })).toHaveAccessibleName("Options")
    expect(screen.getByText("Contenu")).toBeInTheDocument()
  })

  it("`forceOpen` montre le contenu sans clic (erreur à corriger)", () => {
    renderWithProviders(<FormSection title="Options" forceOpen><p>Contenu</p></FormSection>)
    expect(screen.getByText("Contenu")).toBeInTheDocument()
  })
})

describe("StepGuide", () => {
  function setup(check = () => true) {
    const onSubmit = vi.fn()
    const onCancel = vi.fn()
    const view = renderWithProviders(
      <StepGuide busy={false} onCancel={onCancel} onSubmit={onSubmit} steps={[
        { id: "a", title: "Quoi ?", content: <p>Champs A</p>, check },
        { id: "b", title: "Quand ?", content: <p>Champs B</p> },
      ]} />,
    )
    return { ...view, onSubmit, onCancel }
  }

  it("une étape à la fois, focus sur le titre de la nouvelle étape, retour possible, envoi à la dernière", async () => {
    const { user, onSubmit, onCancel } = setup()
    expect(screen.getByText("Étape 1 sur 2")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Enregistrer" })).not.toBeInTheDocument()

    await nextStep(user)
    expect(screen.getByRole("heading", { name: "Quand ?" })).toHaveFocus()
    expect(screen.queryByText("Champs A")).not.toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Enregistrer" }))
    expect(onSubmit).toHaveBeenCalledTimes(1)

    await user.click(screen.getByRole("button", { name: "Précédent" }))
    expect(screen.getByText("Champs A")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Annuler" }))
    expect(onCancel).toHaveBeenCalledTimes(1)
  })

  it("étape incomplète : on n'avance pas", async () => {
    const { user } = setup(() => false)
    await nextStep(user)
    expect(screen.getByText("Champs A")).toBeInTheDocument()
  })
})

describe("LearnMore", () => {
  it("la phrase courte décrit la pop-in, l'explication complète s'ouvre et se referme", async () => {
    const { user } = renderWithProviders(
      <Dialog open><DialogContent><DialogTitle>Aide</DialogTitle><LearnMore short="En bref." details="Tout le détail." /></DialogContent></Dialog>,
    )
    expect(screen.getByRole("dialog")).toHaveAccessibleDescription("En bref.")
    expect(screen.queryByText("Tout le détail.")).not.toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "En savoir plus" }))
    expect(screen.getByText("Tout le détail.")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Masquer l'explication" }))
    expect(screen.queryByText("Tout le détail.")).not.toBeInTheDocument()
  })
})
