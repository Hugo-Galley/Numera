import { LANGUAGES, resources as eagerResources } from "@/i18n/index"
import frTools from "@/i18n/locales/fr/tools.json"
import frBanking from "@/i18n/locales/fr/banking.json"
import frOnboarding from "@/i18n/locales/fr/onboarding.json"
import enTools from "@/i18n/locales/en/tools.json"
import enBanking from "@/i18n/locales/en/banking.json"
import esTools from "@/i18n/locales/es/tools.json"
import esBanking from "@/i18n/locales/es/banking.json"

/** Les catalogues embarqués, plus ceux des Outils et de la connexion bancaire (chargés à la demande en production). */
const resources = {
  fr: { ...eagerResources.fr, tools: frTools, banking: frBanking },
  en: { ...eagerResources.en, tools: enTools, banking: enBanking },
  es: { ...eagerResources.es, tools: esTools, banking: esBanking },
}

type Tree = { [key: string]: string | Tree }

function keys(tree: Tree, prefix = ""): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === "string" ? [`${prefix}${key}`] : keys(value, `${prefix}${key}.`),
  )
}

const placeholders = (text: string) => (text.match(/{{\s*\w+\s*}}/g) ?? []).map((p) => p.replace(/\s/g, "")).sort()

function lookup(tree: Tree, path: string): string {
  return path.split(".").reduce<string | Tree>((node, key) => (node as Tree)[key], tree) as string
}

describe("catalogues de traduction", () => {
  for (const namespace of Object.keys(resources.fr) as (keyof typeof resources.fr)[]) {
    describe(namespace, () => {
      const fr = resources.fr[namespace] as Tree

      for (const language of LANGUAGES.filter((code) => code !== "fr")) {
        const other = resources[language][namespace] as Tree

        it(`${language} a exactement les clés du français`, () => {
          expect(keys(other).sort()).toEqual(keys(fr).sort())
        })

        it(`${language} : chaque clé a un texte non vide et les mêmes variables {{…}} qu'en français`, () => {
          for (const key of keys(fr)) {
            expect(lookup(fr, key).trim(), `fr ${namespace}.${key}`).not.toBe("")
            expect(lookup(other, key).trim(), `${language} ${namespace}.${key}`).not.toBe("")
            expect(placeholders(lookup(other, key)), `variables de ${namespace}.${key}`).toEqual(placeholders(lookup(fr, key)))
          }
        })
      }
    })
  }
})

describe("tutoiement en français", () => {
  // L'app tutoie partout : ni « vous », ni impératif en « -ez » (la landing et le README, eux, vouvoient)
  const formal = /(?<!\p{L})(vous|votre|vos|vôtres?|(?!(?:chez|assez|nez)(?!\p{L}))\p{L}+ez)(?!\p{L})/iu

  it("reconnaît le vouvoiement sans confondre « chez » et « assez »", () => {
    expect(["Cliquez ici", "Que voulez-vous ?", "Votre suivi"].every((text) => formal.test(text))).toBe(true)
    expect(["Rien chez Fnac", "Pas assez de données", "Clique ici"].some((text) => formal.test(text))).toBe(false)
  })

  it("aucun texte ne vouvoie", () => {
    const catalogs: Record<string, Tree> = { ...resources.fr, onboarding: frOnboarding }
    const found = Object.entries(catalogs).flatMap(([namespace, tree]) =>
      keys(tree).filter((key) => formal.test(lookup(tree, key))).map((key) => `${namespace}.${key} : ${lookup(tree, key)}`),
    )
    expect(found).toEqual([])
  })
})
