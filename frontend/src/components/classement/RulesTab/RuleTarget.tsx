import { useTranslation } from "react-i18next"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { reimbursementCategory, type RuleCategory, type RuleForm } from "./ruleForm"

const NONE = "none"

interface Props {
  form: RuleForm
  categories: RuleCategory[]
  onChange: (change: Partial<RuleForm>) => void
}

/** Où ranger l'opération : une catégorie fixe, ou un remboursement dont la catégorie suit le sens. */
export function RuleTarget({ form, categories, onChange }: Props) {
  const { t } = useTranslation("classement")
  const choices = categories.filter((c) => !c.archived || c.id === form.category_id)
  const target = (type: "revenu" | "depense") => reimbursementCategory(categories, type)?.name ?? t("rules.categoryCreated")

  return (
    <fieldset className="space-y-3">
      <legend className="mb-2 text-sm font-bold">{t("rules.target")}</legend>
      <div className="flex flex-wrap gap-x-6">
        {([false, true] as const).map((reimbursement) => (
          <label key={String(reimbursement)} className="flex min-h-11 items-center gap-2 text-sm text-slate-900 sm:min-h-8">
            <input
              type="radio"
              name="rule-target"
              className="h-4 w-4 accent-slate-900"
              checked={form.is_reimbursement === reimbursement}
              onChange={() => onChange({ is_reimbursement: reimbursement })}
            />
            {t(reimbursement ? "rules.reimbursement" : "rules.oneCategory")}
          </label>
        ))}
      </div>
      {form.is_reimbursement ? (
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm text-slate-600">
          <dt>{t("rules.moneyIn")}</dt>
          <dd className="min-w-0 truncate font-medium text-slate-900">{target("revenu")}</dd>
          <dt>{t("rules.moneyOut")}</dt>
          <dd className="min-w-0 truncate font-medium text-slate-900">{target("depense")}</dd>
        </dl>
      ) : (
        <Select value={String(form.category_id ?? NONE)} onValueChange={(v) => onChange({ category_id: v === NONE ? null : Number(v) })}>
          <SelectTrigger aria-label={t("rules.category")}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={NONE}>{t("rules.noCategory")}</SelectItem>
            {choices.map((c) => <SelectItem key={c.id} value={String(c.id)}>{c.name}</SelectItem>)}
          </SelectContent>
        </Select>
      )}
    </fieldset>
  )
}
