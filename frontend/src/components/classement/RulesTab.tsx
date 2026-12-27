import type { ApiResponse } from "@/lib/api/types"
import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { useEffect, useState } from "react"
import { ErrorState } from "@/components/layout/ErrorState"
import {
  Plus,
  Trash2,
  AlertCircle,
  RefreshCw,
  Filter,
  ArrowRight
} from "lucide-react"
import { Card, CardContent } from "@/components/ui/card"
import { FormSection } from "@/components/forms/FormSection"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { toast } from "sonner"
import { useConfirm } from "@/providers/ConfirmProvider"
import { deleteCategorizationRulesById, getCategories, getCategorizationRules, postCategorizationRules, postCategorizationRulesApplyAll } from "@/lib/api/classement"
import { logger } from "@/lib/logger"
import { RuleDirectionSelect, type RuleDirection } from "./RuleDirectionSelect"

const EMPTY_RULE: { pattern: string; direction: RuleDirection; category_id: string; merchant_name: string; transaction_type: string; priority: number } = {
  pattern: "",
  direction: null,
  category_id: "",
  merchant_name: "",
  transaction_type: "none", // "none" = ne change pas le type de la transaction
  priority: 0
}

export function RulesTab() {
  const { t } = useTranslation("classement")
  const { t: tc } = useTranslation("common")
  const confirm = useConfirm()
  const [rules, setRules] = useState<ApiResponse<"/categorization-rules/", "get">>([])
  const [categories, setCategories] = useState<ApiResponse<"/categories", "get">>([])
  const [loading, setLoading] = useState(true)
  const [loadFailed, setLoadFailed] = useState(false)
  const [isAddOpen, setIsAddOpen] = useState(false)
  
  const [newRule, setNewRule] = useState(EMPTY_RULE)

  useEffect(() => {
    loadData()
  }, [])

  async function loadData() {
    try {
      const [r, cats] = await Promise.all([
        getCategorizationRules(),
        getCategories("?include_archived=false")
      ])
      setRules(r)
      setCategories(cats)
      setLoadFailed(false)
    } catch (error) {
      logger.error("Failed to load rules", error)
      setLoadFailed(true)
    } finally {
      setLoading(false)
    }
  }

  async function handleCreate() {
    if (!newRule.pattern) return
    try {
      await postCategorizationRules({
        ...newRule,
        category_id: newRule.category_id ? parseInt(newRule.category_id) : null,
        transaction_type: newRule.transaction_type === "none" ? null : newRule.transaction_type,
      })
      toast.success(t("rulesTab.regleCreeeAvecSucces"))
      setIsAddOpen(false)
      setNewRule(EMPTY_RULE)
      loadData()
    } catch {
      toast.error(t("rulesTab.echecDeLaCreation"))
    }
  }

  async function handleDelete(id: number) {
    if (!(await confirm(t("rulesTab.supprimerCetteRegle")))) return
    try {
      await deleteCategorizationRulesById(id)
      toast.success(t("rulesTab.regleSupprimee"))
      loadData()
    } catch {
      toast.error(t("rulesTab.echecDeLaSuppression"))
    }
  }

  async function handleApplyAll() {
    try {
      const res = await postCategorizationRulesApplyAll({})
      toast.success(i18n.t("misc.updated", { ns: "classement", count: res.modified_count }))
    } catch {
      toast.error(t("rulesTab.echecDeLApplicationDes"))
    }
  }

  if (loading) return <div className="p-8 text-center text-slate-500">{t("rulesTab.chargement")}</div>
  if (loadFailed) return <ErrorState message={t("rulesTab.impossibleDeChargerLesRegles")} onRetry={() => { setLoading(true); loadData() }} />

  const options = [
    newRule.merchant_name,
    newRule.transaction_type === "Sortie" && t("rulesTab.forcerEnSortie"),
    newRule.transaction_type === "Entree" && t("rulesTab.forcerEnEntree"),
    newRule.priority !== 0 && `${t("rulesTab.priorite")} ${newRule.priority}`,
  ].filter(Boolean).join(" · ")

  return (
    <div className="space-y-6 [&_input]:text-base md:[&_input]:text-sm">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="text-lg font-bold text-slate-900">{t("rulesTab.reglesDAutoCategorisation")}</h3>
          <p className="text-sm text-slate-500 mt-1">{t("rulesTab.definissezDesReglesPourAutomatiser")}</p>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:flex">
           <Button variant="outline" size="sm" className="h-11 gap-2 sm:h-9" onClick={handleApplyAll}>
             <RefreshCw className="h-4 w-4" />
             {t("rulesTab.appliquerALExistant")}
           </Button>
           <Dialog open={isAddOpen} onOpenChange={setIsAddOpen}>
             <DialogTrigger asChild>
               <Button size="sm" className="h-11 w-full gap-2 sm:h-9 sm:w-auto">
                 <Plus className="h-4 w-4" />
                 {t("rulesTab.nouvelleRegle")}
               </Button>
             </DialogTrigger>
             <DialogContent className="[&_input]:text-base md:[&_input]:text-sm sm:max-w-[425px]">
               <DialogHeader>
                 <DialogTitle>{t("rulesTab.ajouterUneRegle")}</DialogTitle>
                 <DialogDescription>
                   {t("rulesTab.lesTransactionsDontLeMarchand")}
                 </DialogDescription>
               </DialogHeader>
               <div className="grid gap-4 py-4">
                 <div className="space-y-2">
                   <label className="text-sm font-bold">{t("rulesTab.motClePattern")}</label>
                   <Input aria-label={t("rulesTab.exUberNetflixCarrefour")} 
                     placeholder={t("rulesTab.exUberNetflixCarrefour")} 
                     value={newRule.pattern}
                     onChange={e => setNewRule({...newRule, pattern: e.target.value})}
                   />
                 </div>
                 <RuleDirectionSelect value={newRule.direction} onChange={direction => setNewRule({...newRule, direction})} />
                 <div className="space-y-2">
                   <label className="text-sm font-bold">{t("rulesTab.categorieCible")}</label>
                   <Select 
                     value={newRule.category_id} 
                     onValueChange={v => setNewRule({...newRule, category_id: v})}
                   >
                     <SelectTrigger aria-label={t("rulesTab.choisirUneCategorie")}>
                       <SelectValue placeholder={t("rulesTab.choisirUneCategorie")} />
                     </SelectTrigger>
                     <SelectContent>
                       {categories.map(c => (
                         <SelectItem key={c.id} value={String(c.id)}>{c.name}</SelectItem>
                       ))}
                     </SelectContent>
                   </Select>
                 </div>
                 <FormSection title={tc("disclosure.options")} summary={options || t("rulesTab.optionsHint")}>
                   <div className="space-y-2">
                     <label className="text-sm font-bold">{t("rulesTab.renommerLeMarchandOptionnel")}</label>
                     <Input aria-label={t("rulesTab.nomPropreDuMarchand")} 
                       placeholder={t("rulesTab.nomPropreDuMarchand")} 
                       value={newRule.merchant_name}
                       onChange={e => setNewRule({...newRule, merchant_name: e.target.value})}
                     />
                   </div>
                   <div className="grid grid-cols-2 gap-4">
                      <div className="space-y-2">
                        <label className="text-sm font-bold">{t("rulesTab.type")}</label>
                        <Select 
                          value={newRule.transaction_type} 
                          onValueChange={v => setNewRule({...newRule, transaction_type: v})}
                        >
                          <SelectTrigger aria-label={t("rulesTab.type")}>
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="none">{t("rulesTab.aucunChangement")}</SelectItem>
                            <SelectItem value="Sortie">{t("rulesTab.forcerEnSortie")}</SelectItem>
                            <SelectItem value="Entree">{t("rulesTab.forcerEnEntree")}</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>
                      <div className="space-y-2">
                        <label className="text-sm font-bold">{t("rulesTab.priorite")}</label>
                        <Input aria-label={t("rulesTab.priorite")} 
                          type="number" inputMode="decimal" 
                          value={newRule.priority}
                          onChange={e => setNewRule({...newRule, priority: parseInt(e.target.value) || 0})}
                        />
                      </div>
                   </div>
                 </FormSection>
               </div>
               <DialogFooter className="gap-2 sm:gap-0">
                 <Button variant="outline" className="h-11 sm:h-10" onClick={() => setIsAddOpen(false)}>{t("rulesTab.annuler")}</Button>
                 <Button className="h-11 sm:h-10" onClick={handleCreate}>{t("rulesTab.creerLaRegle")}</Button>
               </DialogFooter>
             </DialogContent>
           </Dialog>
        </div>
      </div>

      <Card className="shadow-xs border-slate-100 overflow-hidden">
        <CardContent className="p-0">
          <div className="divide-y">
            {rules.map((rule) => {
              const category = categories.find(c => c.id === rule.category_id)
              return (
                <div key={rule.id} className="p-4 flex items-center justify-between gap-2 hover:bg-slate-50 transition-colors">
                  <div className="flex min-w-0 items-center gap-3 sm:gap-4">
                    <div className="h-10 w-10 shrink-0 bg-slate-100 rounded-xl flex items-center justify-center text-slate-500 shadow-xs">
                      <Filter className="h-5 w-5" />
                    </div>
                    <div className="min-w-0">
                      <p className="font-bold text-slate-900 flex min-w-0 items-center gap-2">
                        <span className="truncate">{rule.pattern}</span>
                        <ArrowRight className="h-3 w-3 shrink-0 text-slate-400" />
                        <span className="truncate">{rule.merchant_name || rule.pattern}</span>
                      </p>
                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 mt-0.5">
                        <Badge variant="outline" className="text-[11px] px-1.5 py-0 h-4 border-slate-200 text-slate-600">
                          {t(`ruleDirection.${rule.direction ?? "both"}`)}
                        </Badge>
                        {category && (
                          <Badge variant="outline" className="text-[11px] px-1.5 py-0 h-4 border-slate-200">
                             <div className="h-1.5 w-1.5 rounded-full mr-1.5" style={{ backgroundColor: category.color ?? undefined }} />
                             {category.name}
                          </Badge>
                        )}
                        {rule.transaction_type && (
                          <Badge variant="outline" className="text-[11px] px-1.5 py-0 h-4 border-amber-200 text-amber-700">
                            Type → {rule.transaction_type === "Entree" ? t("rulesTab.entree") : rule.transaction_type}
                          </Badge>
                        )}
                        <span className="text-[11px] text-slate-400 font-medium uppercase tracking-wider">{i18n.t("misc.priority", { ns: "classement", value: rule.priority })}</span>
                      </div>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Button aria-label={t("rulesTab.supprimer")} variant="ghost" size="sm" className="h-10 w-10 md:h-8 md:w-8 p-0 text-slate-400 hover:text-red-600 hover:bg-red-50" onClick={() => handleDelete(rule.id)}>
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              )
            })}
            {rules.length === 0 && (
              <div className="p-12 text-center text-slate-400 italic bg-slate-50/50">
                {t("rulesTab.aucuneRegleDefinieAutomatisezVotre")}
              </div>
            )}
          </div>
        </CardContent>
      </Card>
      
      <div className="p-4 bg-amber-50 rounded-xl border border-amber-100 flex gap-3">
         <AlertCircle className="h-5 w-5 text-amber-600 shrink-0" />
         <p className="text-xs text-amber-800 leading-relaxed">
           {t("rulesTab.lesReglesSontAppliqueesDans")} <strong>{t("rulesTab.priorite2")}</strong> {t("rulesTab.decroissanteLaPremiereRegleQui")}
         </p>
      </div>
    </div>
  )
}
