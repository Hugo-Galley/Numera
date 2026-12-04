import { cn } from "@/lib/utils"

/** Logo de Numera (fichier public/logo.svg) : décoratif, le nom est écrit à côté. */
export function BrandMark({ className }: { className?: string }) {
  return <img src="/logo.svg" alt="" aria-hidden="true" className={cn("h-7 w-7 rounded-md", className)} />
}
