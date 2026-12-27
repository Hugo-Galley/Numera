import { useId, useState, type ReactNode } from "react"
import { ChevronDown } from "lucide-react"
import { FOCUS_RING } from "@/lib/a11y"
import { cn } from "@/lib/utils"

/** Section repliable d'une pop-in : titre, résumé de ce qu'elle contient ; `forceOpen` l'ouvre sur une erreur. */
export function FormSection({ title, summary, forceOpen = false, children }: {
  title: string
  summary?: ReactNode
  forceOpen?: boolean
  children: ReactNode
}) {
  const [opened, setOpened] = useState(false)
  const contentId = useId()
  const open = opened || forceOpen
  return (
    <section className="rounded-lg border border-slate-200">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={contentId}
        onClick={() => setOpened(!open)}
        className={cn("flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-left", FOCUS_RING)}
      >
        <span className="shrink-0 text-sm font-semibold text-slate-900">{title}</span>
        <span className="min-w-0 flex-1 truncate text-right text-xs text-slate-500">{open ? "" : summary}</span>
        <ChevronDown aria-hidden className={cn("h-4 w-4 shrink-0 text-slate-400 transition-transform", open && "rotate-180")} />
      </button>
      {open && <div id={contentId} className="grid gap-4 border-t border-slate-200 p-3">{children}</div>}
    </section>
  )
}
