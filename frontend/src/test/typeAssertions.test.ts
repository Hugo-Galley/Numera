/**
 * Garde-fou à cliquet : les assertions de type `x as T` ne doivent pas revenir. Une chaîne venue d'un
 * composant passe par `isOneOf` (`lib/guards.ts`) ; une donnée libre par `unknown` + garde de type.
 * Restent tolérées les conversions d'API du navigateur (WebAuthn, `Node`, `CSSProperties`, `navigator`)
 * et quelques cas listés ci-dessous. Une assertion retirée fait baisser `MAX` : ne jamais l'augmenter.
 */
const sources = import.meta.glob<string>(["/src/**/*.ts", "/src/**/*.tsx"], { query: "?raw", import: "default", eager: true })

/** Relevé du 2026-12-03 (59 avant le passage à `isOneOf`). */
const MAX = 37

/** `as T` hors `as const`, alias d'import (`import { X as Y }`, `import * as`) et commentaires. */
const ASSERTION = /(?<![\w.])as\s+(?!const\b)[A-Za-z_({[]/

function assertions(): string[] {
  return Object.entries(sources)
    .filter(([path]) => !path.startsWith("/src/test/") && !path.startsWith("/src/components/ui/") && !path.startsWith("/src/lib/api/generated/"))
    .flatMap(([path, code]) =>
      code.split("\n").flatMap((line, i) => {
        const trimmed = line.trim()
        if (trimmed.startsWith("import ") || trimmed.startsWith("export {") || trimmed.startsWith("//") || trimmed.startsWith("*")) return []
        const withoutStrings = line.replace(/(["'`])(?:\\.|(?!\1).)*\1/g, '""')
        return ASSERTION.test(withoutStrings) && /[)\]}\w]\s+as\s/.test(withoutStrings) ? [`${path}:${i + 1}`] : []
      }),
    )
}

describe("assertions de type", () => {
  it("le garde-fou lit bien les sources", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(150)
  })

  it(`pas plus d'assertions \`as\` qu'au dernier relevé`, () => {
    const found = assertions()
    expect(found.length, found.join("\n")).toBeLessThanOrEqual(MAX)
  })
})
