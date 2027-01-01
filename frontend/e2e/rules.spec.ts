import { test, expect } from "./fixtures"

test("règle de classement : création puis suppression", async ({ page }) => {
  await page.goto("/classement?tab=rules")

  await page.getByRole("button", { name: "Nouvelle règle" }).first().click()
  await page.getByRole("textbox", { name: "Texte du relevé" }).fill("E2E-REGLE")
  await page.getByRole("button", { name: "Créer la règle" }).click()
  await expect(page.getByText("Règle créée")).toBeVisible()
  await expect(page.getByRole("button", { name: "Modifier la règle E2E-REGLE" })).toBeVisible()

  await page.getByRole("button", { name: "Supprimer la règle E2E-REGLE" }).click()
  const confirm = page.getByRole("button", { name: /Supprimer|Confirmer/ }).last()
  if (await confirm.isVisible()) await confirm.click()
  await expect(page.getByRole("button", { name: "Modifier la règle E2E-REGLE" })).toHaveCount(0)
})
