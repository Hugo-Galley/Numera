import i18n from "i18next"
import { toast } from "sonner"
import { useEffect, useState } from "react"
import { Account, Category, ImportFlowProps, ImportProfile, ImportResult, PreviewData } from "./types"
import { getAccounts } from "@/lib/api/accounts"
import { getCategories } from "@/lib/api/classement"
import { getImportProfiles, uploadImportCommit, uploadImportPreview } from "@/lib/api/transactions"
import { errorMessage } from "@/lib/utils"

/** Comptes et catégories, fichier choisi, aperçu, correspondance des catégories et import. */
export function useImportState(p: { accountId: ImportFlowProps["accountId"]; onImported: ImportFlowProps["onImported"] }) {
  const { accountId, onImported } = p
  const [accounts, setAccounts] = useState<Account[]>([])
  const [categories, setCategories] = useState<Category[]>([])
  const [selectedAccountId, setSelectedAccountId] = useState<string>(accountId ? String(accountId) : "")
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<PreviewData | null>(null)
  const [loading, setLoading] = useState(false)
  const [importing, setImporting] = useState(false)
  const [createMissingCategories, setCreateMissingCategories] = useState(true)
  const [categoryMapping, setCategoryMapping] = useState<Record<string, string | number>>({})
  const [result, setResult] = useState<ImportResult | null>(null)
  const [profiles, setProfiles] = useState<ImportProfile[]>([])
  /** « auto » (détection), « none » (format Numbers) ou l'id d'un profil de banque. */
  const [profile, setProfile] = useState<string>("auto")

  const loadInitialData = async () => {
    try {
      const [accs, cats, profs] = await Promise.all([
        getAccounts<Account[]>(),
        getCategories<Category[]>("?include_archived=false"),
        getImportProfiles(),
      ])

      if (accs && Array.isArray(accs)) {
        setAccounts(accs.filter((account) => account.active))
      }
      if (cats && Array.isArray(cats)) {
        setCategories(cats)
      }
      setProfiles(profs)
    } catch {
      toast.error(i18n.t("loadError", { ns: "import" }))
    }
  }

  useEffect(() => {
    loadInitialData()
  }, [])

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFile = e.target.files?.[0]
    e.target.value = "" // permet de re-sélectionner le même fichier après correction
    if (!selectedFile) return
    setFile(selectedFile)
    setPreview(null)
    setResult(null)
    setCategoryMapping({})
  }

  // Aperçu (aucune écriture) : relancé quand le fichier, le compte (doublons) ou le profil change.
  useEffect(() => {
    if (!file) return
    let cancelled = false
    const formData = new FormData()
    formData.append("file", file)
    if (selectedAccountId) formData.append("account_id", selectedAccountId)
    formData.append("profile", profile)
    setLoading(true)
    uploadImportPreview(formData)
      .then((data) => {
        if (cancelled) return
        setPreview(data)
        // Par défaut, une catégorie inconnue est créée ; un choix déjà fait est conservé
        setCategoryMapping((prev) => Object.fromEntries(data.unknown_categories.map((cat: string) => [cat, prev[cat] ?? "CREATE"])))
      })
      .catch((error) => {
        if (!cancelled) toast.error(errorMessage(error, i18n.t("analyzeError", { ns: "import" })))
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [file, selectedAccountId, profile])

  const handleImport = async () => {
    if (!file || !selectedAccountId) return

    const formData = new FormData()
    formData.append("file", file)
    formData.append("account_id", selectedAccountId)
    formData.append("create_missing_categories", String(createMissingCategories))
    formData.append("category_mapping", JSON.stringify(categoryMapping))
    formData.append("profile", profile)

    setImporting(true)
    try {
      const data = await uploadImportCommit(formData)
      setResult(data)
      toast.success(i18n.t("done", { ns: "import" }))
      if (data.imported > 0) onImported?.()
    } catch (error) {
      toast.error(errorMessage(error, i18n.t("importError", { ns: "import" })))
    } finally {
      setImporting(false)
    }
  }

  const handleMappingChange = (csvCat: string, value: string) => {
    setCategoryMapping(prev => ({
      ...prev,
      [csvCat]: value === "CREATE" ? "CREATE" : Number(value)
    }))
  }

  return { accounts, setAccounts, categories, setCategories, selectedAccountId, setSelectedAccountId, file, setFile, preview, setPreview, loading, setLoading, importing, setImporting, createMissingCategories, setCreateMissingCategories, categoryMapping, setCategoryMapping, result, setResult, profiles, profile, setProfile, loadInitialData, handleFileChange, handleImport, handleMappingChange }
}
