import type { ComponentProps } from "react"
import { ResponsiveContainer } from "recharts"

type ChartContainerProps = ComponentProps<typeof ResponsiveContainer> & (
  /** Alternative texte annoncée par les lecteurs d'écran (titre du graphique, en général celui de sa carte). */
  | { label: string; decorative?: never }
  /** Graphique qui ne fait que doubler un chiffre affiché à côté (sparkline) : masqué aux lecteurs d'écran. */
  | { decorative: true; label?: never }
)

/**
 * `ResponsiveContainer` avec une alternative texte : `role="figure"` + `aria-label` (le contenu reste
 * navigable : Recharts 3 active `accessibilityLayer` par défaut, flèches pour parcourir les points).
 * Garde-fou : `src/test/charts.test.ts`.
 */
export function ChartContainer({ label, decorative, width = "100%", height = "100%", ...props }: ChartContainerProps) {
  const a11y = decorative ? { "aria-hidden": true } : { role: "figure", "aria-label": label }
  return (
    <div {...a11y} className="h-full w-full">
      <ResponsiveContainer width={width} height={height} {...props} />
    </div>
  )
}
