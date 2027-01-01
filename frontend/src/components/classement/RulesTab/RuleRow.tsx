import { Pencil, Trash2 } from "lucide-react"
import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { FOCUS_RING } from "@/lib/a11y"
import { cn } from "@/lib/utils"
import type { Rule, RuleCategory } from "./ruleForm"

interface Props {
  rule: Rule
  category?: RuleCategory
  onEdit: () => void
  onDelete: () => void
}

/** Une règle : son nom, les textes qu'elle cherche, où elle range. Un clic l'ouvre pour la modifier. */
export function RuleRow({ rule, category, onEdit, onDelete }: Props) {
  const { t } = useTranslation("classement")
  const texts = rule.patterns.join(" · ")
  const name = rule.merchant_name || texts
  const details = [
    rule.direction && t(`ruleDirection.${rule.direction}`),
    rule.transaction_type && `${t("rules.type")} → ${rule.transaction_type === "Entree" ? t("rules.moneyIn") : rule.transaction_type}`,
    Boolean(rule.priority) && t("rules.priorityValue", { value: rule.priority }),
  ].filter(Boolean)

  return (
    <li className="flex items-center gap-1 pr-2 transition-colors hover:bg-slate-50">
      <button type="button" aria-label={t("rules.editNamed", { name })} onClick={onEdit}
        className={cn("flex min-w-0 flex-1 items-center gap-3 rounded-lg p-4 text-left", FOCUS_RING)}>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-bold text-slate-900">{name}</span>
          {rule.merchant_name && <span className="block truncate text-sm text-slate-500">{texts}</span>}
          <span className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-600">
            {category && !rule.is_reimbursement && (
              <span className="inline-flex items-center gap-1.5">
                <span aria-hidden className="h-2 w-2 rounded-full bg-slate-300" style={{ backgroundColor: category.color ?? undefined }} />
                {category.name}
              </span>
            )}
            {rule.is_reimbursement && <span>{t("rules.reimbursement")}</span>}
            {details.map((detail) => <span key={String(detail)} className="text-slate-500">{detail}</span>)}
          </span>
        </span>
        <Pencil aria-hidden className="h-4 w-4 shrink-0 text-slate-400" />
      </button>
      <Button aria-label={t("rules.deleteNamed", { name })} variant="ghost" size="sm" onClick={onDelete}
        className="h-11 w-11 shrink-0 p-0 text-slate-400 hover:bg-red-50 hover:text-red-600 md:h-9 md:w-9">
        <Trash2 className="h-4 w-4" />
      </Button>
    </li>
  )
}
