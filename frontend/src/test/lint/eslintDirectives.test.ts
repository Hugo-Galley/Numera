/**
 * Garde-fou (équivalent de `eslint-comments/require-description`) : toute directive `eslint-disable` porte son motif
 * après `--` (syntaxe ESLint : `// eslint-disable-next-line règle -- pourquoi`). Une directive devenue inutile est
 * signalée par ESLint lui-même (`linterOptions.reportUnusedDisableDirectives: "error"`, eslint.config.js).
 */
const sources = {
  ...import.meta.glob<string>("/src/**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true }),
  ...import.meta.glob<string>("/e2e/**/*.ts", { query: "?raw", import: "default", eager: true }),
}

const DIRECTIVE = /(?:\/\/|\/\*)\s*eslint-(?:disable|enable)(?:-next-line|-line)?\b[^\n]*/g
// Fichiers générés (openapi-typescript) : jamais modifiés à la main
const GENERATED = "/src/lib/api/generated/"

function directivesWithoutReason(code: string): string[] {
  return [...code.matchAll(DIRECTIVE)].map((m) => m[0]).filter((d) => !/\s--\s+\S/.test(d) && !/eslint-enable/.test(d))
}

describe("directives eslint-disable", () => {
  it("le garde-fou lit bien les sources", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(200)
  })

  it("reconnaît une directive sans motif et accepte une directive motivée", () => {
    expect(directivesWithoutReason("// eslint-disable-next-line react-hooks/exhaustive-deps\nf()")).toHaveLength(1)
    expect(directivesWithoutReason("/* eslint-disable no-console */")).toHaveLength(1)
    expect(directivesWithoutReason("// eslint-disable-next-line no-console -- sortie du script CLI")).toEqual([])
    expect(directivesWithoutReason("const s = 'pas une directive'")).toEqual([])
  })

  it("aucune directive sans motif écrit", () => {
    const offenders = Object.entries(sources)
      .filter(([path]) => !path.startsWith(GENERATED) && !path.endsWith("/eslintDirectives.test.ts"))
      .flatMap(([path, code]) => directivesWithoutReason(code).map((d) => `${path}: ${d.trim()}`))
    expect(offenders).toEqual([])
  })
})
