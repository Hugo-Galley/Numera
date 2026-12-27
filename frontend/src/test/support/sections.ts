import { screen, within } from "@testing-library/react"
import type { UserEvent } from "@testing-library/user-event"

/** Déplie une section d'une pop-in (`FormSection`, « Saisir le ticker… ») d'après le début de son titre. */
export async function openSection(user: UserEvent, title: string, container: HTMLElement = document.body) {
  const button = within(container)
    .getAllByRole("button", { expanded: false })
    .find((b) => b.textContent?.startsWith(title))
  if (!button) throw new Error(`Section repliée introuvable : ${title}`)
  await user.click(button)
}

/** Étape suivante d'une création guidée (`StepGuide`). */
export const nextStep = (user: UserEvent) => user.click(screen.getByRole("button", { name: "Suivant" }))
