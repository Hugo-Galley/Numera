import { test, expect, confirmDialog, unique } from "./fixtures"

test("classement : les quatre onglets s'ouvrent et portent l'adresse ?tab=", async ({ page }) => {
  await page.goto("/classement")
  for (const [tab, key] of [["Tags", "tags"], ["Marchands", "merchants"], ["Règles", "rules"], ["Catégories", "categories"]]) {
    await page.getByRole("tab", { name: tab }).click()
    await expect(page.getByRole("tab", { name: tab })).toHaveAttribute("aria-selected", "true")
    await expect(page).toHaveURL(new RegExp(`tab=${key}`))
  }
})

test("catégories : création puis suppression", async ({ page }) => {
  const name = unique("Cat")
  await page.goto("/classement?tab=categories")
  await page.getByRole("button", { name: "Nouvelle catégorie" }).click()
  await page.getByRole("textbox", { name: "Nom", exact: true }).fill(name)
  await page.getByRole("button", { name: /^(Créer|Enregistrer)/ }).click()
  const entry = page.locator("div").filter({ has: page.getByText(name, { exact: true }) }).filter({ has: page.getByRole("button", { name: "Supprimer" }) }).last()
  await expect(page.getByText(name, { exact: true })).toBeVisible()

  await entry.getByRole("button", { name: "Supprimer" }).click()
  await confirmDialog(page)
  await expect(page.getByText(name, { exact: true })).toHaveCount(0)
})

test("groupes du Sankey : création, rangement en tête, renommage puis suppression", async ({ page }) => {
  const name = unique("Groupe")
  await page.goto("/classement?tab=categories")
  const list = page.getByRole("list", { name: "Groupes du Sankey" })
  await expect(list.getByRole("listitem").first()).toBeVisible()
  await page.getByRole("button", { name: "Nouveau groupe" }).click()
  await page.getByRole("textbox", { name: "Nom", exact: true }).fill(name)
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click()
  await expect(list.getByText(name, { exact: true })).toBeVisible()

  const up = page.getByRole("button", { name: `Monter ${name}` })
  while (await up.isEnabled()) {
    const rank = await list.getByRole("listitem").allInnerTexts().then((rows) => rows.findIndex((row) => row.includes(name)))
    await up.click()
    await expect(list.getByRole("listitem").nth(rank - 1)).toContainText(name)
    await expect(page.getByRole("button", { name: `Descendre ${name}` })).toBeEnabled()
  }
  await expect(list.getByRole("listitem").first()).toContainText(name)

  await page.getByRole("button", { name: `Modifier le groupe ${name}` }).click()
  await page.getByRole("textbox", { name: "Nom", exact: true }).fill(`${name} bis`)
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click()
  await page.getByRole("button", { name: `Supprimer le groupe ${name} bis` }).click()
  await confirmDialog(page)
  await expect(list.getByText(`${name} bis`)).toHaveCount(0)
})

test("tags : création puis suppression", async ({ page }) => {
  const name = unique("Tag")
  await page.goto("/classement?tab=tags")
  await page.getByRole("button", { name: "Nouveau tag" }).click()
  await page.getByRole("textbox").first().fill(name)
  await page.getByRole("button", { name: /^(Créer|Enregistrer|Ajouter)/ }).click()
  await expect(page.getByText(name, { exact: true })).toBeVisible()

  const entry = page.locator("div").filter({ has: page.getByText(name, { exact: true }) }).filter({ has: page.getByRole("button", { name: "Supprimer" }) }).last()
  await entry.getByRole("button", { name: "Supprimer" }).click()
  await confirmDialog(page)
  await expect(page.getByText(name, { exact: true })).toHaveCount(0)
})

test("marchands : suggestions de libellés fréquents et recherche", async ({ page }) => {
  await page.goto("/classement?tab=merchants")
  await expect(page.getByRole("heading", { name: "Suggestions" })).toBeVisible()
  await expect(page.getByRole("button", { name: "Créer un marchand à partir de ce libellé" }).first()).toBeVisible()
  await page.getByRole("searchbox", { name: /Rechercher un marchand/ }).fill("zzz-introuvable")
  await expect(page.getByText("Aucun marchand trouvé.")).toBeVisible()
})

test("règles : même mot-clé, une règle pour les entrées et une pour les sorties", async ({ page }) => {
  const pattern = unique("Remboursement")
  await page.goto("/classement?tab=rules")
  for (const direction of ["Entrées seulement", "Sorties seulement"]) {
    await page.getByRole("button", { name: "Nouvelle règle" }).first().click() // le second : règles de virement
    const dialog = page.getByRole("dialog", { name: "Ajouter une règle" })
    await dialog.getByRole("textbox").first().fill(pattern)
    await dialog.getByRole("combobox", { name: "Opérations concernées" }).click()
    await page.getByRole("option", { name: direction }).click()
    await dialog.getByRole("button", { name: "Créer la règle" }).click()
    await expect(dialog).toHaveCount(0)
    const rule = page.locator("div.divide-y > div").filter({ hasText: pattern }).filter({ hasText: direction })
    await expect(rule).toHaveCount(1)
  }
})
