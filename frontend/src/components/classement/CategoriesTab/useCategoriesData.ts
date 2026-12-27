import i18n from "i18next"
import { toast } from "sonner"
import { useConfirm } from "@/providers/ConfirmProvider"
import { useEffect, useState } from "react"
import { useSubmit } from "@/hooks/useSubmit"
import { resetApiCache } from "@/lib/apiCache"
import type { Category, CategoryRole } from "./types"
import { useCategoryGroups } from "./useCategoryGroups"
import { deleteCategoriesById, getCategories, patchCategoriesById, postCategories } from "@/lib/api/classement"

/** Chargement des catégories, création, modification, archivage et suppression. */
export function useCategoriesData() {
  const confirm = useConfirm()
  const [categories, setCategories] = useState<Category[]>([])
  const [loading, setLoading] = useState(true)
  const [loadFailed, setLoadFailed] = useState(false)

  // -- New Category Form --
  const [newOpen, setNewOpen] = useState(false)
  const [newCatName, setNewCatName] = useState("")
  const [newCatType, setNewCatType] = useState<"depense" | "revenu" | "neutre">("depense")
  const [newCatIcon, setNewCatIcon] = useState("Tag")
  const [newCatColor, setNewCatColor] = useState("#64748b")
  const [newCatGroup, setNewCatGroup] = useState<number | null>(null)
  // `undefined` : jamais touché, le backend suggère alors le rôle d'après le nom
  const [newCatRole, setNewCatRole] = useState<CategoryRole | null | undefined>(undefined)
  const [newMonthlyLimit, setNewMonthlyLimit] = useState("")
  const [newAnnualLimit, setNewAnnualLimit] = useState("")

  // -- Edit Category Form --
  const [editOpen, setEditOpen] = useState(false)
  const [editingCat, setEditingCat] = useState<Category | null>(null)
  const [editCatName, setEditCatName] = useState("")
  const [editCatType, setEditCatType] = useState<"depense" | "revenu" | "neutre">("depense")
  const [editCatIcon, setEditCatIcon] = useState("Tag")
  const [editCatColor, setEditCatColor] = useState("#64748b")
  const [editCatGroup, setEditCatGroup] = useState<number | null>(null)
  const [editCatRole, setEditCatRole] = useState<CategoryRole | null>(null)
  const [editMonthlyLimit, setEditMonthlyLimit] = useState("")
  const [editAnnualLimit, setEditAnnualLimit] = useState("")

  const loadCategories = async () => {
    try {
      const data = await getCategories<Category[]>()
      setCategories(data)
      setLoadFailed(false)
    } catch {
      setLoadFailed(true)
    } finally {
      setLoading(false)
    }
  }

  // Renommer ou supprimer un groupe change le nom affiché sur ses catégories
  const groupsData = useCategoryGroups(loadCategories)

  /** « Réessayer » : relit sans resservir la réponse en cache. */
  const retryLoad = () => {
    resetApiCache()
    setLoading(true)
    void loadCategories()
    void groupsData.loadGroups()
  }

  useEffect(() => {
    loadCategories()
  }, [])

  const [handleAddCategory, handleAddCategoryBusy] = useSubmit(async () => {
    if (!newCatName) return
    try {
      await postCategories({
        name: newCatName,
        type: newCatType,
        icon: newCatIcon,
        color: newCatColor,
        group_id: newCatGroup,
        ...(newCatRole !== undefined && { role: newCatRole }),
        monthly_limit: newMonthlyLimit ? parseFloat(newMonthlyLimit) : null,
        annual_limit: newAnnualLimit ? parseFloat(newAnnualLimit) : null,
      })
      toast.success(i18n.t("useCategoriesData.categorieAjoutee", { ns: "classement" }))
      setNewCatName("")
      setNewCatType("depense")
      setNewCatIcon("Tag")
      setNewCatColor("#64748b")
      setNewCatGroup(null)
      setNewCatRole(undefined)
      setNewMonthlyLimit("")
      setNewAnnualLimit("")
      setNewOpen(false)
      loadCategories()
    } catch {
      toast.error(i18n.t("useCategoriesData.erreurLorsDeLAjout", { ns: "classement" }))
    }
  })

  const handleEditClick = (cat: Category) => {
    setEditingCat(cat)
    setEditCatName(cat.name)
    setEditCatType(cat.type)
    setEditCatIcon(cat.icon || "Tag")
    setEditCatColor(cat.color || "#64748b")
    setEditCatGroup(cat.group_id ?? null)
    setEditCatRole(cat.role ?? null)
    setEditMonthlyLimit(cat.monthly_limit != null ? String(cat.monthly_limit) : "")
    setEditAnnualLimit(cat.annual_limit != null ? String(cat.annual_limit) : "")
    setEditOpen(true)
  }

  const [handleUpdateCategory, handleUpdateCategoryBusy] = useSubmit(async () => {
    if (!editingCat || !editCatName) return
    try {
      await patchCategoriesById(editingCat.id, {
        name: editCatName,
        type: editCatType,
        icon: editCatIcon,
        color: editCatColor,
        group_id: editCatGroup,
        role: editCatRole,
        monthly_limit: editMonthlyLimit ? parseFloat(editMonthlyLimit) : null,
        annual_limit: editAnnualLimit ? parseFloat(editAnnualLimit) : null,
      })
      toast.success(i18n.t("useCategoriesData.categorieMiseAJour", { ns: "classement" }))
      setEditOpen(false)
      loadCategories()
    } catch {
      toast.error(i18n.t("useCategoriesData.erreurLorsDeLaMise", { ns: "classement" }))
    }
  })

  const [showArchivedCats, setShowArchivedCats] = useState(false)

  const handleToggleArchiveCategory = async (cat: Category) => {
    try {
      await patchCategoriesById(cat.id, { archived: !cat.archived })
      toast.success(cat.archived ? i18n.t("useCategoriesData.categorieReactivee", { ns: "classement" }) : i18n.t("useCategoriesData.categorieArchiveeMasqueeDesSelecteurs", { ns: "classement" }))
      loadCategories()
    } catch {
      toast.error(i18n.t("useCategoriesData.erreurLorsDeLArchivage", { ns: "classement" }))
    }
  }

  const handleDeleteCategory = async (categoryId: number) => {
    if (!(await confirm(i18n.t("useCategoriesData.supprimerCetteCategorieLesTransactions", { ns: "classement" })))) return
    try {
      await deleteCategoriesById(categoryId)
      toast.success(i18n.t("useCategoriesData.categorieSupprimee", { ns: "classement" }))
      loadCategories()
    } catch {
      toast.error(i18n.t("useCategoriesData.erreurLorsDeLaSuppression", { ns: "classement" }))
    }
  }

  return { confirm, categories, ...groupsData, setCategories, loading, setLoading, loadFailed, retryLoad, newOpen, setNewOpen, newCatName, setNewCatName, newCatType, setNewCatType, newCatIcon, setNewCatIcon, newCatColor, setNewCatColor, newCatGroup, setNewCatGroup, newCatRole, setNewCatRole, newMonthlyLimit, setNewMonthlyLimit, newAnnualLimit, setNewAnnualLimit, editOpen, setEditOpen, editingCat, setEditingCat, editCatName, setEditCatName, editCatType, setEditCatType, editCatIcon, setEditCatIcon, editCatColor, setEditCatColor, editCatGroup, setEditCatGroup, editCatRole, setEditCatRole, editMonthlyLimit, setEditMonthlyLimit, editAnnualLimit, setEditAnnualLimit, loadCategories, handleAddCategory, handleAddCategoryBusy, handleEditClick, handleUpdateCategory, handleUpdateCategoryBusy, showArchivedCats, setShowArchivedCats, handleToggleArchiveCategory, handleDeleteCategory }
}
