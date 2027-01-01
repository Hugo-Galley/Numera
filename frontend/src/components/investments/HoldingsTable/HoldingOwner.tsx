import { useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Users } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { putHoldingsById } from "@/lib/api/investments"
import { errorMessage } from "@/lib/utils"
import type { PortfolioHolding } from "@/types/diversity"

interface HoldingOwnerProps {
  holding: PortfolioHolding
  onSaved: () => void
}

/** À qui appartient la position : un tiers (toute la position ou quelques parts), sinon à soi. */
export function HoldingOwner({ holding, onSaved }: HoldingOwnerProps) {
  const { t } = useTranslation("investments")
  const [open, setOpen] = useState(false)
  const [name, setName] = useState(holding.held_for ?? "")
  const [quantity, setQuantity] = useState(holding.held_for_quantity != null ? String(holding.held_for_quantity) : "")

  const save = async (heldFor: string | null) => {
    const parsed = quantity.trim() === "" ? null : Number(quantity.replace(",", "."))
    if (heldFor && parsed !== null && !(parsed > 0)) {
      toast.error(t("owner.invalidQuantity"))
      return
    }
    try {
      await putHoldingsById(holding.id, { held_for: heldFor, held_for_quantity: heldFor ? parsed : null })
      toast.success(heldFor ? t("owner.saved", { name: heldFor }) : t("owner.cleared"))
      setOpen(false)
      onSaved()
    } catch (err) {
      toast.error(errorMessage(err, t("owner.error")))
    }
  }

  const label = holding.held_for
    ? holding.held_for_quantity != null
      ? t("owner.badgePartial", { name: holding.held_for, quantity: holding.held_for_quantity })
      : t("owner.badge", { name: holding.held_for })
    : null

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        {label ? (
          <button type="button" className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 font-sans text-[0.6875rem] font-semibold text-amber-700 hover:bg-amber-100">
            {label}
          </button>
        ) : (
          <button type="button" aria-label={t("owner.assign")} title={t("owner.assign")} className="text-slate-300 hover:text-slate-600">
            <Users className="h-3.5 w-3.5" />
          </button>
        )}
      </PopoverTrigger>
      <PopoverContent className="w-72 space-y-3">
        <p className="text-sm font-semibold text-slate-900">{t("owner.title")}</p>
        <p className="text-xs text-slate-500">{t("owner.help")}</p>
        <div className="space-y-1">
          <Label htmlFor={`owner-name-${holding.id}`}>{t("owner.name")}</Label>
          <Input id={`owner-name-${holding.id}`} value={name} maxLength={60} placeholder={t("owner.namePlaceholder")} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor={`owner-qty-${holding.id}`}>{t("owner.quantity", { total: holding.quantity })}</Label>
          <Input id={`owner-qty-${holding.id}`} inputMode="decimal" value={quantity} placeholder={t("owner.quantityPlaceholder")} onChange={(e) => setQuantity(e.target.value)} />
        </div>
        <div className="flex justify-between gap-2">
          {holding.held_for ? <Button variant="ghost" size="sm" onClick={() => save(null)}>{t("owner.clear")}</Button> : <span />}
          <Button size="sm" disabled={!name.trim()} onClick={() => save(name.trim())}>{t("shared.save")}</Button>
        </div>
      </PopoverContent>
    </Popover>
  )
}
