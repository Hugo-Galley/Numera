import type { ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { AlertTriangle } from "lucide-react"
import { Link } from "react-router-dom"
import { RichText } from "@/components/ui/rich-text"
import { formatCurrency } from "@/lib/utils"
import { formatDay, formatFraction } from "./format"
import { Money } from "./Money"
import { KIND_LABELS, type WrapperCard } from "./types"

/** Colonnes communes à l'en-tête et aux lignes (bureau) ; sur mobile, tout s'empile. */
export const WRAPPER_GRID = "md:grid md:grid-cols-[minmax(0,1.1fr)_minmax(0,1.6fr)_minmax(0,0.8fr)_minmax(0,1.3fr)] md:gap-x-8"

const AMOUNT = { amount: <span className="amount-blur whitespace-nowrap tabular-nums" /> }

function Usage({ card, year }: { card: WrapperCard; year: number }) {
  const { t } = useTranslation("tax")
  if (card.current == null) return <p className="text-slate-500">{t("wrappers.noCeiling")}</p>
  const amount = card.ceiling == null ? "" : formatCurrency(card.ceiling)
  const context = card.ceiling == null ? t("wrappers.paidThisYear", { year })
    : card.kind === "per" || card.kind === "pee" ? t("wrappers.ofYearlyCeiling", { year, amount })
    : t("wrappers.ofCeiling", { amount })
  return (
    <>
      <p>
        <span className="font-medium text-slate-900"><Money value={card.current} /></span>{" "}
        <span className="text-slate-500"><RichText text={context} components={AMOUNT} /></span>
      </p>
      {card.used_pct != null && (
        <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-slate-100" aria-hidden>
          <div className="h-full rounded-full bg-slate-900" style={{ width: `${Math.min(card.used_pct, 100)}%` }} />
        </div>
      )}
    </>
  )
}

/** Ce qui distingue l'enveloppe : son ancienneté, ce qu'elle fait gagner, ce qui est encore bloqué. */
function useMarkers(card: WrapperCard): ReactNode[] {
  const { t } = useTranslation("tax")
  const money = (key: "allowance" | "saving" | "blocked" | "available", value: number) =>
    <RichText text={t(`wrappers.${key}`, { amount: formatCurrency(value) })} components={AMOUNT} />
  const markers: ReactNode[] = []
  if (card.milestone_years != null) {
    markers.push(
      card.milestone_reached ? t("wrappers.milestoneReached", { years: card.milestone_years })
        : card.milestone_date ? t("wrappers.milestoneOn", { years: card.milestone_years, date: formatDay(card.milestone_date) })
        : t("wrappers.openingUnknown"),
    )
  }
  if (card.allowance != null) markers.push(money("allowance", card.allowance))
  if (card.estimated_tax_saving) markers.push(money("saving", card.estimated_tax_saving))
  if (card.available) markers.push(money("available", card.available))
  if (card.blocked) markers.push(money("blocked", card.blocked))
  if (card.next_unlock_date) markers.push(t("wrappers.nextUnlock", { date: formatDay(card.next_unlock_date) }))
  return markers
}

export function WrapperRow({ card, year }: { card: WrapperCard; year: number }) {
  const { t } = useTranslation("tax")
  const markers = useMarkers(card)
  const label = KIND_LABELS[card.kind]
  const subtitle = [
    card.account_name.trim().toLowerCase() === label.toLowerCase() ? null : label,
    card.rate != null ? t("wrappers.rate", { rate: formatFraction(card.rate) }) : null,
  ].filter(Boolean).join(" · ")
  return (
    <li className={`space-y-3 px-4 py-4 text-sm md:items-start md:space-y-0 md:px-6 ${WRAPPER_GRID}`}>
      <div className="min-w-0">
        <Link to={`/accounts/${card.account_id}`} className="wrap-break-word font-semibold text-slate-900 underline-offset-4 hover:underline">
          {card.account_name}
        </Link>
        {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
      </div>
      <div className="min-w-0"><Usage card={card} year={year} /></div>
      <div className={`items-baseline justify-between gap-3 md:block md:text-right ${card.remaining == null ? "hidden" : "flex"}`}>
        <span className="text-slate-500 md:sr-only">{t("wrappers.room")}</span>
        <span className="font-semibold text-slate-900">{card.remaining != null ? <Money value={card.remaining} /> : "—"}</span>
      </div>
      <div className="min-w-0 space-y-0.5 text-slate-600 empty:hidden md:empty:block">
        {markers.map((marker, i) => <p key={i} className={i > 0 ? "text-xs text-slate-500" : undefined}>{marker}</p>)}
      </div>
      {card.alerts && card.alerts.length > 0 && (
        <div className="space-y-1 md:col-span-4 md:pt-3">
          {card.alerts.map((alert) => (
            <p key={alert} className="flex items-start gap-2 text-xs text-slate-600">
              <AlertTriangle className="mt-px h-3.5 w-3.5 shrink-0 text-amber-500" aria-hidden /> <span>{alert}</span>
            </p>
          ))}
        </div>
      )}
    </li>
  )
}
