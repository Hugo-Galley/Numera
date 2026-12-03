/** Garde-fou : les écrans passent par les fonctions de lib/api/<domaine>.ts, jamais par `api.get(...)`, `apiFetch(...)`
 * ou un `fetch(...)` brut (qui perdrait le jeton, son renouvellement, la langue, le cache et la gestion des erreurs). */
const sources = import.meta.glob<string>("/src/**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true })

const DIRECT_CALLS = [
  /\bapi\s*\.\s*(get|post|put|patch|delete|upload|download)\b/,
  /\bapiFetch\s*\(/,
  /(?<![\w.$])fetch\s*\(/, // `fetch(` global ; pas `refetch(` ni `obj.fetch(`
]

/** Fichiers autorisés à appeler `fetch` eux-mêmes, chacun pour une raison précise. */
const ALLOWED: Record<string, string> = {
  // Connexion : avant toute session. Il faut lire le statut brut (401 mauvais mot de passe, 429 limiteur, réponse
  // `mfa_token` du second facteur) sans que lib/api ne redirige vers /login ni ne tente de renouveler un jeton.
  "/src/pages/Login.tsx": "connexion",
  // Passkeys (WebAuthn) : mêmes contraintes que la connexion pour /auth/passkey/login/*, et le corps des options
  // doit être relu tel quel par le navigateur.
  "/src/lib/passkey.ts": "passkeys",
}

const isAppSource = (path: string) =>
  !path.startsWith("/src/test/") && !path.startsWith("/src/lib/api/") && path !== "/src/lib/api.ts"

describe("appels API", () => {
  it("le garde-fou lit bien les sources", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(200)
  })

  it("aucun appel direct à api.*, apiFetch ou fetch hors de lib/api/ et lib/api.ts", () => {
    const offenders = Object.entries(sources)
      .filter(([path]) => isAppSource(path) && !(path in ALLOWED))
      .filter(([, code]) => DIRECT_CALLS.some((pattern) => pattern.test(code)))
      .map(([path]) => path)
    expect(offenders).toEqual([])
  })

  it("la liste blanche ne garde que des fichiers qui appellent encore fetch", () => {
    const stale = Object.keys(ALLOWED).filter((path) => !sources[path] || !DIRECT_CALLS[2].test(sources[path]))
    expect(stale).toEqual([])
  })
})
