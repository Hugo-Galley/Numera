import { useEffect, useMemo, useState } from "react"
import { useSearchParams } from "react-router-dom"
import { monthName, monthShort } from "@/i18n/locale"
import { isOneOf } from "@/lib/guards"
import { logger } from "@/lib/logger"
import { VIEWS, type SpendingColumn, type SpendingTotals, type SpendingView } from "./types"

/**
 * État commun des vues de dépenses : vue et année portées par l'URL (`?vue=annees`, `?year=`), chargement, colonnes.
 * `fetcher` : fonction stable de `lib/api` ; `filters` : autres paramètres de la requête (« search=mcdo »).
 */
export function useSpending<T extends SpendingTotals>(fetcher: (query: string) => Promise<T>, filters = "") {
  const [params, setParams] = useSearchParams()
  const vue = params.get("vue")
  const view: SpendingView = isOneOf(VIEWS, vue) ? vue : "mois"
  const requested = /^20\d\d$/.test(params.get("year") ?? "") ? params.get("year") : null

  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)

  const query = [requested && `year=${requested}`, filters].filter(Boolean).join("&")
  useEffect(() => {
    let cancelled = false
    async function load() {
      setLoading(true)
      setFailed(false)
      try {
        const res = await fetcher(query && `?${query}`)
        if (!cancelled) setData(res)
      } catch (error) {
        if (cancelled) return
        logger.error("Spending load error:", error)
        setFailed(true)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => { cancelled = true }
  }, [fetcher, query, attempt])

  const show = (vue: SpendingView, year: number | null) =>
    setParams((prev) => {
      const p = new URLSearchParams(prev)
      if (vue === "mois") p.delete("vue")
      else p.set("vue", vue)
      if (year === null) p.delete("year")
      else p.set("year", String(year))
      return p
    })

  const columns = useMemo<SpendingColumn[]>(() => {
    if (!data) return []
    const { current, year } = data
    if (view === "annees") {
      return data.years.map((y, index) => ({ index, label: String(y), fullLabel: String(y), current: y === current.year }))
    }
    return data.month_totals.map((_, index) => ({
      index,
      label: monthShort(index + 1),
      fullLabel: `${monthName(index + 1)} ${year}`,
      current: year === current.year && index + 1 === current.month,
    }))
  }, [data, view])

  return {
    data, loading, failed, view, columns, show,
    year: requested ? Number(requested) : data?.year,
    retry: () => setAttempt((n) => n + 1),
  }
}
