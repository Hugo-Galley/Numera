import { test, expect, confirmDialog } from "./fixtures"

test("bilan du mois : sections et navigation vers le mois précédent", async ({ page }) => {
  await page.goto("/bilan/mois")
  await expect(page.getByRole("heading", { level: 1, name: "Bilan du mois" })).toBeVisible()
  await expect(page.getByRole("heading", { name: "Où est passé l'argent ?" })).toBeVisible()
  await expect(page.getByRole("heading", { name: "Budget tenu ?" })).toBeVisible()
  await expect(page.getByRole("button", { name: "Mois suivant" })).toBeDisabled()

  await page.getByRole("button", { name: "Mois précédent" }).click()
  await expect(page.getByRole("button", { name: "Mois suivant" })).toBeEnabled()
  await expect(page.getByRole("heading", { name: "Principales catégories" })).toBeVisible()
})

test("comparaison de deux mois : écarts et détail par catégorie", async ({ page }) => {
  await page.goto("/bilan/comparaison")
  await expect(page.getByText("Écart revenus")).toBeVisible()
  await expect(page.getByText("Écart dépenses")).toBeVisible()
  await expect(page.getByRole("heading", { name: "Détail par catégorie" })).toBeVisible()
  await expect(page.getByRole("row").nth(2)).toBeVisible()
})

test("revue de fin de mois : parcours des étapes puis clôture (marquer, pas verrouiller)", async ({ page }) => {
  await page.goto("/bilan/revue")
  // La démo livre ses mois passés déjà clôturés : on rouvre celui-ci pour le parcourir (déjà ouvert sur une relance)
  await page.getByRole("button", { name: "5. Clôturer" }).click()
  const reopen = page.getByRole("button", { name: "Rouvrir le mois" })
  const close = page.getByRole("button", { name: "Clôturer le mois", exact: true })  // pas « Re-clôturer le mois »
  await expect(reopen.or(close)).toBeVisible()
  if (await reopen.isVisible()) await reopen.click()
  await expect(close).toBeVisible()
  for (const step of ["1. Catégoriser", "2. Soldes", "3. Budget", "4. Fait marquant", "5. Clôturer"]) {
    await page.getByRole("button", { name: step }).click()
  }
  await expect(page.getByText("Dépenses sans catégorie")).toBeVisible()
  await close.click()
  // La clôture peut demander confirmation selon les points restants
  const dialog = page.getByRole("dialog")
  if (await dialog.isVisible()) await confirmDialog(page)
  await expect(page.getByText(/^Clôturé le/)).toBeVisible()

  // Clôturer marque le mois, ne le verrouille pas : il se rouvre et la clôture survit au rechargement
  await page.reload()
  await page.getByRole("button", { name: "5. Clôturer" }).click()
  await expect(page.getByText(/^Clôturé le/)).toBeVisible()
  await reopen.click()
  await expect(close).toBeVisible()
})

test("dépenses par catégorie : mois, années et transactions d'un montant", async ({ page }) => {
  await page.goto("/bilan/categories")
  await expect(page.getByRole("heading", { level: 1, name: "Dépenses par catégorie" })).toBeVisible()
  await page.getByRole("button", { name: "Par année" }).click()
  await expect(page).toHaveURL(/vue=annees/)
  await page.getByRole("button", { name: "Par mois" }).click()
  await page.getByRole("table").getByRole("button").first().click()
  await expect(page.getByRole("dialog")).toBeVisible()
})

test("dépenses par marchand : classement, recherche avec résumé, abonnements masqués", async ({ page }) => {
  await page.goto("/bilan/marchands")
  await expect(page.getByRole("heading", { level: 1, name: "Dépenses par marchand" })).toBeVisible()
  const first = page.getByRole("rowheader").first()
  const name = (await first.innerText()).trim()
  await page.getByRole("searchbox", { name: "Rechercher un marchand" }).fill(name)
  await expect(page.getByRole("region", { name: "Résumé de la recherche" })).toContainText(name)
  await page.getByRole("switch", { name: "Inclure les abonnements et charges fixes" }).click()
  await expect(page).toHaveURL(/abonnements=non/)
})
