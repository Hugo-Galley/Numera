import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LogoPicker } from "@/components/ui/LogoPicker"
import { cn } from "@/lib/utils"
import { MONTHS } from "./types"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

/** Formulaire, « Plus d'options » : logo, mois exclus et note. */
export function FormOptionsFields({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { formData, setFormData } = ctx
  return (
    <>
      <div className="grid gap-2">
        <Label>{t("formMainFields.logo")}</Label>
        <LogoPicker
          value={formData.logo}
          suggestFor={formData.name}
          onChange={(logo) => setFormData((prev) => ({ ...prev, logo }))}
        />
      </div>

      {formData.frequency === "monthly" && (
        <div role="group" aria-labelledby="excluded-months-label" className="space-y-2">
          <p id="excluded-months-label" className="text-sm font-medium">{t("formScheduleFields.moisIrreguliersExclusions")}</p>
          <p className="text-[11px] text-slate-500">
            {t("formScheduleFields.selectionnezLesMoisOuCe")} <strong className="font-semibold text-slate-700">{t("formScheduleFields.pasDebite")}</strong> {t("formScheduleFields.exNonPreleveEnMai")}
          </p>
          <div className="grid grid-cols-4 sm:grid-cols-6 gap-1.5 pt-1">
            {MONTHS.map((m) => {
              const isExcluded = formData.excluded_months.includes(m.value)
              return (
                <button
                  key={m.value}
                  type="button"
                  aria-pressed={isExcluded}
                  onClick={() => {
                    setFormData(prev => ({
                      ...prev,
                      excluded_months: isExcluded
                        ? prev.excluded_months.filter(val => val !== m.value)
                        : [...prev.excluded_months, m.value].sort((a, b) => a - b)
                    }))
                  }}
                  className={cn(
                    "py-1.5 px-2 text-xs font-medium rounded-md border text-center transition-all",
                    isExcluded
                      ? "bg-rose-50 border-rose-300 text-rose-700 font-bold shadow-2xs line-through"
                      : "bg-white border-slate-200 text-slate-600 hover:border-slate-300 hover:bg-slate-50"
                  )}
                  title={isExcluded ? i18n.t("misc.monthExcluded", { ns: "recurring", label: m.label }) : i18n.t("misc.monthActive", { ns: "recurring", label: m.label })}
                >
                  {m.label}
                </button>
              )
            })}
          </div>
          {formData.excluded_months.length > 0 && (
            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={() => setFormData(prev => ({ ...prev, excluded_months: [] }))}
                className="text-[11px] text-slate-400 hover:text-slate-600 underline"
              >
                {t("formScheduleFields.reinitialiserLesExclusions")}
              </button>
            </div>
          )}
        </div>
      )}

      <div className="grid gap-2">
        <Label htmlFor="note">{t("formScheduleFields.note")}</Label>
        <Input
          id="note"
          value={formData.note}
          onChange={(e) => setFormData({ ...formData, note: e.target.value })}
          placeholder={t("formScheduleFields.noteFacultative")}
        />
      </div>
    </>
  )
}
