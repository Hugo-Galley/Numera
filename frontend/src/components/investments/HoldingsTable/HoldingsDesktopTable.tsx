import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { appLocale } from "@/i18n/locale"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { CalendarCheck, Check, Coins, Globe, Pencil, Trash2, X } from "lucide-react"
import { CompanyLogo } from "@/components/ui/CompanyLogo"
import { Input } from "@/components/ui/input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { cn, formatCurrency, formatRate } from "@/lib/utils"
import { HoldingName } from "./HoldingName"
import { HoldingOwner } from "./HoldingOwner"
import { MissingIsin } from "./MissingIsin"
import type { HoldingsTableCtx } from "./useHoldingsTable"

/** Tableau des positions (bureau). */
export function HoldingsDesktopTable({ ctx }: { ctx: HoldingsTableCtx }) {
  const { t } = useTranslation("investments")
  const { costDraft, decomposingId, editingCostId, filteredHoldings, handleDecompose, handleDelete, handleTogglePaysDividends, hideHoldingValues, onAddDividend, onRefresh, saveCost, setCostDraft, setEditingCostId, startEditCost } = ctx
  return (
    <>
      {/* Bureau : tableau */}
      <div className="hidden overflow-x-auto md:block">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="font-semibold text-slate-600">{t("holdingsDesktopTable.actifSymbole")}</TableHead>
            <TableHead className="font-semibold text-slate-600">{t("holdingsDesktopTable.type")}</TableHead>
            <TableHead className="text-right font-semibold text-slate-600">{t("holdingsDesktopTable.parts")}</TableHead>
            {!hideHoldingValues && (
              <>
              <TableHead className="text-right font-semibold text-slate-600" title={t("holdingsDesktopTable.prixDeRevientUnitaireMoyen")}>{i18n.t("misc.avgCost", { ns: "investments" })}</TableHead>
              <TableHead className="text-right font-semibold text-slate-600">{t("holdingsDesktopTable.coursActuel")}</TableHead>
              <TableHead className="text-right font-semibold text-slate-600" title={t("holdingsDesktopTable.coutDeRevientEnEur")}>{t("holdingsDesktopTable.investi")}</TableHead>
              <TableHead className="text-right font-semibold text-slate-600">{t("holdingsDesktopTable.valeurTotale")}</TableHead>
              <TableHead className="text-right font-semibold text-slate-600">{t("holdingsDesktopTable.plusValueLatente")}</TableHead>
              <TableHead className="text-right font-semibold text-slate-600">{t("holdingsDesktopTable.dividendesRecus")}</TableHead>
              <TableHead className="text-right font-semibold text-slate-600">{t("holdingsDesktopTable.rendementTotal")}</TableHead>
              <TableHead className="text-right font-semibold text-slate-600">{t("holdingsDesktopTable.poids")}</TableHead>
              </>
            )}
            <TableHead className="text-right w-[90px] font-semibold text-slate-600">{t("holdingsDesktopTable.actions")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {filteredHoldings.map((h) => {

            return (
              <TableRow key={h.id} className="hover:bg-slate-50 transition-colors">
                <TableCell>
                  <div className="flex items-center gap-3">
                    <CompanyLogo
                      ticker={h.ticker}
                      name={h.asset_name}
                      isin={h.isin}
                      className="h-8 w-8 rounded-lg"
                    />
                    <div className="flex flex-col min-w-0">
                      <HoldingName holding={h} className="font-bold text-slate-900 text-sm truncate max-w-[260px]" />
                      <div className="flex items-center gap-1.5 text-xs text-slate-400 font-mono mt-0.5">
                        <span className="font-medium text-slate-400">{h.ticker}</span>
                        {h.isin_missing && <MissingIsin holding={h} onSaved={onRefresh} />}
                        <HoldingOwner holding={h} onSaved={onRefresh} />
                        {h.isin && (
                          <>
                            <span className="text-slate-300">•</span>
                            <span className="text-slate-400 text-[11px]">{h.isin}</span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>
                </TableCell>

                <TableCell>
                  {h.is_etf || h.etf_profile_id ? (
                    <Badge variant="secondary" className="font-normal text-xs">
                      {h.etf_profile_id ? t("holdingsDesktopTable.etfDecompose") : "ETF"}
                    </Badge>
                  ) : (
                    <Badge variant="outline" className="font-normal text-xs text-slate-600">
                      {t("holdingsDesktopTable.action")}
                    </Badge>
                  )}
                </TableCell>

                <TableCell className="text-right font-mono text-sm font-medium">
                  {h.quantity}
                </TableCell>

                {!hideHoldingValues && (
                  <>
                  <TableCell className="text-right font-mono text-sm">
                    {editingCostId === h.id ? (
                      <div className="flex items-center justify-end gap-1">
                        <Input
                          aria-label={i18n.t("misc.avgCost", { ns: "investments" })}
                          autoFocus
                          type="text"
                          inputMode="decimal"
                          value={costDraft}
                          onChange={(e) => setCostDraft(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === "Enter") saveCost(h)
                            if (e.key === "Escape") setEditingCostId(null)
                          }}
                          className="h-7 w-24 text-right font-mono text-xs"
                          placeholder={`${i18n.t("misc.avgCost", { ns: "investments" })} (${h.currency})`}
                        />
                        <Button variant="ghost" size="sm" className="h-7 w-7 p-0 text-emerald-600" onClick={() => saveCost(h)} title={t("holdingsDesktopTable.enregistrer")}>
                          <Check className="h-4 w-4" />
                        </Button>
                        <Button variant="ghost" size="sm" className="h-7 w-7 p-0 text-slate-400" onClick={() => setEditingCostId(null)} title={t("holdingsDesktopTable.annuler")}>
                          <X className="h-4 w-4" />
                        </Button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => startEditCost(h)}
                        className="group inline-flex items-center gap-1.5 hover:text-slate-900"
                        title={t("holdingsDesktopTable.modifierLePru")}
                      >
                        {h.buy_price_avg ? (
                          <span className="text-slate-700">{formatCurrency(h.buy_price_avg, h.currency)}</span>
                        ) : (
                          <span className="text-amber-600 italic text-xs">{t("holdingsDesktopTable.aRenseigner")}</span>
                        )}
                        <Pencil className="h-3 w-3 text-slate-300 group-hover:text-slate-600" />
                      </button>
                    )}
                  </TableCell>

                  <TableCell className="text-right font-mono text-sm">
                    {h.current_price ? (
                      <div className="flex flex-col items-end">
                        <span className="text-slate-900 font-medium">
                          {formatCurrency(h.current_price_eur || h.current_price)}
                        </span>
                        {h.currency && h.currency !== "EUR" && (
                          <span className="text-[11px] text-slate-400 font-normal">
                            ({formatCurrency(h.current_price, h.quote_currency || h.currency)})
                          </span>
                        )}
                        {h.price_date && (
                          <span
                            className={cn("text-[11px] font-normal", h.price_stale ? "text-amber-600" : "text-slate-400")}
                            title={h.price_stale ? t("holdingsDesktopTable.coursNonRafraichiDernierCours") : t("holdingsDesktopTable.coursDuMarche")}
                          >
                            {h.price_stale ? "⚠ " : ""}{new Date(h.price_date).toLocaleDateString(appLocale())}
                          </span>
                        )}
                      </div>
                    ) : (
                      <span className="text-slate-400 italic text-xs">-</span>
                    )}
                  </TableCell>

                  <TableCell className="text-right font-mono text-sm text-slate-600">
                    {h.total_invested_eur != null ? (
                      <span className="amount-blur">{formatCurrency(h.total_invested_eur)}</span>
                    ) : (
                      <span className="text-slate-400 italic text-xs">-</span>
                    )}
                  </TableCell>

                  <TableCell className="text-right font-mono font-bold text-sm text-slate-900">
                    <span className="amount-blur">{formatCurrency(h.current_value_eur || 0)}</span>
                  </TableCell>

                  <TableCell className="text-right font-mono text-sm font-semibold">
                    {h.gain_eur !== undefined && h.gain_eur !== null ? (
                      <div className="flex flex-col items-end">
                        <span className={`amount-blur ${h.gain_eur >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                          {h.gain_eur >= 0 ? "+" : ""}{formatCurrency(h.gain_eur)}
                        </span>
                        <span className={`text-[11px] font-medium ${h.gain_eur >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                          ({formatRate(h.gain_pct, 2, true)})
                        </span>
                      </div>
                    ) : (
                      <span className="text-slate-400 italic text-xs">-</span>
                    )}
                  </TableCell>

                  <TableCell className="text-right font-mono text-sm">
                    {(h.dividends_received_eur ?? 0) > 0 ? (
                      <div className="flex flex-col items-end">
                        <span className="amount-blur font-semibold text-slate-900">{formatCurrency(h.dividends_received_eur!)}</span>
                        <span className="text-[11px] text-slate-400 font-normal amount-blur">
                          {formatCurrency(h.dividends_12m_eur ?? 0)} sur 12 mois
                        </span>
                      </div>
                    ) : (
                      <span className="text-slate-400 italic text-xs">-</span>
                    )}
                  </TableCell>

                  <TableCell className="text-right font-mono text-sm font-semibold">
                    {h.total_return_eur !== undefined && h.total_return_eur !== null ? (
                      <div className="flex flex-col items-end">
                        <span className={`amount-blur ${h.total_return_eur >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                          {h.total_return_eur >= 0 ? "+" : ""}{formatCurrency(h.total_return_eur)}
                        </span>
                        <span className={`text-[11px] font-medium ${h.total_return_eur >= 0 ? "text-emerald-600" : "text-rose-600"}`}>
                          ({formatRate(h.total_return_pct, 2, true)})
                        </span>
                      </div>
                    ) : (
                      <span className="text-slate-400 italic text-xs">-</span>
                    )}
                  </TableCell>

                  <TableCell className="text-right font-mono text-xs text-slate-500 font-medium">
                    {formatRate(h.weight_pct ?? 0, 1)}
                  </TableCell>
                  </>
                )}

                <TableCell className="text-right">
                  <div className="flex items-center justify-end gap-1">
                    {onAddDividend && (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-8 w-8 p-0 text-slate-500 hover:text-emerald-600"
                        onClick={() => onAddDividend(h)}
                        title={t("holdingsDesktopTable.saisirUnDividende")}
                      >
                        <Coins className="h-4 w-4" />
                      </Button>
                    )}
                    <Button
                      variant="ghost"
                      size="sm"
                      className={cn("h-8 w-8 p-0", h.pays_dividends ? "text-emerald-600 hover:text-emerald-700" : "text-slate-300 hover:text-slate-600")}
                      onClick={() => handleTogglePaysDividends(h)}
                      title={h.pays_dividends ? t("holdingsDesktopTable.titreDistribuantCliquerPourDesactiver") : t("holdingsDesktopTable.marquerCommeTitreDistribuantRappel")}
                    >
                      <CalendarCheck className="h-4 w-4" />
                    </Button>
                    {!h.etf_profile_id && (h.is_etf || h.ticker.startsWith("0P")) && (
                      <Button
                        variant="ghost"
                        size="sm"
                        className="h-8 w-8 p-0 text-slate-500 hover:text-slate-900"
                        onClick={() => handleDecompose(h)}
                        disabled={decomposingId === h.id}
                        title={t("holdingsDesktopTable.decomposerEnLigne")}
                      >
                        <Globe className="h-4 w-4" />
                      </Button>
                    )}
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-8 w-8 p-0 text-slate-400 hover:text-rose-600"
                      onClick={() => handleDelete(h.id, h.asset_name)}
                      title={t("holdingsDesktopTable.supprimerLaPosition")}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
      </div>
    </>
  )
}
