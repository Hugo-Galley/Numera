/**
 * Garde-fou : un montant abrégé ou un pourcentage ne se compose pas à la main (« 45k€ », « ${v}% »),
 * il passe par `formatCompactCurrency` / `formatRate` (lib/utils.ts), pour un rendu identique partout
 * et propre à la langue (« 45 k€ », « 21,9 % » en français, « €45k », « 21.9% » en anglais).
 */
const sources = import.meta.glob<string>(["/src/**/*.tsx", "/src/**/*.ts"], { query: "?raw", import: "default", eager: true })

/**
 * « k€ » écrit en dur, nombre interpolé suivi de « % » ou « € » dans un texte (pas une largeur CSS),
 * `toFixed()` suivi d'une devise ou d'un « % » / « € », montant formaté par un `Intl.NumberFormat`
 * en devise hors de `lib/utils.ts`, unité de parts écrite en dur après un nombre (« 3.5p », « 2 parts »).
 */
const HAND_MADE = [
  /k€/, /\}%\s*</, /\} ?%`/, /\} ?€`/,
  /toFixed\(\d\)\}?\s*\{?\s*\$?\{?[\w.?]*\.(currency|quote_currency)\b/,
  /toFixed\(\d\)\}?\s*[%€]/,
  /Intl\.NumberFormat\([^{]*\{[^}]*style:\s*["']currency/,
  /toFixed\(\d\)\}?p\)/, /toFixed\(\d\)\}\s*parts\b/,
]

describe("formats de nombres", () => {
  it("le garde-fou lit bien les sources", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(150)
  })

  it("chaque motif attrape bien le contournement qu'il vise", () => {
    const caught = (line: string) => HAND_MADE.some((re) => re.test(line))
    expect(caught("{h.buy_price_avg.toFixed(2)} {h.currency}")).toBe(true)
    expect(caught("`${row.current_price.toFixed(2)} ${row.currency}`")).toBe(true)
    expect(caught("new Intl.NumberFormat(appLocale(), { style: \"currency\", currency: \"EUR\" })")).toBe(true)
    expect(caught("` (~${(tx.amount / tx.unit_price).toFixed(2)}p)`")).toBe(true)
    expect(caught("~ {(a / b).toFixed(4)} parts")).toBe(true)
    expect(caught("{formatCurrency(h.buy_price_avg, h.currency)}")).toBe(false)
  })

  it("aucun montant abrégé ni pourcentage composé à la main dans les écrans", () => {
    const offenders = Object.entries(sources)
      .filter(([path]) => !path.startsWith("/src/test/") && path !== "/src/lib/utils.ts" && path !== "/src/lib/privacyScanner.ts")
      .flatMap(([path, code]) =>
        code
          .split("\n")
          .map((line, i) => ({ line, at: `${path}:${i + 1}` }))
          .filter(({ line }) => HAND_MADE.some((re) => re.test(line)) && !/(width|height|left|top|translate)\s*:|translateX/.test(line))
          .map(({ at }) => at),
      )
    expect(offenders).toEqual([])
  })
})
