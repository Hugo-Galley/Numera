import { ArrowRight } from "lucide-react"
import { useTranslation } from "react-i18next"
import { Badge } from "@/components/ui/badge"
import { CompanyLogo } from "@/components/ui/CompanyLogo"
import { accountTypeLabel } from "@/lib/labels"
import { cn, formatCurrency } from "@/lib/utils"
import type { OmniboxCtx } from "./useOmnibox"
import { navigationName } from "./types"

/** Résultats : vues et comptes. */
export function NavAccountResults({ ctx }: { ctx: OmniboxCtx }) {
  const { t } = useTranslation("omnibox")
  const { activeIndex, filteredAccounts, filteredNavigation, handleSelect, isPrivacyMode, setActiveIndex } = ctx
  return (
    <>
      {filteredNavigation.length > 0 && (
        <div className="mb-4">
          <h3 className="px-3 py-2 text-[0.6875rem] font-black text-slate-400 uppercase tracking-widest">
            {t("ui.navigation")}
          </h3>
          {filteredNavigation.map((item, idx) => {
            const resultIdx = idx
            const isActive = activeIndex === resultIdx
            return (
              <button
                key={item.href}
                id={`result-${resultIdx}`}
                onClick={() => handleSelect(item)}
                onMouseEnter={() => setActiveIndex(resultIdx)}
                className={cn(
                  "group w-full flex min-h-12 items-center justify-between gap-2 px-3 py-2 rounded-xl transition-colors text-left outline-hidden",
                  isActive ? "bg-slate-100" : "hover:bg-slate-50"
                )}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <div className={cn(
                    "h-8 w-8 shrink-0 rounded-lg flex items-center justify-center transition-colors",
                    isActive ? "bg-white text-slate-900 shadow-xs" : "bg-slate-100 text-slate-600"
                  )}>
                    <item.icon className="h-4 w-4" />
                  </div>
                  <span className="truncate font-medium text-slate-900">{navigationName(item)}</span>
                </div>
                <ArrowRight className={cn(
                  "h-4 w-4 text-slate-300 transition-all",
                  isActive ? "opacity-100 translate-x-0" : "opacity-0 -translate-x-2"
                )} />
              </button>
            )
          })}
        </div>
      )}

      {filteredAccounts.length > 0 && (
        <div className="mb-4">
          <h3 className="px-3 py-2 text-[0.6875rem] font-black text-slate-400 uppercase tracking-widest">
            {t("ui.accounts")}
          </h3>
          {filteredAccounts.map((acc, idx) => {
            const resultIdx = filteredNavigation.length + idx
            const isActive = activeIndex === resultIdx
            // Badge du type : sans logo, et aussi quand le logo ne charge pas
            const badge = (
              <div className={cn(
                "h-8 w-8 shrink-0 rounded-lg flex items-center justify-center font-bold text-[0.6875rem] uppercase transition-colors",
                isActive ? "bg-white text-blue-600 shadow-xs" : "bg-blue-50 text-blue-600"
              )}>
                {acc.type.substring(0, 2)}
              </div>
            )
            return (
              <button
                key={acc.id}
                id={`result-${resultIdx}`}
                onClick={() => handleSelect(acc)}
                onMouseEnter={() => setActiveIndex(resultIdx)}
                className={cn(
                  "group w-full flex min-h-12 items-center justify-between gap-2 px-3 py-2 rounded-xl transition-colors text-left outline-hidden",
                  isActive ? "bg-slate-100" : "hover:bg-slate-50"
                )}
              >
                <div className="flex min-w-0 items-center gap-3">
                  {acc.logo ? <CompanyLogo logo={acc.logo} name={acc.institution || acc.name} decorative fallback={badge} className="h-8 w-8 rounded-lg" /> : badge}
                  <div className="flex min-w-0 flex-col">
                    <span className="truncate font-medium text-slate-900">{acc.name}</span>
                    <span className="text-[0.6875rem] text-slate-400 uppercase font-bold tracking-tight">{accountTypeLabel(acc.type)}</span>
                  </div>
                </div>
                <Badge variant="outline" className={cn(
                  "shrink-0 whitespace-nowrap text-[0.6875rem] border-slate-200 text-slate-500",
                  isActive && "bg-white"
                )}>
                  {isPrivacyMode ? "****" : formatCurrency(acc.balance, acc.currency)}
                </Badge>
              </button>
            )
          })}
        </div>
      )}
    </>
  )
}
