/**
 * Garde-fou : pas de texte sous 0.6875rem (11 px à la taille normale, règle de `frontend/src/CLAUDE.md`), ni en
 * classe Tailwind arbitraire (`text-[0.6rem]`), ni en taille de police d'un graphique (`fontSize: "0.6rem"`).
 * Toujours en rem : un texte en pixels ne suivrait pas l'affichage compact sur ordinateur (`styles.css`).
 */
const sources = import.meta.glob<string>(["/src/**/*.tsx", "/src/**/*.ts", "/src/**/*.css"], { query: "?raw", import: "default", eager: true })

const MIN_PX = 11

/** Taille en pixels d'une valeur CSS (`10px`, `0.6rem`) ; `null` si l'unité n'est pas absolue. */
function px(value: string, unit: string): number {
  return unit === "rem" || unit === "em" ? Number(value) * 16 : Number(value)
}

const PATTERNS: { re: RegExp; size: (m: RegExpExecArray) => number }[] = [
  { re: /text-\[(\d+(?:\.\d+)?)(px|rem|em)\]/g, size: (m) => px(m[1], m[2]) },
  { re: /fontSize[=:]\s*\{?\s*["']?(\d+(?:\.\d+)?)(px|rem|em)?["']?/g, size: (m) => px(m[1], m[2] ?? "px") },
  { re: /font-size:\s*(\d+(?:\.\d+)?)(px|rem|em)/g, size: (m) => px(m[1], m[2]) },
]

describe("taille de texte minimale", () => {
  it("le garde-fou lit bien les sources", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(150)
  })

  it(`aucun texte sous ${MIN_PX} px dans les écrans`, () => {
    const offenders = Object.entries(sources)
      .filter(([path]) => !path.startsWith("/src/test/"))
      .flatMap(([path, code]) =>
        code.split("\n").flatMap((line, i) =>
          PATTERNS.flatMap(({ re, size }) =>
            [...line.matchAll(re)].filter((m) => size(m as RegExpExecArray) < MIN_PX).map((m) => `${path}:${i + 1} ${m[0]}`),
          ),
        ),
      )
    expect(offenders).toEqual([])
  })

  it("aucun texte figé en pixels", () => {
    // Treemap : taille choisie d'après la largeur de la case, en pixels elle aussi
    const EXEMPT = "/src/components/analytics/AllocationTreemap.tsx"
    const FROZEN = /text-\[\d+(?:\.\d+)?px\]|fontSize[=:]\s*\{?\s*["']?\d+(?:\.\d+)?(?:px)?["']?(?=[\s,}>]|$)/g
    const offenders = Object.entries(sources)
      .filter(([path]) => !path.startsWith("/src/test/") && path !== EXEMPT)
      .flatMap(([path, code]) => code.split("\n").flatMap((line, i) => [...line.matchAll(FROZEN)].map((m) => `${path}:${i + 1} ${m[0]}`)))
    expect(offenders).toEqual([])
  })
})
