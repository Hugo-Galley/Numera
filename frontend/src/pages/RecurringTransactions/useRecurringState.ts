import { safeStorage } from "@/lib/storage"
import { useConfirm } from "@/providers/ConfirmProvider"
import { useSearchParams } from "react-router-dom"
import { useState } from "react"
import { Category, Account, RecurringTransaction, Subscription, SubscriptionsData } from "./types"

/** État de la page : données, vue, onglet actif (URL ?tab=) et dialogues. */
export function useRecurringState() {
  const confirm = useConfirm()
  const [recurringTxs, setRecurringTxs] = useState<RecurringTransaction[]>([])
  const [accounts, setAccounts] = useState<Account[]>([])
  const [categories, setCategories] = useState<Category[]>([])
  const [subsData, setSubsData] = useState<SubscriptionsData | null>(null)
  const [suggestions, setSuggestions] = useState<{
    asset_classes: string[],
    sectors: string[],
    geographic_zones: string[]
  }>({ asset_classes: [], sectors: [], geographic_zones: [] })
  const [loading, setLoading] = useState(true)
  /** Chargement en échec : état d'erreur au lieu de listes vides. */
  const [loadFailed, setLoadFailed] = useState(false)
  // Les deux vues se recoupent : on n'en affiche qu'une (réglage mémorisé dans le navigateur)
  const [recurringView, setRecurringView] = useState<"analysis" | "list">(() => {
    try { return safeStorage.getItem("recurring-view") === "list" ? "list" : "analysis" } catch { return "analysis" }
  })
  const changeRecurringView = (view: "analysis" | "list") => {
    setRecurringView(view)
    try { safeStorage.setItem("recurring-view", view) } catch { /* stockage indisponible */ }
  }
  // L'onglet actif vit dans l'URL (?tab=) : les raccourcis (Omnibox, ancienne adresse /calendar)
  // changent d'onglet même quand la page est déjà ouverte
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedTab = searchParams.get("tab")
  const mainTab = recurringView === "list" ? "recurring" : "subscriptions"
  const activeTab = requestedTab === "salary" || requestedTab === "calendar"
    ? requestedTab
    : mainTab
  const setActiveTab = (tab: string) => {
    setSearchParams((params) => {
      params.set("tab", tab)
      return params
    }, { replace: true })
  }
  const [subTab, setSubTab] = useState<"subscriptions" | "investments" | "other">("subscriptions")
  const [flowSub, setFlowSub] = useState<Subscription | null>(null)
  // Dialogs
  const [isFormOpen, setIsFormOpen] = useState(false)
  const [editingTx, setEditingTx] = useState<RecurringTransaction | null>(null)
  /** Vrai après une tentative d'avancer ou d'enregistrer avec un champ manquant. */
  const [showErrors, setShowErrors] = useState(false)
  const [isManualQuantityOpen, setIsManualQuantityOpen] = useState(false)

  return { confirm, recurringTxs, setRecurringTxs, accounts, setAccounts, categories, setCategories, subsData, setSubsData, suggestions, setSuggestions, loading, setLoading, loadFailed, setLoadFailed, recurringView, setRecurringView, changeRecurringView, searchParams, setSearchParams, requestedTab, mainTab, activeTab, setActiveTab, subTab, setSubTab, flowSub, setFlowSub, isFormOpen, setIsFormOpen, editingTx, setEditingTx, showErrors, setShowErrors, isManualQuantityOpen, setIsManualQuantityOpen }
}
