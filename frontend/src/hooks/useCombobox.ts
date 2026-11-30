import type React from "react"
import { useId, useState } from "react"

interface UseComboboxOptions<T> {
  /** Options affichées dans la liste. */
  items: T[]
  /** La liste est-elle affichée ? */
  open: boolean
  onSelect: (item: T) => void
  onClose: () => void
}

/**
 * Motif combobox ARIA (WAI-ARIA 1.2, liste déroulante d'un champ de recherche) : le focus reste
 * dans le champ, l'option active est annoncée par `aria-activedescendant`. Flèches haut / bas
 * (en boucle), Début / Fin, Entrée choisit l'option active, Échap ferme.
 */
export function useCombobox<T>({ items, open, onSelect, onClose }: UseComboboxOptions<T>) {
  const baseId = useId()
  const listboxId = `${baseId}-listbox`
  const [active, setActive] = useState(-1)
  // L'option active se réinitialise quand la liste change (nouvelle recherche, fermeture)
  const [seen, setSeen] = useState({ items, open })
  if (seen.items !== items || seen.open !== open) {
    setSeen({ items, open })
    setActive(-1)
  }
  const expanded = open && items.length > 0
  const optionId = (index: number) => `${baseId}-option-${index}`

  const onKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (!expanded) return
    const last = items.length - 1
    const move = (index: number) => { event.preventDefault(); setActive(index) }
    switch (event.key) {
      case "ArrowDown": return move(active >= last ? 0 : active + 1)
      case "ArrowUp": return move(active <= 0 ? last : active - 1)
      case "Home": return move(0)
      case "End": return move(last)
      case "Enter":
        if (active >= 0) {
          event.preventDefault()
          onSelect(items[active])
        }
        return
      case "Escape":
        event.preventDefault()
        onClose()
        return
    }
  }

  return {
    inputProps: {
      role: "combobox" as const,
      "aria-expanded": expanded,
      "aria-controls": expanded ? listboxId : undefined,
      "aria-autocomplete": "list" as const,
      "aria-activedescendant": expanded && active >= 0 ? optionId(active) : undefined,
      onKeyDown,
    },
    listboxProps: { id: listboxId, role: "listbox" as const },
    optionProps: (index: number) => ({
      id: optionId(index),
      role: "option" as const,
      "aria-selected": index === active,
      onMouseEnter: () => setActive(index),
      onClick: () => onSelect(items[index]),
    }),
    /** Classe de l'option active (même rendu que le survol). */
    isActive: (index: number) => index === active,
  }
}
