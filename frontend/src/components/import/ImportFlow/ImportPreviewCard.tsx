import { AlertCircle, CheckCircle2 } from "lucide-react"
import { useTranslation } from "react-i18next"
import { formatCurrency } from "@/lib/utils"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import type { ImportFlowCtx } from "./useImportFlow"

/** Aperçu des lignes à importer. */
export function ImportPreviewCard({ ctx }: { ctx: ImportFlowCtx }) {
  const { t } = useTranslation("import")
  const preview = ctx.preview!
  const stats: { label: string; value: string | number; tone?: string }[] = [
    { label: t("willImport"), value: preview.new_rows, tone: "text-emerald-600" },
    { label: t("duplicates"), value: preview.duplicate_rows, tone: "text-amber-500" },
    { label: t("ignoredRows"), value: preview.ignored_rows },
  ]
  return (
    <>
      {preview.profile && (
        <div className={`flex items-start gap-2 rounded-2xl border p-4 text-sm ${preview.profile.verified ? "border-emerald-200 bg-emerald-50/50 text-emerald-800" : "border-amber-200 bg-amber-50 text-amber-800"}`}>
          {preview.profile.verified ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" /> : <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />}
          <div>
            <p className="font-bold">{t(preview.profile.detected ? "profileDetected" : "profileChosen", { name: preview.profile.name })}</p>
            {!preview.profile.verified && <p className="text-xs">{t("profileUnverified")}</p>}
          </div>
        </div>
      )}
      <Card className="shadow-xs border-slate-100 overflow-hidden">
        <CardHeader className="bg-slate-50/50 border-b">
          <CardTitle className="text-lg">{t("summaryTitle")}</CardTitle>
          <CardDescription>
            {ctx.selectedAccountId ? t("summaryHint") : t("summaryNoAccount")}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 p-4 sm:p-6 grid-cols-3">
          {stats.map((stat) => (
            <div key={stat.label} className="rounded-2xl border border-slate-100 bg-white p-3 shadow-xs">
              <p className="text-[0.6875rem] uppercase font-black text-slate-400 tracking-widest">{stat.label}</p>
              <p className={`mt-1 text-2xl font-extrabold ${stat.tone ?? "text-slate-900"}`}>{stat.value}</p>
            </div>
          ))}
          {preview.first_date && preview.last_date && (
            <p className="col-span-3 text-xs font-medium text-slate-500">
              {t("period", { from: preview.first_date, to: preview.last_date })} · {t("totalIn")} {formatCurrency(preview.total_in)} · {t("totalOut")} {formatCurrency(preview.total_out)}
            </p>
          )}
        </CardContent>
      </Card>
      <Card className="shadow-xs border-slate-100 overflow-hidden">
        <CardHeader className="bg-slate-50/50 border-b">
          <CardTitle className="text-lg">{t("previewTitle")}</CardTitle>
          <CardDescription>{t("previewHint")}</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          <ul className="divide-y divide-slate-100 md:hidden">
            {preview.preview.map((row, i) => (
              <li key={i} className={`flex items-center justify-between gap-3 px-4 py-3 ${row.error ? "bg-rose-50" : row.duplicate ? "opacity-50" : ""}`}>
                <div className="min-w-0">
                  <div className="truncate text-sm font-bold text-slate-900">{row.Commercant}{row.duplicate && <Badge variant="outline" className="ml-2 h-5 border-amber-200 py-0 text-[0.6875rem] text-amber-600">{t("duplicateBadge")}</Badge>}</div>
                  {row.error && <p className="text-xs font-medium text-rose-600">{t("line", { line: row.line, error: row.error })}</p>}
                  <div className="mt-0.5 flex items-center gap-2 text-xs text-slate-500">
                    <span>{row.Date}</span>
                    <Badge variant="outline" className="h-5 max-w-40 truncate border-slate-200 py-0 text-[0.6875rem] font-bold text-slate-600">{row.Categorie}</Badge>
                  </div>
                </div>
                <span className="shrink-0 whitespace-nowrap text-sm font-black tabular-nums text-slate-900">{row.Montant}€</span>
              </li>
            ))}
          </ul>
          <div className="hidden overflow-x-auto md:block">
            <Table>
              <TableHeader>
                <TableRow className="bg-slate-50/50 hover:bg-slate-50/50 border-b border-slate-100">
                  <TableHead className="text-[0.6875rem] uppercase font-black tracking-widest text-slate-400">{t("columns.date")}</TableHead>
                  <TableHead className="text-[0.6875rem] uppercase font-black tracking-widest text-slate-400">{t("columns.type")}</TableHead>
                  <TableHead className="text-[0.6875rem] uppercase font-black tracking-widest text-slate-400">{t("columns.merchant")}</TableHead>
                  <TableHead className="text-[0.6875rem] uppercase font-black tracking-widest text-slate-400">{t("columns.category")}</TableHead>
                  <TableHead className="text-right text-[0.6875rem] uppercase font-black tracking-widest text-slate-400">{t("columns.amount")}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {preview.preview.map((row, i) => (
                  <TableRow key={i} className={`border-b border-slate-50 transition-colors ${row.error ? "bg-rose-50 hover:bg-rose-50" : row.duplicate ? "opacity-50" : "hover:bg-slate-50/30"}`}>
                    <TableCell className="text-xs text-slate-500 font-medium">{row.Date}</TableCell>
                    <TableCell className="text-xs text-slate-500 font-medium">{row.Type}</TableCell>
                    <TableCell className="font-bold text-xs text-slate-900">
                      {row.Commercant}
                      {row.duplicate && <Badge variant="outline" className="ml-2 h-5 border-amber-200 py-0 text-[0.6875rem] text-amber-600">{t("duplicateBadge")}</Badge>}
                      {row.error && <span className="block font-medium text-rose-600">{t("line", { line: row.line, error: row.error })}</span>}
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline" className="text-[0.6875rem] font-bold py-0 h-5 border-slate-200 text-slate-600">
                        {row.Categorie}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right text-xs font-black text-slate-900">{row.Montant}€</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>
    </>
  )
}
