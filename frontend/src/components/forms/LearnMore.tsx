import { useId, useState } from "react"
import { useTranslation } from "react-i18next"
import { DialogDescription } from "@/components/ui/dialog"
import { FOCUS_RING } from "@/lib/a11y"
import { cn } from "@/lib/utils"

/** Description d'une pop-in en une phrase, avec l'explication complète derrière « En savoir plus ». */
export function LearnMore({ short, details }: { short: string; details: string }) {
  const { t } = useTranslation("common")
  const [open, setOpen] = useState(false)
  const detailsId = useId()
  return (
    <div className="space-y-1.5 text-sm text-muted-foreground">
      <DialogDescription>{short}</DialogDescription>
      {open && <p id={detailsId}>{details}</p>}
      <button
        type="button"
        aria-expanded={open}
        aria-controls={detailsId}
        onClick={() => setOpen(!open)}
        className={cn("rounded-sm text-xs font-medium text-slate-600 underline underline-offset-2 hover:text-slate-900 max-sm:min-h-10", FOCUS_RING)}
      >
        {open ? t("disclosure.less") : t("disclosure.more")}
      </button>
    </div>
  )
}
