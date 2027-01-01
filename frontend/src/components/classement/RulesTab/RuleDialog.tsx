import { useState, type FormEvent } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { patchCategorizationRulesById, postCategorizationRules, postCategorizationRulesByIdApply } from "@/lib/api/classement"
import { PatternsField } from "./PatternsField"
import { RuleOptions } from "./RuleOptions"
import { RuleTarget } from "./RuleTarget"
import { bodyOf, EMPTY_RULE, formOf, type Rule, type RuleCategory, type RuleForm } from "./ruleForm"

interface Props {
  /** Règle à modifier ; absente : création, préremplie par `initial`. */
  rule?: Rule
  initial?: Partial<RuleForm>
  /** Applique la règle aux anciennes opérations dès l'enregistrement, sans le proposer. */
  applyOnSave?: boolean
  categories: RuleCategory[]
  onSaved: () => void
  onClose: () => void
}

/** Création et modification d'une règle de classement (Classement et Centre d'actions). */
export function RuleDialog({ rule, initial, applyOnSave = false, categories, onSaved, onClose }: Props) {
  const { t } = useTranslation("classement")
  const [form, setForm] = useState<RuleForm>(() => (rule ? formOf(rule) : { ...EMPTY_RULE, ...initial }))
  const [missing, setMissing] = useState(false)
  const [saving, setSaving] = useState(false)
  const change = (part: Partial<RuleForm>) => {
    setForm((current) => ({ ...current, ...part }))
    setMissing(false)
  }

  async function apply(id: number) {
    try {
      const { modified_count } = await postCategorizationRulesByIdApply(id)
      toast.success(t("misc.updated", { count: modified_count }))
      onSaved()
    } catch {
      toast.error(t("rules.applyError"))
    }
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    const body = bodyOf(form)
    if (body.patterns.length === 0) {
      setMissing(true)
      return
    }
    setSaving(true)
    try {
      const saved = rule ? await patchCategorizationRulesById(rule.id, body) : await postCategorizationRules(body)
      const done = t(rule ? "rules.updated" : "rules.created")
      onClose()
      if (applyOnSave) {
        toast.success(done)
        await apply(saved.id)
        return
      }
      toast.success(done, { duration: 10_000, action: { label: t("rules.applyToPast"), onClick: () => void apply(saved.id) } })
      onSaved()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : t("rules.saveError"))
      setSaving(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="[&_input]:text-base md:[&_input]:text-sm sm:max-w-[28.75rem]">
        <form onSubmit={(event) => void save(event)}>
          <DialogHeader>
            <DialogTitle>{t(rule ? "rules.editTitle" : "rules.new")}</DialogTitle>
            <DialogDescription>{t(rule ? "rules.editHelp" : "rules.newHelp")}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-5 py-4">
            <PatternsField patterns={form.patterns} draft={form.draft} error={missing} onChange={change} />
            <div className="space-y-2">
              <Label htmlFor="rule-name" className="text-sm font-bold">{t("rules.name")}</Label>
              <Input id="rule-name" aria-describedby="rule-name-help" maxLength={120} placeholder={t("rules.nameExample")}
                value={form.merchant_name} onChange={(e) => change({ merchant_name: e.target.value })} />
              <p id="rule-name-help" className="text-xs text-slate-500">{t("rules.nameHelp")}</p>
            </div>
            <RuleTarget form={form} categories={categories} onChange={change} />
            <RuleOptions form={form} onChange={change} />
          </div>
          <DialogFooter className="gap-2 sm:gap-0">
            <Button type="button" variant="outline" className="h-11 sm:h-10" onClick={onClose}>{t("shared.annuler")}</Button>
            <Button type="submit" className="h-11 sm:h-10" disabled={saving}>{t(rule ? "shared.enregistrer" : "shared.creerLaRegle")}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
