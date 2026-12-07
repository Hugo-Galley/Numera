import { test as setup, expect } from "@playwright/test"

import { API, apiToken, CREDENTIALS, SECURITY_STATE } from "./support"

// Connexion faite une fois sur la pile « sécurité » ; les scénarios réutilisent la session.
setup("connexion (profil security)", async ({ page, request }) => {
  // Base vierge : sans cela, l'onboarding du premier lancement intercepterait chaque scénario (onboarding.spec.ts le rejoue)
  await request.put(`${API}/onboarding`, { headers: { Authorization: `Bearer ${await apiToken(request)}` }, data: { status: "skipped" } })
  await page.goto("/login")
  await page.getByLabel("Utilisateur").fill(CREDENTIALS.username)
  await page.getByLabel("Mot de passe").fill(CREDENTIALS.password)
  await page.getByRole("button", { name: "Se connecter" }).click()
  await expect(page).not.toHaveURL(/\/login/)
  await page.context().storageState({ path: SECURITY_STATE })
})
