import { test, expect } from "../fixtures"
import { API, apiToken } from "./support"

// Base vierge (aucun compte) : seul endroit où le premier lancement est observable de bout en bout.
test("premier lancement : l'assistant mène au premier compte et l'état est gardé côté serveur", async ({ page, request }) => {
  const headers = { Authorization: `Bearer ${await apiToken(request)}` }
  await request.put(`${API}/onboarding`, { headers, data: { status: "pending" } })

  await page.goto("/")
  await expect(page).toHaveURL(/\/onboarding/)
  await expect(page.getByRole("heading", { level: 1, name: "Bienvenue dans Numera" })).toBeVisible()

  // Étape 1 : on décoche les investissements, ils disparaissent du menu une fois l'assistant fini
  await page.getByRole("checkbox", { name: /Investissements/ }).uncheck()
  await page.getByRole("button", { name: "Continuer" }).click()
  // Étape 2 : jeu de catégories
  await page.getByRole("radio", { name: /Minimal/ }).check()
  await page.getByRole("button", { name: "Appliquer et continuer" }).click()
  // Étape 3 : premier compte
  await page.getByLabel("Nom du compte").fill("Compte E2E onboarding")
  await page.getByRole("button", { name: "Créer le compte" }).click()
  await expect(page.getByRole("status").filter({ hasText: "Compte E2E onboarding" })).toBeVisible()
  await page.getByRole("button", { name: "Continuer" }).click()
  // Étape 4 : orientation vers l'import existant
  await expect(page.getByRole("link", { name: "Ouvrir l'import" })).toHaveAttribute("href", "/accounts?import=1")
  await page.getByRole("button", { name: "Terminer et ouvrir le tableau de bord" }).click()
  await expect(page).not.toHaveURL(/\/onboarding/)

  const state = await (await request.get(`${API}/onboarding`, { headers })).json()
  expect(state).toMatchObject({ status: "done", focus: ["budget", "loans", "savings"], show_on_start: false })

  // Rechargement : plus de redirection, menu sans Investissements
  await page.reload()
  await expect(page).not.toHaveURL(/\/onboarding/)
  await expect(page.getByRole("link", { name: "Comptes", exact: true }).first()).toBeVisible()
  await expect(page.getByRole("link", { name: "Investissements" })).toHaveCount(0)

  // Remise en l'état pour les scénarios suivants
  const accounts: Array<{ id: number; name: string }> = await (await request.get(`${API}/accounts`, { headers })).json()
  for (const account of accounts.filter((a) => a.name === "Compte E2E onboarding")) {
    await request.delete(`${API}/accounts/${account.id}`, { headers })
  }
  await request.put(`${API}/onboarding`, { headers, data: { status: "skipped", focus: ["budget", "investments", "loans", "savings"] } })
})
