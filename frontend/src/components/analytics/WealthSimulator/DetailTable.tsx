import { useTranslation } from "react-i18next"
import { Clock } from "lucide-react"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import type { WealthSimulatorCtx } from "./useWealthSimulator"

/** Tableau détaillé des montants par année. */
export function DetailTable({ ctx }: { ctx: WealthSimulatorCtx }) {
  const { t } = useTranslation("tools")
  const { data, formatCurrency } = ctx
  return (
    <>
      {/* TABLEAU DETAILLE DES MONTANTS */}
      <div className="border border-slate-200 rounded-lg overflow-hidden bg-white shadow-xs">
        <div className="bg-slate-50 px-4 py-2.5 border-b border-slate-200 flex justify-between items-center">
          <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5 text-slate-500" />
            {t("detailTable.tableauAnnuelDetaille")}
          </span>
          <span className="text-[0.6875rem] text-slate-400">{t("detailTable.montantsNetsDImpots")}</span>
        </div>
        {/* Mobile : six colonnes ne tiennent pas en 375 px, une carte par année */}
        <ul aria-label={t("detailTable.tableauAnnuelDetaille")} className="max-h-[22.5rem] divide-y divide-slate-100 overflow-y-auto md:hidden">
          {data?.items?.map((item) => (
            <li key={item.year} className="space-y-1 px-4 py-2.5 text-xs">
              <div className="flex items-baseline justify-between gap-3">
                <span className="font-semibold text-slate-900">{item.year}</span>
                <span className="whitespace-nowrap font-semibold tabular-nums text-indigo-600">{formatCurrency(item.total_value)}</span>
              </div>
              <dl className="grid grid-cols-2 gap-x-3 gap-y-0.5 text-slate-500">
                <dt>{t("detailTable.totalReel")}</dt><dd className="text-right tabular-nums">{formatCurrency(item.total_value_real ?? 0)}</dd>
                <dt>{t("shared.versements")}</dt><dd className="text-right tabular-nums">{formatCurrency(item.total_contributions)}</dd>
                <dt>{t("shared.interets")}</dt><dd className="text-right tabular-nums text-emerald-600">{formatCurrency(item.total_interest)}</dd>
                {item.event_applied && <><dt>{t("detailTable.evenement")}</dt><dd className="wrap-break-word text-right text-amber-600">{item.event_applied}</dd></>}
              </dl>
            </li>
          ))}
        </ul>
        <div className="hidden max-h-[18.125rem] overflow-y-auto md:block">
          <Table>
            <TableHeader className="bg-slate-50/90 sticky top-0 z-10 shadow-[0_1px_0_rgba(0,0,0,0.05)] backdrop-blur-xs">
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-16 py-1.5 text-[0.6875rem] font-bold text-slate-500 uppercase">{t("shared.annee")}</TableHead>
                <TableHead className="text-right py-1.5 text-[0.6875rem] font-bold text-slate-500 uppercase">{t("detailTable.totalNom")}</TableHead>
                <TableHead className="text-right py-1.5 text-[0.6875rem] font-bold text-slate-500 uppercase">{t("detailTable.totalReel")}</TableHead>
                <TableHead className="text-right py-1.5 text-[0.6875rem] font-bold text-slate-500 uppercase">{t("shared.versements")}</TableHead>
                <TableHead className="text-right py-1.5 text-[0.6875rem] font-bold text-slate-500 uppercase">{t("shared.interets")}</TableHead>
                <TableHead className="text-right py-1.5 text-[0.6875rem] font-bold text-slate-500 uppercase">{t("detailTable.evenement")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data?.items?.map((item) => (
                <TableRow key={item.year} className="hover:bg-slate-50/50">
                  <TableCell className="font-medium text-[0.6875rem] py-1.5">{item.year}</TableCell>
                  <TableCell className="text-right font-semibold text-[0.6875rem] py-1.5 amount-blur text-indigo-600">
                    {formatCurrency(item.total_value)}
                  </TableCell>
                  <TableCell className="text-right text-[0.6875rem] py-1.5 amount-blur text-slate-600">
                    {formatCurrency(item.total_value_real ?? 0)}
                  </TableCell>
                  <TableCell className="text-right text-[0.6875rem] py-1.5 amount-blur text-slate-500">
                    {formatCurrency(item.total_contributions)}
                  </TableCell>
                  <TableCell className="text-right text-[0.6875rem] py-1.5 amount-blur text-emerald-600">
                    {formatCurrency(item.total_interest)}
                  </TableCell>
                  <TableCell className="text-right text-[0.6875rem] py-1.5 text-amber-600 max-w-[6.875rem] truncate" title={item.event_applied ?? undefined}>
                    {item.event_applied || "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </div>
    </>
  )
}
