/** Tableau de bureau des positions : colonnes, cours en devise, cours périmé, poids et cellules vides. */
import { screen, within } from "@testing-library/react"
import { renderWithProviders } from "@/test/support/render"
import type { PortfolioHolding } from "@/types/diversity"
import { HoldingsTable } from "@/components/investments/HoldingsTable"

const holding = (overrides: Partial<PortfolioHolding> = {}): PortfolioHolding => ({
  id: 1, account_id: 5, ticker: "CW8.PA", isin: "LU1681043599", asset_name: "Amundi MSCI World", quantity: 12.5,
  buy_price_avg: 480, currency: "EUR", current_price: 520.4, current_price_eur: 520.4, current_value_eur: 7500,
  total_invested_eur: 6000, gain_eur: 1500, gain_pct: 25, is_etf: true, etf_profile_id: 9, weight_pct: 75, ...overrides,
})
const apple = holding({ id: 2, ticker: "AAPL", isin: "US0378331005", asset_name: "Apple", quantity: 10, is_etf: false,
  etf_profile_id: undefined, currency: "USD", current_price: 270, current_price_eur: 250, current_value_eur: 2500,
  total_invested_eur: 2800, gain_eur: -300, gain_pct: -10.71, buy_price_avg: 300, price_date: "2026-11-13", price_stale: true,
  dividends_received_eur: 30, dividends_12m_eur: 10, total_return_eur: -270, total_return_pct: -9.64, weight_pct: 25 })
const unknown = holding({ id: 3, ticker: "XYZ", isin: undefined, asset_name: "Titre sans cours", is_etf: false,
  etf_profile_id: undefined, current_price: undefined, current_price_eur: undefined, current_value_eur: 0,
  total_invested_eur: undefined, gain_eur: undefined, gain_pct: undefined, buy_price_avg: undefined, weight_pct: 0 })

function rowOf(name: string) {
  const row = within(screen.getByRole("table")).getAllByRole("row").find((r) => within(r).queryByText(name))!
  return within(row)
}

function setup(holdings = [holding(), apple, unknown]) {
  return renderWithProviders(<HoldingsTable accountId={5} accountName="PEA" holdings={holdings} onRefresh={vi.fn()} onAddDividend={vi.fn()} />, { auth: true })
}

describe("HoldingsDesktopTable", () => {
  it("affiche les en-têtes de colonnes de la vue complète", () => {
    setup()
    const table = within(screen.getByRole("table"))

    for (const name of ["Actif / symbole", "Type", "Parts", "PRU", "Cours actuel", "Investi", "Valeur totale",
      "Plus-value latente", "Dividendes reçus", "Rendement total", "Poids", "Actions"]) {
      expect(table.getByRole("columnheader", { name })).toBeInTheDocument()
    }
  })

  it("le poids de chaque ligne est celui calculé par le serveur (`weight_pct`)", () => {
    setup()

    expect(rowOf("Amundi MSCI World").getByText(/75,0\s%/)).toBeInTheDocument()
    expect(rowOf("Apple").getByText(/25,0\s%/)).toBeInTheDocument()
  })

  it("un cours en devise montre aussi le cours d'origine, un cours périmé est signalé", () => {
    setup()
    const row = rowOf("Apple")

    expect(row.getByText(/250,00\s€/)).toBeInTheDocument()
    expect(row.getByText(/^\(270,00\s\$US\)$/)).toBeInTheDocument()
    expect(row.getByTitle("Cours non rafraîchi : dernier cours connu")).toHaveTextContent("⚠ 13/11/2026")
    expect(row.getByText(/^300,00\s\$US$/)).toBeInTheDocument()
    expect(row.getByText(/10,00\s€ sur 12 mois/)).toBeInTheDocument()
  })

  it("sans cours ni PRU, les cellules restent vides et le PRU est « à renseigner »", () => {
    setup()
    const row = rowOf("Titre sans cours")

    expect(row.getByText("à renseigner")).toBeInTheDocument()
    expect(row.getAllByText("-").length).toBeGreaterThanOrEqual(4) // cours, investi, plus-value, dividendes
    expect(row.getByText("Action")).toBeInTheDocument()
  })

  it("les badges distinguent ETF décomposé, ETF et action", () => {
    setup([holding(), holding({ id: 4, ticker: "IWDA.AS", asset_name: "iShares World", etf_profile_id: undefined }), apple])

    expect(rowOf("Amundi MSCI World").getByText("ETF (décomposé)")).toBeInTheDocument()
    expect(rowOf("iShares World").getByText("ETF")).toBeInTheDocument()
    expect(rowOf("Apple").getByText("Action")).toBeInTheDocument()
  })
})
