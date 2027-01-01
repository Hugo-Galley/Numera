import { appLocale } from "@/i18n/locale"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { HeartPulse, Sparkles, AlertTriangle, X } from "lucide-react"
import { 
  Card, 
  CardContent, 
  CardHeader, 
  CardTitle,
  CardDescription
} from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { formatCurrency } from "@/lib/utils"
import { toast } from "sonner"
import { postAnalyticsInsightsDismiss } from "@/lib/api/analytics"
import i18n from "i18next"
import type { Insights } from "../types"
import { logger } from "@/lib/logger"

/** Valeur d'un indicateur avec son unité, à la française : « 1 480,99 € », « 64,3 % », « 19,1 mois ». */
function formatValue(value: number, unit: string | undefined, displayCurrency: string) {
  if (unit === "€" || !unit) return formatCurrency(value)
  // Autre unité que « % » et « mois » : symbole de la devise du compte affiché
  if (unit !== "%" && unit !== "mois") return formatCurrency(value, displayCurrency)
  const text = value.toLocaleString(appLocale(), { maximumFractionDigits: 1 })
  // L'API renvoie l'unité « mois » en français : on la rend dans la langue de l'interface
  const label = unit === "mois" ? i18n.t("insights.unitMonths", { ns: "dashboard" }) : unit
  return `${text}\u00a0${label}`
}

interface InsightsTabProps {
  insights: Insights | null
  /** Devise de la vue : celle des valeurs dont l'unité n'est ni « € », ni « % », ni « mois ». */
  displayCurrency?: string
}

export function InsightsTab({ insights, displayCurrency = "EUR" }: InsightsTabProps) {
  const { t } = useTranslation("dashboard")
  const [dismissedKeys, setDismissedKeys] = useState<string[]>([])

  const handleDismiss = async (key: string) => {
    setDismissedKeys(prev => [...prev, key])
    try {
      await postAnalyticsInsightsDismiss({ key })
    } catch (err) {
      logger.error('Failed to dismiss insight permanently', err)
      // Rejet optimiste annulé : l'insight revient et l'utilisateur est prévenu
      setDismissedKeys(prev => prev.filter(k => k !== key))
      toast.error(t("insights.dismissError"))
    }
  }

  const visibleInsights = insights?.insights?.filter(
    (insight) => !dismissedKeys.includes(insight.key)
  ) || []

  return (
    <div className="grid grid-cols-1 gap-5 md:gap-8 lg:grid-cols-12">
      <Card className="theme-island lg:col-span-4 shadow-xs border-slate-100 overflow-hidden bg-linear-to-br from-slate-900 to-slate-800 text-white">
        <CardHeader className="pb-2">
          <CardTitle className="text-lg flex items-center gap-2">
            <HeartPulse className="h-5 w-5 text-emerald-400" />
            {t("insights.healthTitle")}
          </CardTitle>
          <CardDescription className="text-slate-400">{t("insights.healthSubtitle")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col items-center justify-center py-6 md:py-10">
          <div className="relative flex items-center justify-center">
            <svg className="w-48 h-48 transform -rotate-90">
              <circle
                cx="96"
                cy="96"
                r="88"
                stroke="currentColor"
                strokeWidth="12"
                fill="transparent"
                className="text-slate-700"
              />
              <circle
                cx="96"
                cy="96"
                r="88"
                stroke="currentColor"
                strokeWidth="12"
                fill="transparent"
                strokeDasharray={552.92}
                strokeDashoffset={552.92 - (552.92 * (insights?.health_score?.total_score || 0)) / 100}
                strokeLinecap="round"
                className={`${
                  (insights?.health_score?.total_score || 0) > 70 ? "text-emerald-400" : (insights?.health_score?.total_score || 0) > 40 ? "text-amber-400" : "text-rose-400"
                } transition-all duration-1000 ease-out`}
              />
            </svg>
            <div className="absolute text-center">
              <span className="text-5xl font-black">{Math.round(insights?.health_score?.total_score || 0)}</span>
              <span className="text-slate-400 block text-sm font-bold mt-1">{t("insights.outOf")}</span>
            </div>
          </div>
          
          <div className="grid grid-cols-2 gap-3 md:gap-4 w-full mt-6 md:mt-10">
            {insights?.health_score?.metrics.map((m) => (
              <div key={m.name} className="bg-slate-800/50 p-3 rounded-2xl border border-slate-700/50">
                <p className="text-[0.6875rem] uppercase font-black text-slate-400 tracking-wider mb-1">{m.name}</p>
                <p className="text-sm font-bold flex items-center justify-between">
                  {formatValue(m.value, m.unit, displayCurrency)}
                  <span className={`h-1.5 w-1.5 rounded-full ${m.status === 'good' ? 'bg-emerald-400' : m.status === 'warning' ? 'bg-amber-400' : 'bg-rose-400'}`} />
                </p>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <div className="lg:col-span-8 space-y-4 md:space-y-6">
        <h3 className="text-lg md:text-xl font-bold text-slate-900 flex items-center gap-2">
          <Sparkles className="h-5 w-5 text-amber-500" />
          {t("insights.analysisTitle")}
        </h3>
        <div className="grid grid-cols-1 gap-4">
          {visibleInsights.map((insight) => (
            <Card key={insight.key} className={`shadow-xs border-l-4 ${
              insight.type === 'anomaly' ? 'border-l-amber-500' : 'border-l-emerald-500'
            } hover:bg-slate-50 transition-colors group relative`}>
              <CardHeader className="p-4 md:p-5">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex min-w-0 gap-3 md:gap-4">
                    <div className={`mt-1 h-fit shrink-0 p-2 rounded-xl ${
                      insight.type === 'anomaly' ? 'bg-amber-100 text-amber-600' : 'bg-emerald-100 text-emerald-600'
                    }`}>
                      {insight.type === 'anomaly' ? <AlertTriangle className="h-5 w-5" /> : <Sparkles className="h-5 w-5" />}
                    </div>
                    <div className="min-w-0">
                      <CardTitle className="text-base md:text-lg font-bold text-slate-900 wrap-break-word">{insight.title}</CardTitle>
                      <CardDescription className="text-slate-600 mt-1">{insight.description}</CardDescription>
                      {insight.value && (
                        <Badge variant="outline" className={`mt-2 md:hidden whitespace-nowrap ${insight.type === 'anomaly' ? 'text-amber-700 bg-amber-50' : 'text-emerald-700 bg-emerald-50'}`}>
                          {insight.type === 'anomaly' ? "+" : ""}{formatValue(insight.value, insight.unit, displayCurrency)}
                        </Badge>
                      )}
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-3">
                    {insight.value && (
                      <Badge variant="outline" className={`hidden md:inline-flex whitespace-nowrap ${insight.type === 'anomaly' ? 'text-amber-700 bg-amber-50' : 'text-emerald-700 bg-emerald-50'}`}>
                        {insight.type === 'anomaly' ? "+" : ""}{formatValue(insight.value, insight.unit, displayCurrency)}
                      </Badge>
                    )}
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-10 w-10 md:h-8 md:w-8 text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                      onClick={() => handleDismiss(insight.key)}
                      title={t("insights.dismiss")}
                    >
                      <X className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              </CardHeader>
            </Card>
          ))}
          {visibleInsights.length === 0 && (
            <div className="py-12 md:py-20 px-4 text-center bg-slate-50 rounded-3xl border border-dashed">
              <p className="text-slate-400 font-medium">{t("insights.empty")}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
