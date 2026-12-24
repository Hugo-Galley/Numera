import type { ComponentProps } from "react"
import { Link2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { AlphaBadge } from "@/components/banking/AlphaBadge"
import type { SyncTone } from "@/components/banking/status"

const DOT: Record<SyncTone, string> = { off: "bg-slate-300", ok: "bg-emerald-500", warn: "bg-amber-500", bad: "bg-rose-500" }

/** Pastille d'état de synchronisation. */
export function SyncDot({ tone }: { tone: SyncTone }) {
  return <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${DOT[tone]}`} />
}

/** Bouton « Synchro » à pastille de l'en-tête d'un compte (déclencheur d'une pop-in : les props de `PopoverTrigger asChild` passent). */
export function SyncTriggerButton({ tone, status, text, ...props }: { tone: SyncTone; status: string; text: string } & ComponentProps<typeof Button>) {
  return (
    <Button variant="outline" className="h-11 w-full sm:h-10 sm:w-auto" aria-label={status} {...props}>
      <SyncDot tone={tone} />
      <Link2 className="h-4 w-4" />{text}
    </Button>
  )
}

/** En-tête de la pop-in : pastille, état et explication. */
export function SyncHeading({ tone, status, description }: { tone: SyncTone; status: string; description: string }) {
  return (
    <div>
      <AlphaBadge className="mb-2" />
      <p className="flex items-center gap-2 text-sm font-semibold text-slate-900"><SyncDot tone={tone} />{status}</p>
      <p className="text-xs text-slate-500">{description}</p>
    </div>
  )
}
