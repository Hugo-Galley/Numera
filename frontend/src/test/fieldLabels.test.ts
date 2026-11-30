/**
 * Garde-fou : chaque champ de formulaire a un nom accessible. Un `<Input>`, `<Select>` (son
 * `SelectTrigger`), `<Switch>`, `<Checkbox>` ou champ natif doit être relié à un libellé :
 * `id` + `<Label htmlFor>`, placé dans un `<label>`, ou `aria-label` / `aria-labelledby`.
 * Un `<p>` posé au-dessus ne suffit pas (le lecteur d'écran annonce « champ sans nom »).
 */
const sources = import.meta.glob<string>("/src/**/*.tsx", { query: "?raw", import: "default", eager: true })

const CONTROL = /<(Input|Textarea|SelectTrigger|Switch|Checkbox|input|select|textarea)\b/g

/** Fin de la balise ouvrante, en sautant les accolades JSX (une flèche `=>` contient `>`). */
function tagEnd(code: string, from: number): number {
  let depth = 0
  for (let i = from; i < code.length; i += 1) {
    const c = code[i]
    if (c === "{") depth += 1
    else if (c === "}") depth -= 1
    else if (c === ">" && depth === 0) return i
  }
  return code.length
}

/** Le champ est-il à l'intérieur d'un `<label>` / `<Label>` encore ouvert ? */
function insideLabel(code: string, at: number): boolean {
  const before = code.slice(0, at)
  const open = Math.max(before.lastIndexOf("<label"), before.lastIndexOf("<Label"))
  const close = Math.max(before.lastIndexOf("</label>"), before.lastIndexOf("</Label>"))
  return open > close
}

function unnamedControls(path: string, code: string): string[] {
  return [...code.matchAll(CONTROL)].flatMap((m) => {
    const start = m.index ?? 0
    const tag = code.slice(start, tagEnd(code, start + m[0].length))
    const named = /\s(id|aria-label|aria-labelledby)=/.test(tag)
    const exempt = /type="(hidden|file)"|className="hidden"/.test(tag)
    if (named || exempt || insideLabel(code, start)) return []
    return [`${path}:${code.slice(0, start).split("\n").length} ${m[1]}`]
  })
}

describe("libellés des champs", () => {
  it("le garde-fou lit bien les sources", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(150)
  })

  it("détecte un champ sans nom et accepte les quatre façons d'en donner un", () => {
    expect(unnamedControls("x", `<p>Nom</p><Input value={v} onChange={(e) => set(e)} />`)).toEqual(["x:1 Input"])
    expect(unnamedControls("x", `<Label htmlFor="n">Nom</Label><Input id="n" />`)).toEqual([])
    expect(unnamedControls("x", `<label>Nom <Input /></label>`)).toEqual([])
    expect(unnamedControls("x", `<SelectTrigger aria-label={t("a")}>`)).toEqual([])
  })

  it("aucun champ sans nom accessible dans les écrans", () => {
    const offenders = Object.entries(sources)
      .filter(([path]) => !path.startsWith("/src/test/") && !path.startsWith("/src/components/ui/"))
      .flatMap(([path, code]) => unnamedControls(path, code))
    expect(offenders).toEqual([])
  })
})
