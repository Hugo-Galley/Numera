import type React from "react"

/** Anneau de focus clavier commun aux éléments rendus cliquables par `pressableProps`. */
export const FOCUS_RING = "outline-none focus-visible:ring-2 focus-visible:ring-slate-400 focus-visible:ring-offset-2"

/**
 * Rend un bloc cliquable (ligne de liste, case de calendrier) utilisable au clavier quand un vrai
 * `<button>` ne convient pas (contenu en blocs) : rôle bouton, tabulation, Entrée et Espace.
 * Une touche pressée sur un contrôle imbriqué (bouton, champ) n'active pas le bloc.
 */
export function pressableProps(onActivate: () => void) {
  return {
    role: "button" as const,
    tabIndex: 0,
    onClick: onActivate,
    onKeyDown: (event: React.KeyboardEvent<HTMLElement>) => {
      if (event.target !== event.currentTarget) return
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault()
        onActivate()
      }
    },
  }
}
