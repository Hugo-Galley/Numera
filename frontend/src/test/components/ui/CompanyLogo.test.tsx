import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { API_BASE } from "@/lib/api"
import { CompanyLogo } from "@/components/ui/CompanyLogo"
import { apiUrl } from "@/test/support/handlers"
import { server } from "@/test/support/server"

/** Répond à GET /logos/securities avec `refOf(ticker, nom)` et garde les listes reçues. */
function securityLogos(refOf: (ticker: string, name: string) => string | null) {
  const calls: { tickers: string[]; names: string[]; isins: string[] }[] = []
  server.use(
    http.get(apiUrl("/logos/securities"), ({ request }) => {
      const query = new URL(request.url).searchParams
      const call = { tickers: query.getAll("ticker"), names: query.getAll("name"), isins: query.getAll("isin") }
      calls.push(call)
      return HttpResponse.json({ refs: call.tickers.map((ticker, i) => refOf(ticker, call.names[i])) })
    }),
  )
  return calls
}

describe("CompanyLogo", () => {
  it("une image en échec n'est pas retentée quand le composant est remonté", () => {
    const first = render(<CompanyLogo logo="si:remount-test" name="Remount" decorative fallback={<span>repli</span>} />)
    fireEvent.error(screen.getByRole("presentation"))
    expect(screen.getByText("repli")).toBeInTheDocument()
    first.unmount()

    // Liste de résultats rafraîchie : nouveau montage, même logo
    render(<CompanyLogo logo="si:remount-test" name="Remount" decorative fallback={<span>repli</span>} />)
    expect(screen.queryByRole("presentation")).not.toBeInTheDocument()
    expect(screen.getByText("repli")).toBeInTheDocument()
  })

  it("logo d'un titre : l'image vient du serveur de Numera, jamais d'un service tiers", async () => {
    const calls = securityLogos(() => "co:abc")
    render(<CompanyLogo ticker="AAPL" name="Apple" isin="US0378331005" />)

    expect(screen.getByText("AAP")).toBeInTheDocument() // initiales en attendant la réponse
    expect(await screen.findByRole("img", { name: "Apple" })).toHaveAttribute("src", `${API_BASE}/logos/img/co:abc`)
    expect(calls).toEqual([{ tickers: ["AAPL"], names: ["Apple"], isins: ["US0378331005"] }])
  })

  it("crypto sans ISIN (null renvoyé par l'API) : le logo s'affiche, la page ne plante pas", async () => {
    const calls = securityLogos(() => "co:btc")
    render(<CompanyLogo ticker="BTC-USD" name="Bitcoin USD" isin={null} />)

    expect(await screen.findByRole("img", { name: "Bitcoin USD" })).toHaveAttribute("src", `${API_BASE}/logos/img/co:btc`)
    expect(calls).toEqual([{ tickers: ["BTC-USD"], names: ["Bitcoin USD"], isins: [""] }])
  })

  it("plusieurs titres à l'écran : une seule requête, chaque titre une seule fois", async () => {
    const calls = securityLogos((ticker) => `co:${ticker}`)
    render(
      <>
        <CompanyLogo ticker="LOT1" name="Un" />
        <CompanyLogo ticker="LOT2" name="Deux" />
        <CompanyLogo ticker="LOT1" name="Un" />
      </>,
    )

    expect(await screen.findAllByRole("img", { name: "Un" })).toHaveLength(2)
    expect(screen.getByRole("img", { name: "Deux" })).toHaveAttribute("src", `${API_BASE}/logos/img/co:LOT2`)
    expect(calls.map((call) => call.tickers)).toEqual([["LOT1", "LOT2"]])
  })

  it("plus de vingt titres : demandés par lots de vingt", async () => {
    const calls = securityLogos((ticker) => `co:${ticker}`)
    render(<>{Array.from({ length: 25 }, (_, i) => <CompanyLogo key={i} ticker={`VGT${i}`} name={`Titre ${i}`} />)}</>)

    expect(await screen.findByRole("img", { name: "Titre 24" })).toBeInTheDocument()
    expect(calls.map((call) => call.tickers.length).sort((a, b) => b - a)).toEqual([20, 5])
  })

  it("titre sans logo : initiales, sans redemander au montage suivant", async () => {
    const calls = securityLogos(() => null)
    const first = render(<CompanyLogo ticker="RIEN" name="Sans Logo" />)
    await waitFor(() => expect(calls).toHaveLength(1))
    first.unmount()

    render(<CompanyLogo ticker="RIEN" name="Sans Logo" />)
    expect(screen.getByText("RIE")).toBeInTheDocument()
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
    expect(calls).toHaveLength(1)
  })

  it("serveur en erreur : initiales, et nouvel essai au montage suivant", async () => {
    let failed = false
    server.use(http.get(apiUrl("/logos/securities"), () => { failed = true; return new HttpResponse(null, { status: 500 }) }))
    const first = render(<CompanyLogo ticker="PANNE" name="En Panne" />)
    await waitFor(() => expect(failed).toBe(true))
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(screen.getByText("EP")).toBeInTheDocument()
    first.unmount()

    securityLogos(() => "co:revenu")
    render(<CompanyLogo ticker="PANNE" name="En Panne" />)
    expect(await screen.findByRole("img", { name: "En Panne" })).toBeInTheDocument()
  })

  it("logo choisi à la main : aucune recherche", () => {
    const calls = securityLogos(() => "co:abc")
    render(<CompanyLogo logo="si:claude" ticker="AAPL" name="Claude" />)

    expect(screen.getByRole("img", { name: "Claude" })).toHaveAttribute("src", `${API_BASE}/logos/img/si:claude`)
    expect(calls).toHaveLength(0)
  })
})
