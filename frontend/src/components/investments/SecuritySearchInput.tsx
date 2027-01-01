import type { MarketAsset } from "./types"
import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { cn, formatCurrency } from "@/lib/utils"
import React, { useState, useEffect, useId, useRef } from "react"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Badge } from "@/components/ui/badge"
import { CompanyLogo } from "@/components/ui/CompanyLogo"
import { Search, CheckCircle2, AlertCircle, RefreshCw, X } from "lucide-react"
import { getMarketSearch, getMarketValidate } from "@/lib/api/investments"
import { useCombobox } from "@/hooks/useCombobox"
import { FOCUS_RING } from "@/lib/a11y"
import { logger } from "@/lib/logger"

export interface SelectedAsset {
  symbol: string
  name: string
  isin?: string | null
  type?: string
  currency?: string
  price?: number | null
  price_eur?: number | null
  etf_profile_id?: number | null
}

interface SecuritySearchInputProps {
  ticker: string
  isin?: string
  name?: string
  unitPrice?: string
  onSelectAsset: (asset: SelectedAsset) => void
  onChangeTicker: (ticker: string) => void
  onChangeIsin?: (isin: string) => void
  onChangeName?: (name: string) => void
  className?: string
}

export function SecuritySearchInput({
  ticker,
  isin,
  name,
  onSelectAsset,
  onChangeTicker,
  onChangeIsin,
  className = "",
}: SecuritySearchInputProps) {
  const { t } = useTranslation("investments")
  const [query, setQuery] = useState("")
  const [results, setResults] = useState<MarketAsset[]>([])
  const [isSearching, setIsSearching] = useState(false)
  const [isOpen, setIsOpen] = useState(false)

  // Validation state
  const [isValidating, setIsValidating] = useState(false)
  const [validationInfo, setValidationInfo] = useState<{
    valid: boolean
    name?: string | null
    symbol?: string | null
    isin?: string | null
    price?: number | null
    price_eur?: number | null
    currency?: string | null
    type?: string | null
  } | null>(null)

  const [manualOpen, setManualOpen] = useState(false)
  const manualId = useId()
  const codes = [ticker, isin].filter(Boolean).join(" · ")

  const dropdownRef = useRef<HTMLDivElement>(null)

  // Debounced search on query change
  useEffect(() => {
    if (!query.trim() || query.length < 2) {
      setResults([])
      setIsOpen(false)
      return
    }

    // Une frappe suivante annule la recherche en cours : sa réponse, même tardive, est ignorée
    let cancelled = false
    const timer = setTimeout(async () => {
      setIsSearching(true)
      try {
        const res = await getMarketSearch(`?q=${encodeURIComponent(query)}`)
        if (cancelled) return
        setResults(res || [])
        setIsOpen(true)
      } catch (err) {
        if (!cancelled) logger.error("Market search error:", err)
      } finally {
        if (!cancelled) setIsSearching(false)
      }
    }, 280)

    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [query])

  // Click outside to close dropdown
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false)
      }
    }
    document.addEventListener("mousedown", handleClickOutside)
    return () => document.removeEventListener("mousedown", handleClickOutside)
  }, [])

  // Auto-validate ticker or ISIN when ticker or isin changes
  useEffect(() => {
    const symbolToValidate = ticker?.trim() || isin?.trim()
    if (!symbolToValidate || symbolToValidate.length < 2) {
      setValidationInfo(null)
      return
    }

    let isMounted = true
    const timer = setTimeout(async () => {
      setIsValidating(true)
      try {
        const res = await getMarketValidate(`?symbol_or_isin=${encodeURIComponent(symbolToValidate)}`)
        if (isMounted) {
          setValidationInfo(res)
        }
      } catch {
        if (isMounted) {
          setValidationInfo({ valid: false, symbol: symbolToValidate })
        }
      } finally {
        if (isMounted) {
          setIsValidating(false)
        }
      }
    }, 400)

    return () => {
      isMounted = false
      clearTimeout(timer)
    }
  }, [ticker, isin])

  const handleSelect = (asset: MarketAsset) => {
    setIsOpen(false)
    setQuery("")
    onSelectAsset({
      symbol: asset.symbol,
      name: asset.name,
      isin: asset.isin,
      type: asset.type,
      currency: asset.currency,
      price: asset.price,
      price_eur: asset.price_eur,
      etf_profile_id: asset.etf_profile_id,
    })
  }

  const combobox = useCombobox({ items: results, open: isOpen, onSelect: handleSelect, onClose: () => setIsOpen(false) })

  return (
    <div className={`space-y-3 ${className}`} ref={dropdownRef}>
      {/* 1. Main Autocomplete Search Bar */}
      <div className="relative">
        <Label htmlFor="asset-search" className="text-xs font-semibold text-slate-700 flex items-center justify-between">
          <span>{t("securitySearchInput.rechercheParTitreTickerOu")}</span>
          {isSearching && (
            <span className="flex items-center gap-1 text-[0.6875rem] text-slate-400 font-normal">
              <RefreshCw className="h-3 w-3 animate-spin" /> {t("securitySearchInput.recherche")}
            </span>
          )}
        </Label>
        <div className="relative mt-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input
            id="asset-search"
            {...combobox.inputProps}
            placeholder={t("securitySearchInput.appleAaplCw8PaFr0010315770")}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onFocus={() => {
              if (results.length > 0) setIsOpen(true)
            }}
            className="h-11 pl-9 pr-10 bg-white border-slate-200 text-base shadow-2xs sm:h-9 sm:pr-8 sm:text-xs"
          />
          {query && (
            <button
              type="button"
              onClick={() => {
                setQuery("")
                setResults([])
                setIsOpen(false)
              }}
              className="absolute right-0 top-1/2 flex h-11 w-10 -translate-y-1/2 items-center justify-center text-slate-400 hover:text-slate-600 sm:right-2.5 sm:h-auto sm:w-auto"
              aria-label={t("shared.effacerLaRecherche")}
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        {/* Dropdown Results */}
        {isOpen && results.length > 0 && (
          <div {...combobox.listboxProps} aria-label={t("securitySearchInput.rechercheParTitreTickerOu")} className="absolute z-50 w-full mt-1.5 bg-white border border-slate-200 rounded-xl shadow-xl max-h-60 overflow-y-auto divide-y divide-slate-100">
            {results.map((asset, idx) => (
              <div
                key={`${asset.symbol}-${asset.isin ?? idx}`}
                {...combobox.optionProps(idx)}
                className={cn("flex min-h-12 cursor-pointer items-center justify-between gap-2 p-2.5 text-xs transition-colors hover:bg-slate-50", combobox.isActive(idx) && "bg-slate-100")}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <CompanyLogo
                    ticker={asset.symbol}
                    name={asset.name}
                    isin={asset.isin ?? undefined}
                    className="h-7 w-7 rounded-md shrink-0 shadow-2xs"
                  />
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-x-1.5">
                      <span className="font-bold text-slate-900">{asset.symbol}</span>
                      {asset.isin && (
                        <span className="text-[0.6875rem] text-slate-400 font-mono">({asset.isin})</span>
                      )}
                    </div>
                    <p className="text-slate-500 text-[0.6875rem] truncate max-w-[12.5rem] sm:max-w-[16.25rem]">{asset.name}</p>
                  </div>
                </div>
                <div className="text-right shrink-0 flex flex-col items-end gap-0.5">
                  <Badge variant="secondary" className="text-[0.6875rem] px-1.5 py-0 h-5">
                    {asset.type === "ETF" ? "ETF" : t("shared.action")}
                  </Badge>
                  {asset.exchange && (
                    <span className="text-[0.6875rem] text-slate-400 uppercase">{asset.exchange}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 2. Ticker et ISIN : remplis par la recherche, saisis à la main seulement si besoin */}
      <button
        type="button"
        aria-expanded={manualOpen}
        aria-controls={manualId}
        onClick={() => setManualOpen(!manualOpen)}
        className={cn("flex max-w-full flex-wrap items-center gap-x-2 rounded-sm text-left text-xs text-slate-600 max-sm:min-h-10", FOCUS_RING)}
      >
        <span className="font-medium underline underline-offset-2">{t("securitySearchInput.saisieManuelle")}</span>
        {!manualOpen && codes && <span className="font-mono text-[0.6875rem] text-slate-500">{codes}</span>}
      </button>
      {manualOpen && (
        <div id={manualId} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="grid gap-1">
            <Label htmlFor="sec-ticker" className="text-xs text-slate-500 font-medium">
              {t("securitySearchInput.tickerCode")}
            </Label>
            <div className="relative">
              <Input
                id="sec-ticker"
                placeholder={t("securitySearchInput.exCw8Pa")}
                value={ticker}
                onChange={(e) => onChangeTicker(e.target.value.toUpperCase())}
                className="h-11 bg-white uppercase font-mono text-base pr-8 border-slate-200 sm:h-9 sm:text-xs sm:pr-7"
              />
              {ticker && (
                <div className="absolute right-2.5 top-1/2 -translate-y-1/2">
                  <CompanyLogo ticker={ticker} name={name} isin={isin} className="h-4 w-4 rounded-xs shrink-0" />
                </div>
              )}
            </div>
          </div>

          <div className="grid gap-1">
            <Label htmlFor="sec-isin" className="text-xs text-slate-500 font-medium">
              {t("securitySearchInput.codeIsin")}
            </Label>
            <Input
              id="sec-isin"
              placeholder={t("securitySearchInput.exFr0010315770")}
              value={isin || ""}
              onChange={(e) => onChangeIsin && onChangeIsin(e.target.value.toUpperCase())}
              className="h-11 bg-white uppercase font-mono text-base border-slate-200 sm:h-9 sm:text-xs"
            />
          </div>
        </div>
      )}

      {/* 3. Live Verification Status ("Pour savoir si c'est ok ou pas") */}
      {(ticker || isin) && (
        <div className="mt-1">
          {isValidating ? (
            <div className="flex items-center gap-2 p-2 rounded-lg bg-slate-50 border border-slate-200 text-slate-500 text-xs">
              <RefreshCw className="h-3.5 w-3.5 animate-spin text-slate-400" />
              <span>{t("securitySearchInput.verificationDeLActifSur")}</span>
            </div>
          ) : validationInfo?.valid ? (
            <div className="flex items-center justify-between p-2.5 rounded-lg bg-emerald-50/70 border border-emerald-200 text-xs">
              <div className="flex items-center gap-2.5 min-w-0">
                <CompanyLogo
                  ticker={validationInfo.symbol || ticker}
                  name={validationInfo.name || name}
                  isin={validationInfo.isin || isin}
                  className="h-6 w-6 rounded-md shadow-2xs shrink-0"
                />
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                    <span className="font-bold text-emerald-900 truncate">
                      {validationInfo.name || validationInfo.symbol}
                    </span>
                    <Badge className="bg-emerald-600 hover:bg-emerald-600 text-white text-[0.6875rem] px-1 py-0 h-5">
                      {t("securitySearchInput.reconnu")}
                    </Badge>
                  </div>
                  <div className="text-[0.6875rem] text-emerald-700/80 flex flex-wrap items-center gap-x-2 mt-0.5">
                    <span className="font-mono font-medium">{validationInfo.symbol}</span>
                    {validationInfo.price_eur != null && (
                      <>
                        <span>•</span>
                        <span>{i18n.t("misc.priceLabel", { ns: "investments", price: formatCurrency(validationInfo.price_eur) })}</span>
                      </>
                    )}
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <div className="flex items-center justify-between p-2.5 rounded-lg bg-amber-50/60 border border-amber-200/80 text-xs text-amber-900">
              <div className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 text-amber-500 shrink-0" />
                <span>
                  {t("securitySearchInput.actifNonCoteEnDirect")}
                </span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
