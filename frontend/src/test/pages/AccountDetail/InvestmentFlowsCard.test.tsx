/** Historique des flux d'un compte titres : le prix unitaire est dans la devise de cotation, pas celle du compte. */
import { screen } from "@testing-library/react"
import { formatCurrency } from "@/lib/utils"
import { InvestmentFlowsCard } from "@/pages/AccountDetail/InvestmentFlowsCard"
import type { AccountDetailView } from "@/pages/AccountDetail/useAccountDetail"
import { partial } from "@/test/support/factories"
import { renderWithProviders } from "@/test/support/render"

const plain = (text: string) => text.replace(/\s/g, " ")

function renderFlow(prices: { currency: string; price_currency: string | null }) {
  const tx = { id: 1, date: "2026-05-01T00:00:00", type: "achat", amount: 925.93, original_amount: 1000, ticker: "AAPL", quantity: 10, unit_price: 100, ...prices }
  const ctx = {
    account: { id: 1, currency: "EUR" }, formatCurrency: (value: number) => formatCurrency(value, "EUR"), formatValue: formatCurrency,
    sortedInvestmentTransactions: [tx], investmentData: { transactions: [tx] }, handleInvSort: () => undefined,
  }
  renderWithProviders(<InvestmentFlowsCard ctx={partial<AccountDetailView>(ctx as unknown as Partial<AccountDetailView>)} />)
}

/** Prix unitaires affichés (une carte mobile et une ligne de tableau). */
const unitPrices = (currency: string) => screen.queryAllByText((text) => plain(text).includes(`@ ${plain(formatCurrency(100, currency))}`))

describe("InvestmentFlowsCard : devise du prix unitaire", () => {
  it.each([
    ["devise de cotation enregistrée", { currency: "EUR", price_currency: "USD" }, "USD"],
    ["sans devise de cotation : celle de l'opération", { currency: "USD", price_currency: null }, "USD"],
    ["titre en euros", { currency: "EUR", price_currency: "EUR" }, "EUR"],
  ])("%s", (_cas, prices, expected) => {
    renderFlow(prices)

    expect(unitPrices(expected)).toHaveLength(2)
    if (expected !== "EUR") expect(unitPrices("EUR")).toHaveLength(0)
  })
})
