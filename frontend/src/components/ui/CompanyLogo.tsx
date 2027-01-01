import { useState, type ReactNode } from "react"
import i18n from "i18next"
import { useSecurityLogo } from "@/hooks/useSecurityLogo"
import { API_BASE } from "@/lib/api"

/** URL d'un logo servi par le backend : choisi (`si:claude`, `file:<hash>.png`) ou logo d'un titre (`co:<empreinte>`). */
export function logoUrl(ref: string): string {
  return `${API_BASE}/logos/img/${ref}`
}

const CRYPTO_PAIR = /^([A-Z0-9]{2,10})-(EUR|USD|USDT|USDC|GBP|CHF|BTC|ETH)$/

/** Symbole d'une paire crypto de Yahoo (`BTC-EUR` → `BTC`), sinon null. */
function cryptoSymbol(ticker?: string): string | null {
  return (ticker || "").trim().toUpperCase().match(CRYPTO_PAIR)?.[1] ?? null
}

function getInitials(name?: string, ticker?: string): string {
  const crypto = cryptoSymbol(ticker)
  if (crypto) return crypto.slice(0, 4)
  if (ticker && ticker.length <= 4 && !ticker.includes(".")) {
    return ticker.slice(0, 3).toUpperCase()
  }
  if (name) {
    const parts = name.trim().split(/\s+/)
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase()
    }
    return name.slice(0, 2).toUpperCase()
  }
  if (ticker) {
    return ticker.slice(0, 2).toUpperCase()
  }
  return "•"
}

interface CompanyLogoProps {
  ticker?: string
  name?: string
  isin?: string | null
  /** Logo choisi manuellement : prioritaire sur le logo du titre, cherché par le backend. */
  logo?: string | null
  className?: string
  alt?: string
  /** Logo posé à côté du nom qu'il illustre : `alt=""`, pour ne pas annoncer le nom deux fois. */
  decorative?: boolean
  /** Rendu quand aucune image ne charge, à la place des initiales (ex. icône d'origine de l'appelant). */
  fallback?: ReactNode
}

// Adresses déjà en échec pendant la session : un composant remonté (liste de résultats rafraîchie)
// ne retente pas une image cassée et garde directement son repli.
const failedUrls = new Set<string>()

export function CompanyLogo({ ticker, name, isin, logo, className = "h-7 w-7", alt, decorative = false, fallback }: CompanyLogoProps) {
  const securityLogo = useSecurityLogo(!logo, ticker, name, isin)
  const ref = logo || securityLogo
  const url = ref ? logoUrl(ref) : null
  const [failedUrl, setFailedUrl] = useState<string | null>(null)

  if (!url || url === failedUrl || failedUrls.has(url)) {
    if (fallback !== undefined) return <>{fallback}</>
    const initials = getInitials(name, ticker)
    return (
      <div
        className={`flex items-center justify-center font-bold text-[0.6875rem] tracking-tight bg-slate-100 text-slate-700 rounded-md border border-slate-200 select-none shrink-0 ${className}`}
        title={decorative ? undefined : name || ticker}
        aria-hidden={decorative || undefined}
      >
        {initials}
      </div>
    )
  }

  return (
    <div className={`relative flex items-center justify-center rounded-md overflow-hidden bg-white border border-slate-100 shrink-0 ${className}`}>
      <img
        key={url}
        src={url}
        alt={decorative ? "" : alt || name || ticker || i18n.t("labels.companyLogo", { ns: "common" })}
        className="w-full h-full object-contain p-0.5"
        onError={() => {
          failedUrls.add(url)
          setFailedUrl(url)
        }}
      />
    </div>
  )
}
