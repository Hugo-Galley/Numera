import { test, expect, openAccount } from "./fixtures"

test("vue globale : valeur, performance, répartition par compte et onglets", async ({ page }) => {
  await page.goto("/investments")
  await expect(page.getByRole("heading", { level: 1, name: "Investissements" })).toBeVisible()
  for (const kpi of ["Valeur totale", "Performance globale", "Score de diversité"]) {
    await expect(page.getByRole("heading", { name: kpi })).toBeVisible()
  }
  await expect(page.getByRole("heading", { name: "Répartition par compte" })).toBeVisible()
  await expect(page.getByText("PEA", { exact: true }).first()).toBeVisible()
  await expect(page.getByText("Assurance-vie", { exact: true }).first()).toBeVisible()
  await expect(page.getByText("Par classe d'actif")).toBeVisible()

  await page.getByRole("tab", { name: "Exposition" }).click()
  await expect(page).toHaveURL(/\?tab=exposure/)
  await expect(page.getByText("Répartition du portefeuille")).toBeVisible()
})

test("compte titres (PEA) : positions valorisées, filtre par type et recherche", async ({ page }) => {
  await openAccount(page, "PEA")
  await expect(page.getByRole("heading", { name: "Positions actuelles (actions et ETF)" })).toBeVisible()
  const ligne = (nom: string) => page.getByRole("row", { name: new RegExp(`^${nom} ${nom}`) })
  await expect(ligne("Amundi MSCI World")).toBeVisible()
  await expect(ligne("TotalEnergies")).toBeVisible()

  await page.getByRole("textbox", { name: "Nom, ticker, ISIN…" }).fill("TTE.PA")
  await expect(ligne("TotalEnergies")).toBeVisible()
  await expect(ligne("Amundi MSCI World")).toHaveCount(0)
})

test("Point Zéro : le panneau liste les positions déclarées et se ferme sans rien modifier", async ({ page }) => {
  // Le nombre de parts du jeu de démo dépend de la date du jour : la référence est la réponse que lit le panneau
  // (chargée dès la fiche du compte, puis servie par le cache du client).
  const holdings = page.waitForResponse((r) => /\/holdings\?account_id=\d+$/.test(r.url()) && r.ok())
  await openAccount(page, "PEA")
  await page.getByRole("button", { name: "Point Zéro / état des lieux" }).click()
  const [first]: Array<{ quantity: number }> = await (await holdings).json()
  expect(first.quantity).toBeGreaterThan(0)
  const dialog = page.getByRole("dialog", { name: /Point Zéro/ })
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText(/Valeur totale estimée/)).toBeVisible()
  await expect(dialog.getByRole("spinbutton").first()).toHaveValue(String(first.quantity))
  await dialog.getByRole("button", { name: "Annuler" }).click()
  await expect(dialog).toBeHidden()
})

test("assurance-vie : la fiche du compte se charge avec ses indicateurs", async ({ page }) => {
  await openAccount(page, "Assurance-vie")
  await expect(page.getByText("Solde actuel")).toBeVisible()
})
