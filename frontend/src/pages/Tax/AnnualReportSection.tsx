import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { AlertTriangle, Download } from "lucide-react"
import { Button } from "@/components/ui/button"
import { downloadTaxExport } from "@/lib/api/investments"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ErrorState } from "@/components/layout/ErrorState"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { formatRate } from "@/lib/utils"
import { Money } from "./Money"
import type { AnnualReport } from "./types"
import type { TaxCtx } from "./useTax"

/** Téléchargement authentifié (le JWT ne passe pas par un lien) du CSV de l'année. */
async function exportYear(year: number, failureMessage: string) {
  try {
    const url = URL.createObjectURL(await downloadTaxExport(year))
    const a = document.createElement("a")
    a.href = url
    a.download = `numera-fiscal-${year}.csv`
    a.click()
    URL.revokeObjectURL(url)
  } catch {
    toast.error(failureMessage)
  }
}

/** Cases à reporter, puis le détail par compte dont elles sont la somme. */
function ReportDetails({ report }: { report: AnnualReport }) {
  const { t } = useTranslation("tax")
  const dividends = formatRate(report.pfu_rate_dividends * 100, 1)
  const gains = formatRate(report.pfu_rate_gains * 100, 1)
  const boxes = [
    { label: t("annualReportSection.case2dcDividendes"), value: report.box_2dc },
    { label: t("annualReportSection.case3vgPlusValues"), value: report.box_3vg },
    { label: t("annualReportSection.case3vhMoinsValues"), value: report.box_3vh },
    {
      label: dividends === gains ? t("misc.estimatedTaxOneRate", { rate: gains }) : t("misc.estimatedTax", { dividends, gains }),
      value: report.estimated_pfu_eur,
    },
  ]
  return (
    <>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 text-sm lg:grid-cols-4">
        {boxes.map(({ label, value }) => (
          <div key={label} className="flex flex-col justify-between gap-1">
            <dt className="text-slate-500">{label}</dt>
            <dd className="text-lg font-semibold"><Money value={value} /></dd>
          </div>
        ))}
      </dl>
      <ul className="divide-y border-t text-sm md:hidden">
        {report.accounts.map((row) => (
          <li key={row.account_id} className="space-y-1 py-3 last:pb-0">
            <div className="flex items-baseline justify-between gap-3">
              <span className="min-w-0 wrap-break-word font-medium">{row.account_name}</span>
              <span className="shrink-0 text-xs text-slate-500">{t("misc.sales", { count: row.sales })}</span>
            </div>
            <p className="flex justify-between gap-3 text-slate-500">{t("annualReportSection.dividendesBruts2dc")} <span className="text-slate-900"><Money value={row.dividends_gross_eur} /></span></p>
            <p className="flex justify-between gap-3 text-slate-500">{t("annualReportSection.plusValuesRealisees")} <span className="text-slate-900"><Money value={row.realized_eur} /></span></p>
          </li>
        ))}
      </ul>
      <div className="hidden md:block">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{t("annualReportSection.compte")}</TableHead>
              <TableHead className="text-right">{t("annualReportSection.dividendesBruts2dc")}</TableHead>
              <TableHead className="text-right">{t("annualReportSection.plusValuesRealisees")}</TableHead>
              <TableHead className="text-right">{t("annualReportSection.cessions")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {report.accounts.map((row) => (
              <TableRow key={row.account_id}>
                <TableCell className="font-medium">{row.account_name}</TableCell>
                <TableCell className="text-right"><Money value={row.dividends_gross_eur} /></TableCell>
                <TableCell className="text-right"><Money value={row.realized_eur} /></TableCell>
                <TableCell className="text-right tabular-nums">{row.sales}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {(report.warnings ?? []).map((warning) => (
        <p key={warning} className="flex items-start gap-2 text-xs text-slate-600">
          <AlertTriangle className="mt-px h-3.5 w-3.5 shrink-0 text-amber-500" aria-hidden /> <span>{warning}</span>
        </p>
      ))}
    </>
  )
}

/** Récapitulatif fiscal annuel par compte. */
export function AnnualReportSection({ ctx }: { ctx: TaxCtx }) {
  const { t } = useTranslation("tax")
  const { loadingReport, reportFailed, retryReport, report, setYear, year, years } = ctx
  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 space-y-0 p-4 sm:flex-row sm:items-start sm:justify-between md:p-6">
        <div className="space-y-1.5">
          <CardTitle>{t("annualReportSection.declaration")}</CardTitle>
          <CardDescription>{t("annualReportSection.estimationIndicativeNeRemplacePas")}</CardDescription>
        </div>
        <div className="flex items-center gap-2">
          <Select value={String(year)} onValueChange={(v) => setYear(Number(v))}>
            <SelectTrigger className="w-28" aria-label={t("annualReportSection.anneeDeDeclaration")}><SelectValue /></SelectTrigger>
            <SelectContent>
              {years.map((y) => <SelectItem key={y} value={String(y)}>{y}</SelectItem>)}
            </SelectContent>
          </Select>
          <Button variant="outline" className="flex-1 sm:flex-none" onClick={() => exportYear(year, t("annualReportSection.exportImpossible"))}>
            <Download className="mr-2 h-4 w-4" /> {t("annualReportSection.exporterCsv")}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-6 px-4 pb-4 md:px-6 md:pb-6">
        {reportFailed ? (
          <ErrorState message={t("useTaxData.impossibleDeChargerLeRecapitulatif")} onRetry={retryReport} />
        ) : loadingReport || !report ? (
          <Skeleton className="h-40" />
        ) : report.accounts.length === 0 ? (
          <p className="text-sm text-slate-600">{t("annualReportSection.aucunCompteCtoConfigure")}</p>
        ) : (
          <ReportDetails report={report} />
        )}
      </CardContent>
    </Card>
  )
}
