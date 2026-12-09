/// <reference types="node" />
// Chaque route appelée par lib/api/<domaine>.ts doit exister côté backend (snapshot OpenAPI tenu à jour par
// le test backend test_openapi_routes.py) : une route supprimée ou renommée côté back casse ce test.
import { readFileSync } from "node:fs"
import { resolve } from "node:path"
import { recordRequests } from "@/test/support/recordRequests"

// Vitest tourne depuis frontend/ (npm test, make test-front, CI)
const SNAPSHOT = resolve(process.cwd(), "../backend/tests/snapshots/openapi_routes.json")
const ID = 7

/** « GET /accounts/{account_id} » → « GET /accounts/{} ». */
const normalizeBackend = (route: string) => route.replace(/\{[^}]+\}/g, "{}")
/** « /accounts/7 » → « /accounts/{} » (les identifiants passés valent tous `ID`). */
const normalizeCalled = (method: string, path: string) =>
  `${method} ${path
    .split("/")
    .map((segment) => (segment === String(ID) ? "{}" : segment))
    .join("/")}`

const modules = import.meta.glob<Record<string, unknown>>(["/src/lib/api/*.ts", "!/src/lib/api/types.ts"], { eager: true })
const backendRoutes = new Set((JSON.parse(readFileSync(SNAPSHOT, "utf8")) as string[]).map(normalizeBackend))

// Écarts connus (bugs signalés, non corrigés) : à retirer d'ici quand la route est corrigée.
// Connexion bancaire : le backend est écrit en parallèle (branche à part) ; retirer cette entrée quand le snapshot les contient.
const KNOWN_MISSING: Record<string, string[]> = {
  "/src/lib/api/banking.ts": [
    "GET /banking/settings", "PUT /banking/settings", "GET /banking/aspsps", "POST /banking/authorize", "POST /banking/sessions",
    "GET /banking/sessions", "DELETE /banking/sessions/{}", "GET /banking/links", "PUT /banking/links/{}", "DELETE /banking/links/{}",
    "POST /banking/links/{}/sync",
  ],
}

describe("lib/api : routes existantes côté backend", () => {
  it("couvre les douze domaines", () => {
    expect(Object.keys(modules).sort()).toEqual(
      ["accounts", "analytics", "banking", "classement", "investments", "loans", "monthReview", "recurring", "reimbursements", "savings", "settings", "transactions"].map((d) => `/src/lib/api/${d}.ts`),
    )
  })

  it.each(Object.entries(modules))("%s", async (file, module) => {
    const called: string[] = []
    for (const fn of Object.values(module)) {
      const requests = recordRequests()
      // Paramètres obligatoires = identifiants (puis corps) ; la query facultative reste vide
      await (fn as (...args: unknown[]) => Promise<unknown>)(...Array((fn as () => unknown).length).fill(ID))
      called.push(...requests.map((r) => normalizeCalled(r.method, r.path)))
    }

    expect(called.length).toBeGreaterThan(0)
    expect(called.filter((route) => !backendRoutes.has(route))).toEqual(KNOWN_MISSING[file] ?? [])
  })
})
