import { useTranslation } from "react-i18next"
import { FormSection } from "@/components/forms/FormSection"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { RuleDirectionSelect } from "../RuleDirectionSelect"
import type { RuleForm } from "./ruleForm"

const UNCHANGED = "none"

/** Réglages rares : sens visé et type donné (sans objet pour un remboursement), priorité. */
export function RuleOptions({ form, onChange }: { form: RuleForm; onChange: (change: Partial<RuleForm>) => void }) {
  const { t } = useTranslation("classement")
  const { t: tc } = useTranslation("common")
  const free = !form.is_reimbursement
  const typeLabel = (type: string) => (type === "Entree" ? t("rules.forceIn") : type === "Sortie" ? t("rules.forceOut") : `${t("rules.type")} → ${type}`)
  // « Interets » ne vient que d'un agent : montré seulement s'il est déjà posé
  const types = [...new Set(["Sortie", "Entree", ...(form.transaction_type ? [form.transaction_type] : [])])]
  const summary = [
    free && form.direction && t(`ruleDirection.${form.direction}`),
    free && form.transaction_type && typeLabel(form.transaction_type),
    form.priority !== 0 && t("rules.priorityValue", { value: form.priority }),
  ].filter(Boolean).join(" · ")

  return (
    <FormSection title={tc("disclosure.options")} summary={summary || t(free ? "rules.optionsHint" : "rules.priority")}>
      {free && <RuleDirectionSelect value={form.direction} onChange={(direction) => onChange({ direction })} />}
      {free && (
        <div className="space-y-2">
          <Label htmlFor="rule-type" className="text-sm font-bold">{t("rules.type")}</Label>
          <Select value={form.transaction_type ?? UNCHANGED} onValueChange={(v) => onChange({ transaction_type: v === UNCHANGED ? null : v })}>
            <SelectTrigger id="rule-type"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value={UNCHANGED}>{t("rules.typeUnchanged")}</SelectItem>
              {types.map((type) => <SelectItem key={type} value={type}>{typeLabel(type)}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      )}
      <div className="space-y-2">
        <Label htmlFor="rule-priority" className="text-sm font-bold">{t("rules.priority")}</Label>
        <Input id="rule-priority" aria-describedby="rule-priority-help" type="number" inputMode="numeric" value={form.priority}
          onChange={(e) => onChange({ priority: parseInt(e.target.value) || 0 })} />
        <p id="rule-priority-help" className="text-xs text-slate-500">{t("rules.priorityHelp")}</p>
      </div>
    </FormSection>
  )
}
