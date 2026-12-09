import en from "@/i18n/locales/en/onboarding.json"
import es from "@/i18n/locales/es/onboarding.json"
import fr from "@/i18n/locales/fr/onboarding.json"

type Tree = { [key: string]: string | Tree }

const keys = (tree: Tree, prefix = ""): string[] =>
  Object.entries(tree).flatMap(([key, value]) => (typeof value === "string" ? [`${prefix}${key}`] : keys(value, `${prefix}${key}.`)))

describe("catalogue onboarding (chargé à la demande)", () => {
  it("en et es ont exactement les clés du français", () => {
    expect(keys(en).sort()).toEqual(keys(fr).sort())
    expect(keys(es).sort()).toEqual(keys(fr).sort())
  })
})
