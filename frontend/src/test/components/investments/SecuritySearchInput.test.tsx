/** Recherche de titre : requête différée, sélection, validation du ticker / ISIN, réponses obsolètes. */
import { screen, waitFor } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import { useState } from "react"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"
import { SecuritySearchInput, type SelectedAsset } from "@/components/investments/SecuritySearchInput"
import { openSection } from "@/test/support/sections"

/** Réponse retenue jusqu'à `release()`, pour faire arriver les réponses dans le désordre. */
function held<T>(value: T) {
  let release!: () => void
  const gate = new Promise<void>((resolve) => (release = resolve))
  return { release, respond: async () => (await gate, HttpResponse.json(value as object)) }
}

const apple = { symbol: "AAPL", name: "Apple Inc.", isin: "US0378331005", type: "EQUITY", currency: "USD", price: 190, price_eur: 175.2, exchange: "NMS" }
const cw8 = { symbol: "CW8.PA", name: "Amundi MSCI World", isin: "LU1681043599", type: "ETF", currency: "EUR", price: 520, price_eur: 520, etf_profile_id: 3 }

function Harness({ onSelect, initialTicker = "" }: { onSelect?: (asset: SelectedAsset) => void; initialTicker?: string }) {
  const [ticker, setTicker] = useState(initialTicker)
  const [isin, setIsin] = useState("")
  return (
    <SecuritySearchInput
      ticker={ticker}
      isin={isin}
      onChangeTicker={setTicker}
      onChangeIsin={setIsin}
      onSelectAsset={(asset) => {
        setTicker(asset.symbol)
        onSelect?.(asset)
      }}
    />
  )
}

function recordSearches(respond: (q: string) => Response | Promise<Response>) {
  const queries: string[] = []
  server.use(
    http.get(apiUrl("/market/search"), ({ request }) => {
      const q = new URL(request.url).searchParams.get("q") ?? ""
      queries.push(q)
      return respond(q)
    }),
  )
  return queries
}

describe("SecuritySearchInput : recherche", () => {
  it("attend la fin de la frappe et n'envoie qu'une requête, rien sous deux caractères", async () => {
    const queries = recordSearches(() => HttpResponse.json([apple]))
    const { user } = renderWithProviders(<Harness />)
    const search = screen.getByLabelText(/Recherche par titre/)

    await user.type(search, "a")
    await new Promise((resolve) => setTimeout(resolve, 350))
    expect(queries).toEqual([])

    await user.type(search, "pple")
    expect(await screen.findByText("Apple Inc.")).toBeInTheDocument()
    expect(queries).toEqual(["apple"])
  })

  it("sélectionner un résultat le transmet et vide la recherche", async () => {
    recordSearches(() => HttpResponse.json([cw8]))
    server.use(http.get(apiUrl("/market/validate"), () => HttpResponse.json({ valid: true, ...cw8 })))
    const onSelect = vi.fn()
    const { user } = renderWithProviders(<Harness onSelect={onSelect} />)

    await user.type(screen.getByLabelText(/Recherche par titre/), "world")
    await user.click(await screen.findByText("Amundi MSCI World"))

    expect(onSelect).toHaveBeenCalledWith({
      symbol: "CW8.PA",
      name: "Amundi MSCI World",
      isin: "LU1681043599",
      type: "ETF",
      currency: "EUR",
      price: 520,
      price_eur: 520,
      etf_profile_id: 3,
    })
    expect(screen.getByLabelText(/Recherche par titre/)).toHaveValue("")
    // Codes remplis par la recherche : résumés, sans champ à lire ni à remplir
    expect(screen.queryByLabelText("Ticker / code")).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: /Saisir le ticker/ })).toHaveTextContent("CW8.PA")
    await openSection(user, "Saisir le ticker")
    expect(screen.getByLabelText("Ticker / code")).toHaveValue("CW8.PA")
  })

  it("ignore la réponse d'une recherche précédente arrivée après la dernière", async () => {
    const micron = { ...apple, symbol: "MU", name: "Micron Technology" }
    const microsoft = { ...apple, symbol: "MSFT", name: "Microsoft Corp." }
    const slowMicro = held([micron])
    const queries = recordSearches((q) => (q === "micro" ? slowMicro.respond() : HttpResponse.json([microsoft])))
    const { user } = renderWithProviders(<Harness />)
    const search = screen.getByLabelText(/Recherche par titre/)

    await user.type(search, "micro")
    await waitFor(() => expect(queries).toEqual(["micro"]))
    await user.type(search, "soft")
    expect(await screen.findByText("Microsoft Corp.")).toBeInTheDocument()

    slowMicro.release()
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(screen.getByText("Microsoft Corp.")).toBeInTheDocument()
    expect(screen.queryByText("Micron Technology")).not.toBeInTheDocument()
  })
})

describe("SecuritySearchInput : validation du ticker", () => {
  it("vérifie le ticker saisi et affiche le titre reconnu avec son cours en euros", async () => {
    const symbols: string[] = []
    server.use(
      http.get(apiUrl("/market/validate"), ({ request }) => {
        symbols.push(new URL(request.url).searchParams.get("symbol_or_isin") ?? "")
        return HttpResponse.json({ valid: true, ...apple })
      }),
    )
    const { user } = renderWithProviders(<Harness />)

    await openSection(user, "Saisir le ticker")
    await user.type(screen.getByLabelText("Ticker / code"), "aapl")

    expect(await screen.findByText("Reconnu")).toBeInTheDocument()
    expect(screen.getByText("Apple Inc.")).toBeInTheDocument()
    expect(screen.getByText(/Cours : 175,20/)).toBeInTheDocument()
    expect(symbols).toEqual(["AAPL"])
  })

  it("signale un titre inconnu sans bloquer la saisie manuelle", async () => {
    server.use(http.get(apiUrl("/market/validate"), () => HttpResponse.json({ detail: "introuvable" }, { status: 404 })))
    const { user } = renderWithProviders(<Harness />)

    await openSection(user, "Saisir le ticker")
    await user.type(screen.getByLabelText("Code ISIN"), "fr0000000000")

    expect(await screen.findByText(/Actif non coté en direct/)).toBeInTheDocument()
    expect(screen.getByLabelText("Code ISIN")).toHaveValue("FR0000000000")
  })

  it("ignore la validation d'un ancien ticker arrivée après celle du nouveau", async () => {
    const slow = held({ valid: true, ...apple })
    server.use(
      http.get(apiUrl("/market/validate"), ({ request }) =>
        new URL(request.url).searchParams.get("symbol_or_isin") === "AAPL" ? slow.respond() : HttpResponse.json({ valid: true, ...cw8 }),
      ),
    )
    const { user } = renderWithProviders(<Harness initialTicker="AAPL" />)
    await waitFor(() => expect(screen.getByText(/Vérification de l'actif/)).toBeInTheDocument(), { timeout: 2000 })

    await openSection(user, "Saisir le ticker")
    const ticker = screen.getByLabelText("Ticker / code")
    await user.clear(ticker)
    await user.type(ticker, "CW8.PA")
    expect(await screen.findByText("Amundi MSCI World")).toBeInTheDocument()

    slow.release()
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(screen.getByText("Amundi MSCI World")).toBeInTheDocument()
    expect(screen.queryByText("Apple Inc.")).not.toBeInTheDocument()
  })
})

describe("SecuritySearchInput : combobox ARIA", () => {
  it("champ combobox, liste listbox/option, flèches avec aria-activedescendant, Entrée choisit, Échap ferme", async () => {
    recordSearches(() => HttpResponse.json([apple, cw8]))
    const onSelect = vi.fn()
    const { user } = renderWithProviders(<Harness onSelect={onSelect} />)
    const box = screen.getByRole("combobox", { name: /Recherche par titre/ })
    expect(box).toHaveAttribute("aria-expanded", "false")

    await user.type(box, "am")
    const listbox = await screen.findByRole("listbox")
    expect(box).toHaveAttribute("aria-expanded", "true")
    expect(box).toHaveAttribute("aria-controls", listbox.id)
    const options = screen.getAllByRole("option")
    expect(options).toHaveLength(2)

    await user.keyboard("{ArrowDown}")
    expect(box).toHaveAttribute("aria-activedescendant", options[0].id)
    expect(options[0]).toHaveAttribute("aria-selected", "true")
    await user.keyboard("{ArrowDown}")
    expect(box).toHaveAttribute("aria-activedescendant", options[1].id)
    await user.keyboard("{ArrowUp}{ArrowUp}")
    // Remonter au-dessus du premier revient au dernier (boucle)
    expect(box).toHaveAttribute("aria-activedescendant", options[1].id)

    await user.keyboard("{Enter}")
    expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ symbol: "CW8.PA" }))
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument()
  })

  it("Échap ferme la liste sans rien choisir", async () => {
    recordSearches(() => HttpResponse.json([apple]))
    const onSelect = vi.fn()
    const { user } = renderWithProviders(<Harness onSelect={onSelect} />)
    await user.type(screen.getByRole("combobox"), "ap")
    await screen.findByRole("listbox")

    await user.keyboard("{Escape}")
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument()
    expect(onSelect).not.toHaveBeenCalled()
  })
})
