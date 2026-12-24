import { FlaskConical } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

/** Pastille « Alpha » des connexions automatiques (banque, Bitcoin, Coinbase). */
export function AlphaBadge({ className }: { className?: string }) {
  return (
    <Badge className={cn("w-fit gap-1 border-amber-200 bg-amber-50 uppercase tracking-wide text-amber-700 shadow-none hover:bg-amber-50", className)}>
      <FlaskConical aria-hidden className="h-3.5 w-3.5" />Alpha
    </Badge>
  )
}
