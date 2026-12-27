import { useState } from "react"
import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { useSubmit } from "@/hooks/useSubmit"
import { COLOR_OPTIONS, type CategoryGroup } from "./types"

interface Props {
  /** `null` : création. */
  group: CategoryGroup | null
  onClose: () => void
  /** Rend `true` si l'enregistrement a réussi : le dialogue se ferme. */
  onSave: (name: string, color: string | null) => Promise<boolean>
}

/** Nom et couleur d'un groupe du Sankey. */
export function GroupDialog({ group, onClose, onSave }: Props) {
  const { t } = useTranslation("classement")
  const [name, setName] = useState(group?.name ?? "")
  const [color, setColor] = useState(group?.color ?? null)
  const [save, saving] = useSubmit(async () => {
    if (name.trim() && (await onSave(name.trim(), color))) onClose()
  })
  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose() }}>
      <DialogContent className="[&_input]:text-base md:[&_input]:text-sm sm:max-w-[420px]">
        <DialogHeader>
          <DialogTitle className="text-xl font-bold">{group ? t("categoryGroups.editTitle") : t("sankeyGroupSelect.nouveauGroupe")}</DialogTitle>
          <DialogDescription>{t("categoryGroups.dialogHelp")}</DialogDescription>
        </DialogHeader>
        <form id="group-form" className="grid gap-5 py-2" onSubmit={(e) => { e.preventDefault(); void save() }}>
          <div className="grid gap-2">
            <Label htmlFor="group-name">{t("newCategoryDialog.nom")}</Label>
            <Input id="group-name" maxLength={32} placeholder={t("sankeyGroupSelect.exVieCouranteLoisirs")} value={name} onChange={(e) => setName(e.target.value)} />
          </div>
          <fieldset className="grid gap-2">
            <legend className="mb-2 text-sm font-medium">{t("newCategoryDialog.couleur")}</legend>
            <div className="flex flex-wrap gap-2">
              {COLOR_OPTIONS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  aria-label={option.name}
                  aria-pressed={color === option.value}
                  onClick={() => setColor(color === option.value ? null : option.value)}
                  className={`h-10 w-10 rounded-full border-4 transition-all sm:h-8 sm:w-8 ${color === option.value ? "scale-110 border-slate-300" : "border-transparent hover:scale-105"}`}
                  style={{ backgroundColor: option.value }}
                />
              ))}
            </div>
          </fieldset>
        </form>
        <DialogFooter className="gap-2 sm:gap-0">
          <Button variant="ghost" className="h-11 sm:h-10" onClick={onClose}>{t("newCategoryDialog.annuler")}</Button>
          <Button type="submit" form="group-form" disabled={saving || !name.trim()} className="h-11 sm:h-10">{t("categoryGroups.save")}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
