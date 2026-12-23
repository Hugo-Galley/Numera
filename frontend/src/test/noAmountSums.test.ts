/**
 * Garde-fou (règle n° 2 de `CLAUDE.md`) : un total ou un sous-total de montants se calcule côté backend.
 * Repère, dans `pages/` et `components/`, un `reduce(` ou un `+=` qui additionne un champ `amount`, `value`,
 * `total` ou `balance` (`.amount`, `.current_value_eur`, `.total_eur`, `.balance_eur`…), et une addition ou une
 * soustraction directe entre deux montants (`x.projected_balance - x.current_balance`). Un comparateur de tri
 * (`a.amount - b.amount`) n'en est pas une.
 *
 * Exceptions admises (présentation, pas un KPI) : parts en % d'un graphique, géométrie d'un graphique,
 * calcul sur une saisie en cours. Chacune est listée ci-dessous avec son motif ; une entrée qui ne correspond
 * plus à rien fait aussi échouer le test (la liste ne fait que diminuer).
 */
const sources = import.meta.glob<string>(["/src/pages/**/*.{ts,tsx}", "/src/components/**/*.{ts,tsx}"], {
  query: "?raw",
  import: "default",
  eager: true,
})

const AMOUNT_FIELD = String.raw`\.\w*(amount|value|total|balance)\w*`
const SUMS = [new RegExp(String.raw`\.reduce\(.*${AMOUNT_FIELD}`), new RegExp(String.raw`\+=\s*[\w.?()[\]]*${AMOUNT_FIELD}`)]

const TERM = String.raw`\.\w*(?:amount|value|total|balance|payment|cost|capital|contributions|insurance|expected|offset)\w*`
const GAPS = new RegExp(String.raw`${TERM}(?:\s*(?:\|\||\?\?)\s*0)?\)*\s*[-+]\s*\(*[\w.?]*${TERM}`)
const SORT = /\b(?:a\.(\w+) - b\.\1|b\.(\w+) - a\.\2)\b/g
const isGap = (line: string) => GAPS.test(line.replace(SORT, ""))

interface Allowed {
  file: string
  /** Extrait de la ligne autorisée (stable, contrairement au numéro de ligne). */
  contains: string
  why: string
}

const ALLOWED: Allowed[] = [
  { file: "/src/pages/Investments/AccountsAllocation.tsx", contains: "chartData.reduce((s, i) => s + (i.value", why: "infobulle du camembert : part en % de la tranche survolée" },
  { file: "/src/components/dashboard/tabs/MerchantsTab.tsx", contains: "topMerchants.reduce((s, m) => s + (m.total", why: "infobulle : part en % du marchand dans le graphique" },
  { file: "/src/components/dashboard/tabs/OverviewTab/ExpensesCards.tsx", contains: "expensesByCategory.reduce((s, i) => s + (i.total", why: "infobulles des deux graphiques : part en % de la catégorie" },
  { file: "/src/components/analytics/AllocationTreemap.tsx", contains: "data.reduce((sum, i) => sum + (i.value", why: "infobulle du treemap : part en % de la case" },
  { file: "/src/components/monthly-report/SpendingSection.tsx", contains: "parts.reduce((sum, p) => sum + p.block.amount", why: "largeur en % des segments de la barre ; aucun montant affiché" },
  { file: "/src/components/analytics/sankeyLayout.ts", contains: "ls.reduce((s, i) => s + links[i].value", why: "géométrie du Sankey (hauteur des nœuds), aucun chiffre affiché" },
  { file: "/src/components/analytics/sankeyLayout.ts", contains: "offset += links[j].value", why: "géométrie du Sankey (position des liens)" },
  { file: "/src/components/analytics/SankeyList.tsx", contains: "out.reduce((s, l) => s + l.value", why: "version liste du Sankey : flux sortants d'un nœud, tous chargés (graphe complet), même valeur que la hauteur du nœud dessiné ; sert aussi aux parts en %" },
  { file: "/src/components/investments/PortfolioBreakdown/slices.ts", contains: "named.reduce((sum, r) => sum + r.value", why: "tranche « Autres » du donut = total du serveur moins les tranches nommées (découpage d'affichage)" },
  { file: "/src/components/investments/PortfolioBreakdown/index.tsx", contains: "slices.reduce((sum, s) => sum + s.value", why: "centre du donut quand « Autres » est masqué : somme des tranches visibles (découpage d'affichage)" },
  { file: "/src/components/ui/WorldMap.tsx", contains: "map[normalizedName].value += d.value", why: "carte : fusionne un même pays écrit sous deux noms (alias) pour le colorier une fois" },
  { file: "/src/components/transactions/SplitTransactionDialog.tsx", contains: "rows.reduce((sum, r) => sum + (Number.isFinite(parseAmount(r.amount))", why: "saisie en cours d'un découpage : reste à répartir avant envoi (le backend revalide la somme des parts)" },
  { file: "/src/pages/AccountDetail/TransactionsTable.tsx", contains: "tx.amount - (tx.reimbursement_offset ?? 0)", why: "montant net de remboursement d'une seule ligne ; à servir par `/transactions`" },
  { file: "/src/pages/AccountDetail/TransactionsMobileList.tsx", contains: "tx.amount - (tx.reimbursement_offset ?? 0)", why: "même montant net, version mobile" },
  { file: "/src/pages/AccountDetail/useTransactionView.tsx", contains: "tx.amount - (tx.reimbursement_offset ?? 0)", why: "même montant net, converti en heures de travail" },
  { file: "/src/pages/RecurringTransactions/index.tsx", contains: "Math.abs(r.amount - flowSub.amount) < 0.005", why: "rapprochement d'un abonnement et de sa récurrence (égalité à un demi-centime), aucun montant affiché" },
]

function offenders() {
  return Object.entries(sources).flatMap(([file, code]) =>
    code
      .split("\n")
      .map((line, i) => ({ file, line, at: `${file}:${i + 1}` }))
      .filter(({ line }) => SUMS.some((re) => re.test(line)) || isGap(line)),
  )
}

describe("aucune somme de montants dans les écrans", () => {
  it("le garde-fou lit bien les sources", () => {
    expect(Object.keys(sources).length).toBeGreaterThan(300)
  })

  it("repère bien une somme de montants", () => {
    const sample = "const total = rows.reduce((acc, r) => acc + r.amount, 0)"
    expect(SUMS.some((re) => re.test(sample))).toBe(true)
    expect(SUMS.some((re) => re.test("groups[t].total_eur += item.balance_eur"))).toBe(true)
    expect(SUMS.some((re) => re.test("const n = groups.reduce((n, g) => n + g.items.length, 0)"))).toBe(false)
  })

  it("repère bien un écart entre deux montants, pas un tri", () => {
    for (const line of [
      "formatCurrency((p?.projected_balance || 0) - (p?.current_balance || 0), currency)",
      "signed(share.value_eur - share.cost_eur)",
      "formatCurrency(loan.monthly_payment + loan.insurance_monthly)",
      "<Delta diff={c.total - c.prev_total} />",
    ]) expect(isGap(line), line).toBe(true)
    for (const line of ["rows.sort((a, b) => b.value - a.value)", "comparison = a.amount - b.amount", "x={node.x + node.width}"]) {
      expect(isGap(line), line).toBe(false)
    }
  })

  it("toute somme restante est une exception motivée (sinon : la calculer au backend)", () => {
    const unexpected = offenders()
      .filter(({ file, line }) => !ALLOWED.some((a) => a.file === file && line.includes(a.contains)))
      .map(({ at }) => at)
    expect(unexpected).toEqual([])
  })

  it("aucune exception périmée dans la liste blanche", () => {
    const found = offenders()
    const stale = ALLOWED.filter((a) => !found.some(({ file, line }) => file === a.file && line.includes(a.contains)))
    expect(stale.map((a) => `${a.file} : ${a.contains}`)).toEqual([])
  })
})
