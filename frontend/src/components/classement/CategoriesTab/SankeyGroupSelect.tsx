import { useTranslation } from "react-i18next"
import { useState } from "react"
import { Check, Plus, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectSeparator, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useSubmit } from "@/hooks/useSubmit"
import type { CategoryGroup } from "./types"

const NONE = "__none__"
const NEW = "__new__"

interface Props {
  id: string
  value: number | null
  onChange: (value: number | null) => void
  groups: CategoryGroup[]
  /** Crée le groupe et rend son id, `null` si l'enregistrement échoue. */
  onCreate: (name: string) => Promise<number | null>
}

/** Liste fermée des groupes Sankey, avec « Nouveau groupe » en bas pour en créer un. */
export function SankeyGroupSelect({ id, value, onChange, groups, onCreate }: Props) {
  const { t } = useTranslation("classement")
  const [creating, setCreating] = useState(false)
  const [draft, setDraft] = useState("")

  const [confirm, confirmBusy] = useSubmit(async () => {
    const name = draft.trim()
    if (name) {
      // Réutilise le groupe existant plutôt que de créer « loisirs » à côté de « Loisirs »
      const existing = groups.find((g) => g.name.toLocaleLowerCase() === name.toLocaleLowerCase())
      const groupId = existing ? existing.id : await onCreate(name)
      if (groupId === null) return
      onChange(groupId)
    }
    setCreating(false)
    setDraft("")
  })

  if (creating) {
    return (
      <div className="flex gap-2">
        <Input
          id={id}
          autoFocus
          aria-label={t("sankeyGroupSelect.nomDuNouveauGroupe")}
          placeholder={t("sankeyGroupSelect.exVieCouranteLoisirs")}
          maxLength={32}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") { e.preventDefault(); void confirm() }
            if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setCreating(false); setDraft("") }
          }}
          className="bg-slate-50 border-slate-200"
        />
        <Button type="button" size="icon" variant="outline" aria-label={t("sankeyGroupSelect.validerLeGroupe")} disabled={confirmBusy} onClick={() => void confirm()}>
          <Check className="h-4 w-4" />
        </Button>
        <Button type="button" size="icon" variant="ghost" aria-label={t("sankeyGroupSelect.annuler")} onClick={() => { setCreating(false); setDraft("") }}>
          <X className="h-4 w-4" />
        </Button>
      </div>
    )
  }

  return (
    <Select
      value={value === null ? NONE : String(value)}
      onValueChange={(v) => {
        if (v === NEW) setCreating(true)
        else onChange(v === NONE ? null : Number(v))
      }}
    >
      <SelectTrigger id={id} className="bg-slate-50 border-slate-200">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={NONE}>{t("sankeyGroupSelect.aucunGroupe")}</SelectItem>
        {groups.map((g) => (
          <SelectItem key={g.id} value={String(g.id)}>{g.name}</SelectItem>
        ))}
        <SelectSeparator />
        <SelectItem value={NEW}>
          <span className="flex items-center gap-2 text-slate-500"><Plus className="h-4 w-4" /> {t("sankeyGroupSelect.nouveauGroupe")}</span>
        </SelectItem>
      </SelectContent>
    </Select>
  )
}
