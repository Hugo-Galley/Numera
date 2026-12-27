/** Phrase traduite avec balises de mise en forme (remplaçant léger de `Trans`). */
import { render } from "@testing-library/react"
import { RichText } from "@/components/ui/rich-text"

const html = (text: string) =>
  render(<RichText text={text} components={{ strong: <strong />, amount: <span className="amount-blur" /> }} />).container.innerHTML

describe("RichText", () => {
  it("remplace chaque balise déclarée par son élément, texte autour compris", () => {
    expect(html("<strong>2 dividendes</strong> (<amount>12 €</amount>) à relier")).toBe(
      '<strong>2 dividendes</strong> (<span class="amount-blur">12 €</span>) à relier',
    )
  })

  it("texte sans balise : inchangé", () => {
    expect(html("Tout va bien")).toBe("Tout va bien")
  })

  it("balise non déclarée : affichée telle quelle, jamais interprétée", () => {
    expect(html("a <script>x</script> b")).toBe("a &lt;script&gt;x&lt;/script&gt; b")
  })
})
