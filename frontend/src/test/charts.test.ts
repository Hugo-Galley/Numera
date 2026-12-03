/**
 * Garde-fou : chaque graphique Recharts a une alternative texte. Il passe par `ChartContainer`
 * (`components/analytics/ChartContainer.tsx`), qui pose `role="figure"` et `aria-label`, au lieu d'un
 * `ResponsiveContainer` nu ; un graphique purement décoratif (sparkline, barre doublant un chiffre
 * affiché) le dit avec `decorative`. Recharts 3 active déjà `accessibilityLayer` (navigation au
 * clavier dans le graphique) par défaut : ne jamais le désactiver.
 */
const sources = import.meta.glob<string>("/src/**/*.tsx", { query: "?raw", import: "default", eager: true })
const screens = Object.entries(sources).filter(([path]) => !path.startsWith("/src/test/") && path !== "/src/components/analytics/ChartContainer.tsx")

describe("graphiques accessibles", () => {
  it("le garde-fou lit bien les sources", () => {
    expect(screens.length).toBeGreaterThan(150)
  })

  it("aucun ResponsiveContainer nu : tout graphique passe par ChartContainer", () => {
    expect(screens.filter(([, code]) => /<ResponsiveContainer\b/.test(code)).map(([path]) => path)).toEqual([])
  })

  it("chaque ChartContainer porte un libellé ou se déclare décoratif", () => {
    const offenders = screens.flatMap(([path, code]) =>
      [...code.matchAll(/<ChartContainer\b([^>]*)>/g)]
        .filter((m) => !/\blabel=|\bdecorative\b/.test(m[1]))
        .map((m) => `${path}:${code.slice(0, m.index).split("\n").length}`),
    )
    expect(offenders).toEqual([])
  })

  it("accessibilityLayer n'est jamais désactivé", () => {
    expect(screens.filter(([, code]) => /accessibilityLayer=\{false\}/.test(code)).map(([path]) => path)).toEqual([])
  })
})
