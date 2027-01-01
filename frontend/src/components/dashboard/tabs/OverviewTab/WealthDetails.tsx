import { useTranslation } from "react-i18next"
import { AccountLogo } from "@/components/ui/AccountLogo"
import { cn, formatCurrency, formatRate } from "@/lib/utils"
import type { OverviewTabCtx } from "./useOverviewTab"

/** Au-delà de ce nombre de lignes (comptes + en-têtes de groupe), la liste défile dans sa carte. */
export const SCROLL_THRESHOLD = 10
/** Vue mixte : lignes plus hautes (~68 px), 6 tiennent dans les 460 px de la zone défilante. */
export const MIXED_SCROLL_THRESHOLD = 6

function wealthRowCount({ groupBy, groupedItems, institutionData, mixedItems, flatItems }: OverviewTabCtx): number {
  if (groupBy === "category") {
    const groups = Object.values(groupedItems).filter((g) => g.items.length > 0)
    return groups.reduce((n, g) => n + 1 + g.items.length, 0)
  }
  if (groupBy === "institution") return institutionData.reduce((n, g) => n + 1 + g.items.length, 0)
  return groupBy === "mixed" ? mixedItems.length : flatItems.length
}

/** Détail du patrimoine selon le regroupement choisi. */
export function WealthDetails({ ctx }: { ctx: OverviewTabCtx }) {
  const { t } = useTranslation("dashboard")
  const { CATEGORY_COLORS, CATEGORY_LABELS, flatItems, groupBy, groupedItems, institutionData, mixedItems } = ctx
  const rowCount = wealthRowCount(ctx)
  return (
    <>
      {/* Hauteur naturelle : la liste ne défile à l'intérieur de la page qu'au-delà de SCROLL_THRESHOLD lignes
          (sinon la molette s'y bloquait pour 4 comptes) ; la vue mixte, aux lignes plus hautes (badge de type),
          défile plus tôt pour ne pas dépasser la hauteur des autres vues */}
      <div
        data-testid="wealth-details"
        className={cn(
          "lg:col-span-7 min-w-0 space-y-4",
          rowCount > (groupBy === "mixed" ? MIXED_SCROLL_THRESHOLD : SCROLL_THRESHOLD) && "md:max-h-[28.75rem] md:overflow-y-auto md:pr-2 scrollbar-thin scrollbar-thumb-slate-200"
        )}
      >
        {groupBy === "category" ? (
          Object.entries(groupedItems).map(([type, group]) => {
            if (group.items.length === 0) return null;
            const catLabel = CATEGORY_LABELS[type] || type;
            const catColor = CATEGORY_COLORS[type] || "#64748b";

            return (
              <div key={type} className="space-y-2">
                {/* Group Header */}
                <div className="flex items-center justify-between border-b border-slate-100 pb-1.5 px-1 bg-slate-50/30">
                  <span className="min-w-0 truncate text-xs font-black tracking-wider text-slate-500 uppercase">
                    {catLabel}
                  </span>
                  <div className="shrink-0 whitespace-nowrap pl-2 text-right">
                    <span className="text-xs font-extrabold text-slate-700 amount-blur">
                      {formatCurrency(group.total_eur, "EUR")}
                    </span>
                    <span className="text-[0.6875rem] text-slate-400 font-semibold ml-2">
                      {formatRate(group.percentage, 1)}
                    </span>
                  </div>
                </div>

                {/* Accounts in Group */}
                <div className="space-y-1.5">
                  {group.items.map((item) => (
                    <div 
                      key={`${item.account_id}-${item.account_name}`} 
                      className="flex items-center justify-between p-2.5 rounded-xl border border-slate-100 hover:border-slate-200 hover:bg-slate-50/50 transition-all group/item"
                    >
                      <div className="flex min-w-0 items-center gap-2.5">
                        <div 
                          className="h-2 w-2 rounded-full shrink-0" 
                          style={{ backgroundColor: catColor }} 
                        />
                        <AccountLogo accountId={item.account_id} className="h-6 w-6" />
                        <div className="min-w-0">
                          <span className="block break-words font-bold text-slate-800 text-sm group-hover/item:text-slate-900 transition-colors">
                            {item.account_name}
                          </span>
                          {item.currency !== "EUR" && (
                            <span className="text-[0.6875rem] text-slate-400 font-medium block">
                              Original: {formatCurrency(item.balance, item.currency)}
                            </span>
                          )}
                        </div>
                      </div>
                      <div className="shrink-0 whitespace-nowrap text-right pl-2">
                        <span className="font-bold text-sm text-slate-900 block amount-blur">
                          {formatCurrency(item.balance_eur, "EUR")}
                        </span>
                        <span className="text-[0.6875rem] font-medium text-slate-400">
                          {formatRate(item.percentage, 1)}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })
        ) : groupBy === "institution" ? (
          institutionData.map((group) => {
            return (
              <div key={group.name} className="space-y-2">
                {/* Group Header */}
                <div className="flex items-center justify-between border-b border-slate-100 pb-1.5 px-1 bg-slate-50/30">
                  <span className="min-w-0 truncate text-xs font-black tracking-wider text-slate-500 uppercase">
                    {group.name}
                  </span>
                  <div className="shrink-0 whitespace-nowrap pl-2 text-right">
                    <span className="text-xs font-extrabold text-slate-700 amount-blur">
                      {formatCurrency(group.value, "EUR")}
                    </span>
                    <span className="text-[0.6875rem] text-slate-400 font-semibold ml-2">
                      {formatRate(group.percentage, 1)}
                    </span>
                  </div>
                </div>

                {/* Accounts in Group */}
                <div className="space-y-1.5">
                  {group.items.map((item) => (
                    <div 
                      key={`${item.account_id}-${item.account_name}`} 
                      className="flex items-center justify-between p-2.5 rounded-xl border border-slate-100 hover:border-slate-200 hover:bg-slate-50/50 transition-all group/item"
                    >
                      <div className="flex min-w-0 items-center gap-2.5">
                        <div 
                          className="h-2 w-2 rounded-full shrink-0" 
                          style={{ backgroundColor: group.color }} 
                        />
                        <AccountLogo accountId={item.account_id} className="h-6 w-6" />
                        <div className="min-w-0">
                          <span className="block break-words font-bold text-slate-800 text-sm group-hover/item:text-slate-900 transition-colors">
                            {item.account_name}
                          </span>
                          {item.currency !== "EUR" && (
                            <span className="text-[0.6875rem] text-slate-400 font-medium block">
                              Original: {formatCurrency(item.balance, item.currency)}
                            </span>
                          )}
                        </div>
                      </div>
                      <div className="shrink-0 whitespace-nowrap text-right pl-2">
                        <span className="font-bold text-sm text-slate-900 block amount-blur">
                          {formatCurrency(item.balance_eur, "EUR")}
                        </span>
                        <span className="text-[0.6875rem] font-medium text-slate-400">
                          {formatRate(item.percentage, 1)}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })
        ) : groupBy === "mixed" ? (
          mixedItems.map((item) => (
            <div 
              key={item.id} 
              className="flex items-center justify-between p-3 rounded-xl border border-slate-100 hover:border-slate-200 hover:bg-slate-50/50 transition-all group/item"
            >
              <div className="flex min-w-0 items-center gap-3">
                <div 
                  className="h-3 w-3 rounded-full shrink-0" 
                  style={{ backgroundColor: item.color }} 
                />
                <div className="min-w-0">
                  <span className="block break-words font-bold text-slate-800 text-sm group-hover/item:text-slate-900 transition-colors">
                    {item.name}
                  </span>
                  <div className="flex items-center gap-2 mt-0.5">
                    <span className="text-[0.6875rem] uppercase font-bold tracking-wider px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">
                      {item.type === "courant" ? t("overview.accountType.courant") : item.type === "epargne" ? t("shared.epargne") : t("overview.accountType.investissement")}
                    </span>
                    {item.original_item && item.original_item.currency !== "EUR" && (
                      <span className="text-[0.6875rem] text-slate-400 font-medium">
                        Original: {formatCurrency(item.original_item.balance, item.original_item.currency)}
                      </span>
                    )}
                  </div>
                </div>
              </div>
              <div className="shrink-0 whitespace-nowrap text-right pl-2">
                <span className="font-bold text-sm text-slate-900 block amount-blur">
                  {formatCurrency(item.balance_eur, "EUR")}
                </span>
                <span className="text-[0.6875rem] font-medium text-slate-400">
                  {formatRate(item.percentage, 1)}
                </span>
              </div>
            </div>
          ))
        ) : (
          flatItems.map((item) => (
            <div 
              key={item.id} 
              className="flex items-center justify-between p-3 rounded-xl border border-slate-100 hover:border-slate-200 hover:bg-slate-50/50 transition-all group/item"
            >
              <div className="flex min-w-0 items-center gap-3">
                <div 
                  className="h-3 w-3 rounded-full shrink-0" 
                  style={{ backgroundColor: item.color }} 
                />
                <div className="min-w-0">
                  <span className="block break-words font-bold text-slate-800 text-sm group-hover/item:text-slate-900 transition-colors">
                    {item.name}
                  </span>
                  <div className="flex items-center gap-2 mt-0.5">
                    <span className="text-[0.6875rem] uppercase font-bold tracking-wider px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">
                      {item.type === "courant" ? t("overview.accountType.courant") : item.type === "epargne" ? t("shared.epargne") : t("overview.accountType.investissement")}
                    </span>
                    {item.original_item && item.original_item.currency !== "EUR" && (
                      <span className="text-[0.6875rem] text-slate-400 font-medium">
                        Original: {formatCurrency(item.original_item.balance, item.original_item.currency)}
                      </span>
                    )}
                  </div>
                </div>
              </div>
              <div className="shrink-0 whitespace-nowrap text-right pl-2">
                <span className="font-bold text-sm text-slate-900 block amount-blur">
                  {formatCurrency(item.balance_eur, "EUR")}
                </span>
                <span className="text-[0.6875rem] font-medium text-slate-400">
                  {formatRate(item.percentage, 1)}
                </span>
              </div>
            </div>
          ))
        )}
      </div>
    </>
  )
}
