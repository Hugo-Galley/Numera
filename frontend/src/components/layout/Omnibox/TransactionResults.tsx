import { useTranslation } from "react-i18next"
import { appLocale } from "@/i18n/locale"
import { Receipt, Search } from "lucide-react"
import { CompanyLogo } from "@/components/ui/CompanyLogo"
import { cn, formatCurrency } from "@/lib/utils"
import type { OmniboxCtx } from "./useOmnibox"

/** Résultats : transactions et état vide. */
export function TransactionResults({ ctx }: { ctx: OmniboxCtx }) {
  const { t } = useTranslation("omnibox")
  const { activeIndex, asTransactionResult, filteredAccounts, filteredActions, filteredNavigation, handleSelect, isPrivacyMode, loading, query, quickResults, results, searchFailed, setActiveIndex, transactions } = ctx
  return (
    <>
      {transactions.length > 0 && (
        <div className="mb-2">
          <h3 className="px-3 py-2 text-[0.6875rem] font-black text-slate-400 uppercase tracking-widest">
            {t("ui.recentTransactions")}
          </h3>
          {transactions.map((tx, idx) => {
            const resultIdx = filteredNavigation.length + filteredAccounts.length + quickResults.length + filteredActions.length + idx
            const isActive = activeIndex === resultIdx
            // Icône d'origine : sans logo, et aussi quand le logo ne charge pas
            const receipt = (
              <div className={cn(
                "h-8 w-8 shrink-0 rounded-lg flex items-center justify-center transition-colors",
                isActive ? "bg-white text-slate-900 shadow-xs" : "bg-slate-50 text-slate-500"
              )}>
                <Receipt className="h-4 w-4" />
              </div>
            )
            return (
              <button
                key={tx.id}
                id={`result-${resultIdx}`}
                onClick={() => handleSelect(asTransactionResult(tx))}
                onMouseEnter={() => setActiveIndex(resultIdx)}
                className={cn(
                  "group w-full flex min-h-12 items-center justify-between gap-2 px-3 py-2 rounded-xl transition-colors text-left outline-hidden",
                  isActive ? "bg-slate-100" : "hover:bg-slate-50"
                )}
              >
                <div className="flex min-w-0 items-center gap-3">
                  {tx.recurring_logo ? <CompanyLogo logo={tx.recurring_logo} name={tx.merchant_obj?.name || tx.merchant} decorative fallback={receipt} className="h-8 w-8 rounded-lg" /> : receipt}
                  <div className="flex min-w-0 flex-col">
                    <span className="font-medium text-slate-900 truncate sm:max-w-[18.75rem]">
                      {tx.merchant_obj?.name || tx.merchant}
                    </span>
                    <span className="text-[0.6875rem] text-slate-400 flex items-center gap-1.5 truncate">
                      {new Date(tx.date).toLocaleDateString(appLocale())}
                      {tx.merchant_obj && tx.merchant_obj.name !== tx.merchant && <span className="italic">• {tx.merchant}</span>}
                      {tx.own_note && <span className="italic">• {tx.own_note}</span>}
                    </span>
                  </div>
                </div>
                <div className="shrink-0 text-right">
                  {/* Le montant est toujours positif en base : le sens vient du type */}
                  <span className={cn(
                    "whitespace-nowrap text-sm font-bold tabular-nums",
                    tx.type === "Sortie" ? "text-rose-600" : tx.type === "Solde Initial" ? "text-slate-600" : "text-emerald-600"
                  )}>
                    {isPrivacyMode ? "****" : `${tx.type === "Sortie" ? "- " : tx.type === "Solde Initial" ? "" : "+ "}${formatCurrency(tx.amount, tx.currency)}`}
                  </span>
                </div>
              </button>
            )
          })}
        </div>
      )}

      {query && !loading && results.length === 0 && (
        <div className="py-12 text-center">
          <div className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-slate-50 mb-3 text-slate-300">
             <Search className="h-6 w-6" />
          </div>
          <p className="text-slate-500 font-medium">{searchFailed ? t("ui.searchUnavailable") : t("ui.noResultFor", { query })}</p>
          <p className="text-xs text-slate-400 mt-1">{t("ui.tryAnother")}</p>
        </div>
      )}
    </>
  )
}
