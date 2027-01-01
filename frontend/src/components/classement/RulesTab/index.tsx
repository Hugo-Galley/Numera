import { useCallback, useEffect, useState } from "react"
import { Plus, RefreshCw } from "lucide-react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { ErrorState } from "@/components/layout/ErrorState"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { deleteCategorizationRulesById, getCategories, getCategorizationRules, postCategorizationRulesApplyAll } from "@/lib/api/classement"
import { logger } from "@/lib/logger"
import { useConfirm } from "@/providers/ConfirmProvider"
import { RuleDialog } from "./RuleDialog"
import { RuleRow } from "./RuleRow"
import type { Rule, RuleCategory } from "./ruleForm"

/** Règles de classement : ce que dit le relevé → le nom affiché et la catégorie. */
export function RulesTab() {
  const { t } = useTranslation("classement")
  const confirm = useConfirm()
  const [rules, setRules] = useState<Rule[]>([])
  const [categories, setCategories] = useState<RuleCategory[]>([])
  const [status, setStatus] = useState<"loading" | "failed" | "ready">("loading")
  const [editing, setEditing] = useState<Rule | "new" | null>(null)

  const load = useCallback(async () => {
    try {
      const [loadedRules, loadedCategories] = await Promise.all([getCategorizationRules(), getCategories()])
      setRules(loadedRules)
      setCategories(loadedCategories)
      setStatus("ready")
    } catch (error) {
      logger.error("Failed to load rules", error)
      setStatus("failed")
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  async function remove(id: number) {
    if (!(await confirm(t("rules.confirmDelete")))) return
    try {
      await deleteCategorizationRulesById(id)
      toast.success(t("shared.regleSupprimee"))
      void load()
    } catch {
      toast.error(t("shared.echecDeLaSuppression"))
    }
  }

  async function applyAll() {
    try {
      const { modified_count } = await postCategorizationRulesApplyAll({})
      toast.success(t("misc.updated", { count: modified_count }))
    } catch {
      toast.error(t("rules.applyError"))
    }
  }

  if (status === "loading") return <div className="p-8 text-center text-slate-500">{t("shared.chargement")}</div>
  if (status === "failed") return <ErrorState message={t("rules.loadError")} onRetry={() => { setStatus("loading"); void load() }} />

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-bold text-slate-900">{t("rules.title")}</h2>
          <p className="mt-1 max-w-prose text-sm text-slate-500">{t("rules.description")}</p>
        </div>
        <div className="grid shrink-0 grid-cols-2 gap-2 sm:flex">
          <Button variant="outline" size="sm" className="h-11 gap-2 sm:h-9" onClick={() => void applyAll()}>
            <RefreshCw className="h-4 w-4" />
            {t("rules.applyAll")}
          </Button>
          <Button size="sm" className="h-11 gap-2 sm:h-9" onClick={() => setEditing("new")}>
            <Plus className="h-4 w-4" />
            {t("rules.new")}
          </Button>
        </div>
      </div>

      <Card className="overflow-hidden border-slate-100 shadow-xs">
        <CardContent className="p-0">
          {rules.length === 0
            ? <p className="p-12 text-center text-slate-500">{t("rules.empty")}</p>
            : (
              <ul className="divide-y">
                {rules.map((rule) => (
                  <RuleRow key={rule.id} rule={rule} category={categories.find((c) => c.id === rule.category_id)}
                    onEdit={() => setEditing(rule)} onDelete={() => void remove(rule.id)} />
                ))}
              </ul>
            )}
        </CardContent>
      </Card>

      {editing && (
        <RuleDialog rule={editing === "new" ? undefined : editing} categories={categories} onSaved={() => void load()} onClose={() => setEditing(null)} />
      )}
    </div>
  )
}
