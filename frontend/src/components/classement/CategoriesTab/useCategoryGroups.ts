import i18n from "i18next"
import { useCallback, useEffect, useState } from "react"
import { toast } from "sonner"
import { ApiError } from "@/lib/api"
import { deleteCategoryGroupsById, getCategoryGroups, patchCategoryGroupsById, postCategoryGroups } from "@/lib/api/classement"
import type { CategoryGroup } from "./types"

const text = (key: "loadError" | "created" | "saved" | "deleted" | "nameTaken" | "saveError" | "deleteError") => i18n.t(`categoryGroups.${key}`, { ns: "classement" })
const saveError = (error: unknown) => text(error instanceof ApiError && error.status === 409 ? "nameTaken" : "saveError")

/** Groupes du Sankey : chargement et actions. `onChanged` relit les catégories, qui affichent le nom de leur groupe. */
export function useCategoryGroups(onChanged: () => Promise<void>) {
  const [groups, setGroups] = useState<CategoryGroup[]>([])

  const loadGroups = useCallback(async () => {
    try {
      setGroups(await getCategoryGroups())
    } catch {
      toast.error(text("loadError"))
    }
  }, [])

  useEffect(() => { void loadGroups() }, [loadGroups])

  const createGroup = async (name: string, color: string | null = null) => {
    try {
      const group = await postCategoryGroups({ name, color })
      toast.success(text("created"))
      await loadGroups()
      return group.id
    } catch (error) {
      toast.error(saveError(error))
      return null
    }
  }

  const updateGroup = async (id: number, changes: { name?: string; color?: string | null; position?: number }) => {
    try {
      await patchCategoryGroupsById(id, changes)
      if (changes.position === undefined) toast.success(text("saved"))
      await Promise.all([loadGroups(), onChanged()])
      return true
    } catch (error) {
      toast.error(saveError(error))
      return false
    }
  }

  const deleteGroup = async (id: number) => {
    try {
      await deleteCategoryGroupsById(id)
      toast.success(text("deleted"))
      await Promise.all([loadGroups(), onChanged()])
    } catch {
      toast.error(text("deleteError"))
    }
  }

  return { groups, loadGroups, createGroup, updateGroup, deleteGroup }
}
