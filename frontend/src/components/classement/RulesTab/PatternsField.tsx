import { X } from "lucide-react"
import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { FOCUS_RING } from "@/lib/a11y"
import { cn } from "@/lib/utils"
import { withPattern } from "./ruleForm"

interface Props {
  patterns: string[]
  draft: string
  error: boolean
  onChange: (change: { patterns?: string[]; draft?: string }) => void
}

/** Textes cherchés dans le relevé : on en ajoute autant qu'il y a d'écritures du même nom. */
export function PatternsField({ patterns, draft, error, onChange }: Props) {
  const { t } = useTranslation("classement")
  const add = () => onChange({ patterns: withPattern(patterns, draft), draft: "" })

  return (
    <div className="space-y-2">
      <Label htmlFor="rule-pattern" className="text-sm font-bold">{t("rules.pattern")}</Label>
      {patterns.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {patterns.map((pattern) => (
            <li key={pattern} className="flex min-w-0 max-w-full items-center rounded-lg bg-slate-100 pl-3 text-sm text-slate-900">
              <span className="truncate">{pattern}</span>
              <button
                type="button"
                aria-label={t("rules.removePattern", { pattern })}
                onClick={() => onChange({ patterns: patterns.filter((p) => p !== pattern) })}
                className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-slate-500 hover:text-slate-900 md:h-8 md:w-8", FOCUS_RING)}
              >
                <X aria-hidden className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex gap-2">
        <Input
          id="rule-pattern"
          aria-describedby="rule-pattern-help"
          aria-invalid={error}
          maxLength={200}
          placeholder={t(patterns.length ? "rules.otherPattern" : "rules.patternExample")}
          value={draft}
          onChange={(e) => onChange({ draft: e.target.value })}
          onKeyDown={(e) => {
            if (e.key !== "Enter") return
            e.preventDefault()
            add()
          }}
        />
        <Button type="button" variant="outline" className="h-11 sm:h-10" disabled={!draft.trim()} onClick={add}>{t("rules.addPattern")}</Button>
      </div>
      {error
        ? <p id="rule-pattern-help" role="alert" className="text-xs text-rose-600">{t("rules.patternRequired")}</p>
        : <p id="rule-pattern-help" className="text-xs text-slate-500">{t("rules.patternHelp")}</p>}
    </div>
  )
}
