/** Groupe Sankey d'une catégorie : liste fermée des groupes existants + création d'un nouveau groupe. */
import { screen, waitFor } from "@testing-library/react"
import { useState } from "react"
import { renderWithProviders } from "@/test/support/render"
import { SankeyGroupSelect } from "@/components/classement/CategoriesTab/SankeyGroupSelect"

const GROUPS = ["Loisirs", "Vie courante"].map((name, i) => ({ id: i + 1, name, color: null, position: 0 }))

function Harness({ initial = null, onChange, onCreate = async () => null }: { initial?: number | null; onChange: (v: number | null) => void; onCreate?: (name: string) => Promise<number | null> }) {
  const [value, setValue] = useState(initial)
  const [groups, setGroups] = useState(GROUPS)
  return (
    <SankeyGroupSelect
      id="group"
      value={value}
      groups={groups}
      onChange={(v) => { setValue(v); onChange(v) }}
      onCreate={async (name) => {
        const id = await onCreate(name)
        if (id !== null) setGroups([...groups, { id, name, color: null, position: 0 }])
        return id
      }}
    />
  )
}

describe("SankeyGroupSelect", () => {
  it("propose uniquement les groupes existants, « Aucun groupe » et « Nouveau groupe »", async () => {
    const { user } = renderWithProviders(<Harness onChange={() => {}} />)
    await user.click(screen.getByRole("combobox"))
    const options = screen.getAllByRole("option").map((o) => o.textContent?.trim())
    expect(options).toEqual(["Aucun groupe", "Loisirs", "Vie courante", "Nouveau groupe"])
  })

  it("choisir un groupe existant puis revenir à aucun groupe", async () => {
    const onChange = vi.fn()
    const { user } = renderWithProviders(<Harness onChange={onChange} />)
    await user.click(screen.getByRole("combobox"))
    await user.click(screen.getByRole("option", { name: "Loisirs" }))
    expect(onChange).toHaveBeenLastCalledWith(1)
    expect(screen.getByRole("combobox")).toHaveTextContent("Loisirs")

    await user.click(screen.getByRole("combobox"))
    await user.click(screen.getByRole("option", { name: "Aucun groupe" }))
    expect(onChange).toHaveBeenLastCalledWith(null)
  })

  it("« Nouveau groupe » crée un groupe qui devient sélectionné", async () => {
    const onChange = vi.fn()
    const onCreate = vi.fn(async () => 9)
    const { user } = renderWithProviders(<Harness onChange={onChange} onCreate={onCreate} />)
    await user.click(screen.getByRole("combobox"))
    await user.click(screen.getByRole("option", { name: "Nouveau groupe" }))
    await user.type(screen.getByRole("textbox", { name: "Nom du nouveau groupe" }), "  Voyages {Enter}")

    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith(9))
    expect(onCreate).toHaveBeenCalledWith("Voyages")
    expect(screen.getByRole("combobox")).toHaveTextContent("Voyages")
  })

  it("un nouveau groupe qui existe déjà à la casse près réutilise l'existant", async () => {
    const onChange = vi.fn()
    const onCreate = vi.fn(async () => 9)
    const { user } = renderWithProviders(<Harness onChange={onChange} onCreate={onCreate} />)
    await user.click(screen.getByRole("combobox"))
    await user.click(screen.getByRole("option", { name: "Nouveau groupe" }))
    await user.type(screen.getByRole("textbox", { name: "Nom du nouveau groupe" }), "loisirs")
    await user.click(screen.getByRole("button", { name: "Valider le groupe" }))

    await waitFor(() => expect(onChange).toHaveBeenLastCalledWith(1))
    expect(onCreate).not.toHaveBeenCalled()
  })

  it("création refusée : la saisie reste affichée pour être corrigée", async () => {
    const onChange = vi.fn()
    const { user } = renderWithProviders(<Harness onChange={onChange} />)
    await user.click(screen.getByRole("combobox"))
    await user.click(screen.getByRole("option", { name: "Nouveau groupe" }))
    await user.type(screen.getByRole("textbox", { name: "Nom du nouveau groupe" }), "Voyages{Enter}")

    expect(screen.getByRole("textbox", { name: "Nom du nouveau groupe" })).toHaveValue("Voyages")
    expect(onChange).not.toHaveBeenCalled()
  })

  it("annuler la création garde la valeur précédente", async () => {
    const onChange = vi.fn()
    const { user } = renderWithProviders(<Harness initial={1} onChange={onChange} />)
    await user.click(screen.getByRole("combobox"))
    await user.click(screen.getByRole("option", { name: "Nouveau groupe" }))
    await user.type(screen.getByRole("textbox", { name: "Nom du nouveau groupe" }), "Brouillon")
    await user.click(screen.getByRole("button", { name: "Annuler" }))

    expect(onChange).not.toHaveBeenCalled()
    expect(screen.getByRole("combobox")).toHaveTextContent("Loisirs")
  })
})
