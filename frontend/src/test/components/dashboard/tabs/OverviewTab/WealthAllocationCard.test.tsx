/** Répartition du patrimoine : la liste garde sa hauteur naturelle (pas de défilement interne) tant qu'elle est courte. */
import { screen } from "@testing-library/react"
import { http, HttpResponse } from "msw"
import type { PatrimoineAllocation } from "@/components/dashboard/types"
import { WealthAllocationCard } from "@/components/dashboard/tabs/OverviewTab/WealthAllocationCard"
import { MIXED_SCROLL_THRESHOLD, SCROLL_THRESHOLD } from "@/components/dashboard/tabs/OverviewTab/WealthDetails"
import { useOverviewTab } from "@/components/dashboard/tabs/OverviewTab/useOverviewTab"
import { partial } from "@/test/support/factories"
import { apiUrl } from "@/test/support/handlers"
import { renderWithProviders } from "@/test/support/render"
import { server } from "@/test/support/server"

const item = (account_id: number, account_name: string, type = "investissement") => ({
  account_id, account_name, type, balance: 1000, balance_eur: 1000, percentage: 0, currency: "EUR", institution: "Banque",
})
const allocation = (n: number) =>
  partial<PatrimoineAllocation>({
    total_patrimoine: n * 1000, total_debts_eur: 0, net_patrimoine_eur: n * 1000,
    items: Array.from({ length: n }, (_, i) => item(i + 1, i === 0 ? "Assurance-vie - Investissement long terme" : `Compte ${i + 1}`)),
    by_type: [{ type: "investissement", total_eur: n * 1000, percentage: 100 }],
    by_institution: [{ institution: "Banque", total_eur: n * 1000, percentage: 100 }],
  })

function Card({ data }: { data: PatrimoineAllocation }) {
  const ctx = useOverviewTab(null, [], "EUR", [], data, { month: 11, year: 2026, accountId: null })
  return <WealthAllocationCard ctx={ctx} />
}

const list = () => screen.getByTestId("wealth-details")

// Logos des comptes (AccountLogo, regroupements par catégorie et par établissement) : lus via /accounts
beforeEach(() => server.use(http.get(apiUrl("/accounts"), () => HttpResponse.json([]))))

describe("WealthAllocationCard : liste du patrimoine", () => {
  it("peu de lignes : hauteur naturelle, aucune zone défilante (la molette ne s'y bloque pas)", () => {
    renderWithProviders(<Card data={allocation(4)} />, { auth: true })

    expect(list().className).not.toMatch(/overflow-y-auto/)
    expect(list().className).not.toMatch(/max-h-/)
  })

  it("au-delà du seuil : la liste défile dans sa carte", () => {
    renderWithProviders(<Card data={allocation(SCROLL_THRESHOLD + 1)} />, { auth: true })

    expect(list().className).toMatch(/md:overflow-y-auto/)
  })

  it("vue mixte : défile dès MIXED_SCROLL_THRESHOLD lignes, pour garder la hauteur des autres vues", () => {
    renderWithProviders(<Card data={allocation(MIXED_SCROLL_THRESHOLD + 1)} />, { auth: true })

    expect(list().className).toMatch(/md:overflow-y-auto/)
  })

  it("nom de compte affiché en entier (retour à la ligne, pas de troncature)", () => {
    renderWithProviders(<Card data={allocation(2)} />, { auth: true })

    const name = screen.getByText("Assurance-vie - Investissement long terme")
    expect(name.className).not.toMatch(/\btruncate\b/)
  })

  it("onglets de regroupement : cible tactile d'au moins 40 px sur mobile", () => {
    renderWithProviders(<Card data={allocation(2)} />, { auth: true })

    for (const name of ["Par catégorie", "Mixte", "Par compte", "Par établissement"]) {
      expect(screen.getByRole("tab", { name }).className).toMatch(/(^|\s)min-h-10(\s|$)/)
    }
  })

  it("chaque regroupement liste les comptes : par catégorie, par compte, par établissement (montant d'origine en devise)", async () => {
    const data = partial<PatrimoineAllocation>({
      total_patrimoine: 3000, total_debts_eur: 0, net_patrimoine_eur: 3000,
      items: [
        { ...item(1, "Courant", "courant"), institution: "Banque A" },
        { ...item(2, "Livret", "epargne"), institution: "Banque A" },
        { ...item(3, "PEA US", "investissement"), institution: null, currency: "USD", balance: 1080 },
      ],
      by_type: [
        { type: "courant", total_eur: 1000, percentage: 33.33 },
        { type: "epargne", total_eur: 1000, percentage: 33.33 },
        { type: "investissement", total_eur: 1000, percentage: 33.33 },
      ],
      by_institution: [
        { institution: "Banque A", total_eur: 2000, percentage: 66.67 },
        { institution: null, total_eur: 1000, percentage: 33.33 },
      ],
    })
    const { user } = renderWithProviders(<Card data={data} />, { auth: true })

    for (const tab of ["Par catégorie", "Par compte", "Par établissement", "Mixte"]) {
      await user.click(screen.getByRole("tab", { name: tab }))
      expect(screen.getByRole("tab", { name: tab })).toHaveAttribute("aria-selected", "true")
      expect(screen.getAllByText("PEA US").length).toBeGreaterThan(0)
      expect(screen.getAllByText(/1\s?080,00/).length).toBeGreaterThan(0)
    }
    await user.click(screen.getByRole("tab", { name: "Par établissement" }))
    expect(screen.getByText("Banque A")).toBeInTheDocument()
  })

  it("sous-totaux et parts affichés tels que le serveur les renvoie (aucune somme refaite côté client)", async () => {
    // Le serveur fait foi : ses sous-totaux diffèrent volontairement de la somme des lignes
    const data = partial<PatrimoineAllocation>({
      total_patrimoine: 3000, total_debts_eur: 0, net_patrimoine_eur: 3000,
      items: [
        { ...item(1, "Courant", "courant"), institution: " Banque A ", percentage: 12.5 },
        { ...item(2, "Livret", "epargne"), institution: "Banque A" },
      ],
      by_type: [
        { type: "courant", total_eur: 1234.56, percentage: 41.2 },
        { type: "epargne", total_eur: 1000, percentage: 33.3 },
      ],
      by_institution: [{ institution: "Banque A", total_eur: 2345.67, percentage: 78.2 }],
    })
    const { user } = renderWithProviders(<Card data={data} />, { auth: true })

    await user.click(screen.getByRole("tab", { name: "Par catégorie" }))
    expect(screen.getAllByText(/1\s?234,56/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/41,2\s?%/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/12,5\s?%/).length).toBeGreaterThan(0)

    await user.click(screen.getByRole("tab", { name: "Par établissement" }))
    expect(screen.getAllByText(/2\s?345,67/).length).toBeGreaterThan(0)
    // « Banque A » espacé et « Banque A » sont rangés sous le même établissement
    expect(screen.getAllByText("Courant").length).toBeGreaterThan(0)
    expect(screen.getAllByText("Livret").length).toBeGreaterThan(0)
  })
})
