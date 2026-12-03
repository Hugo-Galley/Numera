/**
 * Garde-fou des styles de graphiques : une seule source pour le style des infobulles
 * (`TOOLTIP_STYLE`, `lib/chartTooltip.ts`), les palettes et nuanciers (`lib/chartPalette.ts`) et
 * les couleurs nommées des graphiques (`CHART_COLORS`). Les couleurs hexadécimales en dur hors de ces
 * fichiers sont plafonnées (cliquet : ne jamais augmenter `MAX_HEX`).
 */
const sources = import.meta.glob<string>(["/src/**/*.ts", "/src/**/*.tsx"], { query: "?raw", import: "default", eager: true })
const screens = Object.entries(sources).filter(([path]) =>
  !path.startsWith("/src/test/") && !path.startsWith("/src/components/ui/") && path !== "/src/lib/chartPalette.ts")

const HEX = /#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b/g
/** Relevé du 2026-12-03 (215 sur main avant ce lot) ; les restants sont surtout des couleurs de repli et des dégradés. */
const MAX_HEX = 49

const where = (path: string, code: string, index: number) => `${path}:${code.slice(0, index).split("\n").length}`

describe("styles des graphiques", () => {
  it("le garde-fou lit bien les sources", () => {
    expect(screens.length).toBeGreaterThan(150)
  })

  it("aucun style d'infobulle recopié : `contentStyle={TOOLTIP_STYLE}`", () => {
    const offenders = screens.flatMap(([path, code]) => [...code.matchAll(/contentStyle=\{\{/g)].map((m) => where(path, code, m.index ?? 0)))
    expect(offenders).toEqual([])
  })

  it("aucune palette (liste de 3 couleurs ou plus) hors de lib/chartPalette.ts", () => {
    const offenders = screens.flatMap(([path, code]) =>
      [...code.matchAll(/\[(?:\s*(?:\{[^}]*)?["']#[0-9a-fA-F]{3,6}["'][^\]]*?){3,}\]/g)].map((m) => where(path, code, m.index ?? 0)))
    expect(offenders).toEqual([])
  })

  it(`couleurs hexadécimales en dur plafonnées`, () => {
    const found = screens.flatMap(([path, code]) => [...code.matchAll(HEX)].map((m) => `${where(path, code, m.index ?? 0)} ${m[0]}`))
    expect(found.length, found.join("\n")).toBeLessThanOrEqual(MAX_HEX)
  })
})
