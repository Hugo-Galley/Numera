import { useTranslation } from "react-i18next"
import { dateLocale } from "@/i18n/locale"
import { Button } from "@/components/ui/button"
import { Calendar } from "@/components/ui/calendar"
import { CalendarIcon } from "lucide-react"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { cn } from "@/lib/utils"
import { format } from "date-fns"
import { FieldError } from "./FieldError"
import { isGenerationPaused } from "./formModel"
import type { RecurringTransactionsCtx } from "./useRecurringTransactions"

/** Formulaire : fréquence, jour, date de début et génération automatique. */
export function FormScheduleFields({ ctx }: { ctx: RecurringTransactionsCtx }) {
  const { t } = useTranslation("recurring")
  const { formData, formView, linkedAccountIds, setFormData } = ctx
  const paused = isGenerationPaused(formData, formView, linkedAccountIds)
  return (
    <>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div className="grid gap-2">
          <Label htmlFor="frequency">{t("formAmountFields.frequence")}</Label>
          <Select
            value={formData.frequency}
            onValueChange={(v) => setFormData({ ...formData, frequency: v })}
          >
            <SelectTrigger id="frequency">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="weekly">{t("formAmountFields.hebdomadaire")}</SelectItem>
              <SelectItem value="monthly">{t("formAmountFields.mensuelle")}</SelectItem>
              <SelectItem value="quarterly">{t("formAmountFields.trimestrielle")}</SelectItem>
              <SelectItem value="yearly">{t("formAmountFields.annuelle")}</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="grid gap-2">
          <Label htmlFor="day_of_month">{t("formAmountFields.jourDuMois")}</Label>
          <Input
            id="day_of_month"
            type="number" inputMode="decimal"
            min="1"
            max="31"
            value={formData.day_of_month}
            onChange={(e) => setFormData({ ...formData, day_of_month: e.target.value })}
          />
          <FieldError ctx={ctx} field="day" />
        </div>
      </div>
      <div className="grid gap-2">
        <Label>{t("formScheduleFields.dateDeDebut")}</Label>
        <Popover>
          <PopoverTrigger asChild>
            <Button
              variant="outline"
              className={cn(
                "w-full justify-start text-left font-normal",
                !formData.start_date && "text-muted-foreground"
              )}
            >
              <CalendarIcon className="mr-2 h-4 w-4" />
              {formData.start_date 
                ? format(new Date(formData.start_date), "dd MMMM yyyy", { locale: dateLocale() })
                : <span>{t("formScheduleFields.choisirUneDate")}</span>
              }
            </Button>
          </PopoverTrigger>
          <PopoverContent className="w-auto p-0">
            <Calendar
              mode="single"
              selected={formData.start_date ? new Date(formData.start_date) : undefined}
              onSelect={(d) => d && setFormData({ ...formData, start_date: format(d, "yyyy-MM-dd") })}
            />
          </PopoverContent>
        </Popover>
      </div>

      <div className="flex items-center justify-between gap-3 p-3 border rounded-md bg-slate-50">
        <div className="space-y-0.5">
          <Label htmlFor="recurring-auto-generate">{t("formScheduleFields.generationAutomatique")}</Label>
          <p id="recurring-auto-generate-hint" className="text-xs text-slate-500">
            {paused ? t("formScheduleFields.paused") : t("formScheduleFields.creerLesTransactionsSansIntervention")}
          </p>
        </div>
        <Checkbox 
          id="recurring-auto-generate"
          aria-describedby="recurring-auto-generate-hint"
          checked={formData.auto_generate}
          onCheckedChange={(checked: boolean | "indeterminate") => setFormData({ ...formData, auto_generate: !!checked })}
        />
      </div>
    </>
  )
}
