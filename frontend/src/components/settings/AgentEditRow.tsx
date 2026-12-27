import { useState } from "react"
import { useTranslation } from "react-i18next"
import { ChevronDown } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { appLocale } from "@/i18n/locale"
import { getAdminAgentEditsById } from "@/lib/api/settings"
import type { ApiResponse } from "@/lib/api/types"
import { cn, errorMessage, formatCurrency } from "@/lib/utils"
import { useUI } from "@/providers/UIProvider"

export type AgentEdit = ApiResponse<"/admin/agent-edits", "get">["items"][number]
type RowChange = ApiResponse<"/admin/agent-edits/{edit_id}", "get">["changes"][number]

const MONEY = new Set(["amount", "monthly_limit", "annual_limit"])
const MASK = "****"

const shortDate = (value: string) => new Date(value).toLocaleDateString(appLocale(), { day: "2-digit", month: "2-digit", year: "numeric" })

/** Lignes touchées par une modification : chaque champ avant → après. */
function ChangeDetail({ change }: { change: RowChange }) {
  const { t } = useTranslation("settings")
  const { isPrivacyMode } = useUI()

  const show = (field: string, value: unknown): string => {
    if (value === null || value === undefined || value === "") return t("agentEdits.none")
    if (typeof value === "boolean") return value ? t("agentEdits.yes") : t("agentEdits.no")
    if (isPrivacyMode && (MONEY.has(field) || field === "splits")) return MASK
    if (MONEY.has(field)) return formatCurrency(Number(value), change.currency ?? "EUR")
    return field === "date" ? shortDate(String(value)) : String(value)
  }

  return (
    <li className="space-y-1 rounded-md bg-slate-50 p-3 text-xs">
      <p className="font-medium text-slate-700 break-words">
        {t(`agentEdits.entity.${change.entity}`, change.entity)} · {change.label}
        {change.date && ` · ${shortDate(change.date)}`}
        {change.created && ` (${t("agentEdits.created")})`}
      </p>
      {change.fields.map(({ field, before, after }) => (
        <p key={field} className="text-slate-600 break-words">
          <span className="text-slate-500">{t(`agentEdits.field.${field}`, field)}</span>
          {" : "}
          {change.created ? show(field, after) : `${show(field, before)} → ${show(field, after)}`}
        </p>
      ))}
    </li>
  )
}

export function AgentEditRow({ edit, selected, onSelect }: { edit: AgentEdit; selected: boolean; onSelect: (selected: boolean) => void }) {
  const { t } = useTranslation("settings")
  const [open, setOpen] = useState(false)
  const [changes, setChanges] = useState<RowChange[] | null>(null)

  const toggle = async () => {
    setOpen(!open)
    if (open || changes) return
    try {
      setChanges((await getAdminAgentEditsById(edit.id)).changes)
    } catch (error) {
      setOpen(false)
      toast.error(errorMessage(error, t("agentEdits.loadFailed")))
    }
  }

  const skipped = edit.skipped_rows ?? 0
  return (
    <li className="p-3">
      <div className="flex items-start gap-3">
        <Checkbox
          className="mt-1"
          checked={selected}
          disabled={Boolean(edit.undone_at)}
          onCheckedChange={(value) => onSelect(value === true)}
          aria-label={t("agentEdits.select", { summary: edit.summary })}
        />
        <div className="min-w-0 flex-1">
          <p className={cn("text-sm font-medium break-words", edit.undone_at ? "text-slate-400" : "text-slate-900")}>{edit.summary}</p>
          <p className="text-xs text-slate-500">
            {new Date(`${edit.created_at}Z`).toLocaleString(appLocale(), { dateStyle: "short", timeStyle: "short" })} · {edit.token_name}
          </p>
          {edit.undone_at && (
            <p className="text-xs text-slate-500">{skipped ? t("agentEdits.undonePartly", { count: skipped }) : t("agentEdits.undone")}</p>
          )}
        </div>
        <Button
          type="button" variant="ghost" size="sm" className="h-10 w-10 shrink-0 p-0" onClick={toggle} aria-expanded={open}
          aria-label={t("agentEdits.detail", { summary: edit.summary })}
        >
          <ChevronDown className={cn("h-4 w-4 transition-transform", open && "rotate-180")} />
        </Button>
      </div>
      {open && changes && (
        <ul className="mt-3 space-y-2">
          {changes.map((change) => <ChangeDetail key={`${change.entity}-${change.row_id}`} change={change} />)}
        </ul>
      )}
    </li>
  )
}
