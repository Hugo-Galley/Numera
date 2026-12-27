import { useState } from "react"
import { useTranslation } from "react-i18next"
import { ArrowDown, ArrowUp, Pencil, Plus, Trash2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { GroupDialog } from "./GroupDialog"
import type { CategoryGroup } from "./types"
import type { CategoriesTabCtx } from "./useCategoriesTab"

/** Gris du Sankey pour un groupe sans couleur (`domain/reports.py::GROUP_COLOR`). */
const DEFAULT_COLOR = "#64748b"

/** Groupes du Sankey : création, renommage, couleur, ordre, suppression. */
export function GroupsSection({ ctx }: { ctx: CategoriesTabCtx }) {
  const { t } = useTranslation("classement")
  const { categories, confirm, createGroup, deleteGroup, groups, updateGroup } = ctx
  const [editing, setEditing] = useState<CategoryGroup | "new" | null>(null)
  const [busy, setBusy] = useState(false)
  const members = (group: CategoryGroup) => categories.filter((cat) => cat.group_id === group.id).length

  const move = async (group: CategoryGroup, position: number) => {
    setBusy(true)
    await updateGroup(group.id, { position })
    setBusy(false)
  }

  const remove = async (group: CategoryGroup) => {
    if (await confirm(t("categoryGroups.confirmDelete", { name: group.name, count: members(group) }))) await deleteGroup(group.id)
  }

  const action = "h-10 w-10 md:h-8 md:w-8 p-0 text-slate-500 hover:text-slate-900"
  return (
    <Card className="border-slate-100 shadow-xs">
      <CardHeader className="flex flex-col gap-3 space-y-0 p-4 sm:flex-row sm:items-start sm:justify-between md:p-6">
        <div className="space-y-1.5">
          <CardTitle className="text-lg">{t("categoryGroups.title")}</CardTitle>
          <CardDescription>{t("categoryGroups.description")}</CardDescription>
          <CardDescription>{t("categoryGroups.roleNote")}</CardDescription>
        </div>
        <Button variant="outline" className="h-11 shrink-0 sm:h-10" onClick={() => setEditing("new")}>
          <Plus className="mr-2 h-4 w-4" /> {t("sankeyGroupSelect.nouveauGroupe")}
        </Button>
      </CardHeader>
      <CardContent className="p-4 pt-0 md:p-6 md:pt-0">
        {groups.length === 0 && <p className="text-sm text-slate-500">{t("categoryGroups.empty")}</p>}
        <ul aria-label={t("categoryGroups.title")} className="divide-y divide-slate-100">
          {groups.map((group, index) => (
            <li key={group.id} className="flex items-center gap-3 py-2">
              <span aria-hidden className="h-4 w-4 shrink-0 rounded-full" style={{ backgroundColor: group.color ?? DEFAULT_COLOR }} />
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold text-slate-900">{group.name}</p>
                <p className="text-xs text-slate-500">{t("categoryGroups.members", { count: members(group) })}</p>
              </div>
              <div className="flex shrink-0">
                <Button variant="ghost" size="sm" className={action} disabled={busy || index === 0} aria-label={t("categoryGroups.moveUp", { name: group.name })} onClick={() => void move(group, index)}>
                  <ArrowUp className="h-4 w-4" />
                </Button>
                <Button variant="ghost" size="sm" className={action} disabled={busy || index === groups.length - 1} aria-label={t("categoryGroups.moveDown", { name: group.name })} onClick={() => void move(group, index + 2)}>
                  <ArrowDown className="h-4 w-4" />
                </Button>
                <Button variant="ghost" size="sm" className={action} aria-label={t("categoryGroups.edit", { name: group.name })} onClick={() => setEditing(group)}>
                  <Pencil className="h-4 w-4" />
                </Button>
                <Button variant="ghost" size="sm" className={`${action} text-rose-500 hover:bg-rose-50 hover:text-rose-600`} aria-label={t("categoryGroups.delete", { name: group.name })} onClick={() => void remove(group)}>
                  <Trash2 className="h-4 w-4" />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      </CardContent>
      {editing && (
        <GroupDialog
          group={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSave={async (name, color) => {
            if (editing !== "new") return updateGroup(editing.id, { name, color })
            return (await createGroup(name, color)) !== null
          }}
        />
      )}
    </Card>
  )
}
