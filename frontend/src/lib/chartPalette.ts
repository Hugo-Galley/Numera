/**
 * Palette catégorielle des graphiques de répartition (comptes, classes d'actifs, secteurs, treemap).
 *
 * Teintes moyennes en hexadécimal, lisibles sur fond clair comme sur fond sombre (contraste ≥ 3:1 avec le blanc
 * et avec l'ardoise 900) : elles ne passent pas par les variables de thème, donc restent valables en
 * `style={{ backgroundColor }}` où `styles.css` n'inverse rien. Pas de gris (réservé au « Non classé ») ni de rose
 * (réservé aux pertes).
 */
export const CATEGORY_COLORS = [
  "#6366f1", // indigo 500
  "#059669", // emerald 600
  "#d97706", // amber 600
  "#ec4899", // pink 500
  "#0891b2", // cyan 600
  "#8b5cf6", // violet 500
  "#ea580c", // orange 600
  "#65a30d", // lime 600
] as const

/** Couleur neutre (ardoise 500) des parts non classées. */
export const NEUTRAL_COLOR = "#64748b"

/** Libellé renvoyé par le backend pour une part sans classification (`domain/investments.py::UNCLASSIFIED`). */
export const UNCLASSIFIED_NAME = "Non classé"

/** Couleur de la `index`-ième catégorie ; une part « Non classé » est toujours neutre. */
export function categoryColor(index: number, name?: string | null): string {
  if (name === UNCLASSIFIED_NAME) return NEUTRAL_COLOR
  return CATEGORY_COLORS[index % CATEGORY_COLORS.length]
}

/**
 * Couleurs nommées des graphiques (axes, grilles, séries). Les gris sont rebranchés en sombre par
 * `styles.css` (attributs SVG) ; les teintes de série restent lisibles dans les deux thèmes.
 */
export const CHART_COLORS = {
  positive: "#10b981", // emerald 500 : revenus, gains
  negative: "#f43f5e", // rose 500 : dépenses, pertes
  primary: "#3b82f6", // blue 500 : série principale
  warning: "#f59e0b", // amber 500
  accent: "#6366f1", // indigo 500
  violet: "#8b5cf6", // violet 500
  orange: "#f97316", // orange 500
  pink: "#ec4899", // pink 500
  ink: "#0f172a", // slate 900 : texte fort, série de référence
  axis: "#64748b", // slate 500 : graduations
  muted: "#94a3b8", // slate 400 : graduations secondaires
  line: "#cbd5e1", // slate 300 : traits discrets
  grid: "#f1f5f9", // slate 100 : grille
  gridStrong: "#e2e8f0", // slate 200 : grille marquée
  hover: "#f8fafc", // slate 50 : survol d'une barre
} as const

/**
 * Nuancier proposé à l'utilisateur pour une catégorie, un marchand ou un tag (valeur enregistrée en base :
 * ne pas changer une valeur existante, seulement en ajouter).
 */
export const COLOR_CHOICES = [
  { name: "Emerald", value: "#10b981" },
  { name: "Blue", value: "#3b82f6" },
  { name: "Indigo", value: "#6366f1" },
  { name: "Violet", value: "#8b5cf6" },
  { name: "Pink", value: "#ec4899" },
  { name: "Rose", value: "#f43f5e" },
  { name: "Orange", value: "#f97316" },
  { name: "Amber", value: "#f59e0b" },
  { name: "Slate", value: NEUTRAL_COLOR },
  { name: "Black", value: "#0f172a" },
] as const

/** Nuancier des objectifs d'épargne (valeurs enregistrées en base). */
export const GOAL_COLORS = ["#3b82f6", "#10b981", "#8b5cf6", "#f59e0b", "#f43f5e", "#06b6d4", "#ec4899", NEUTRAL_COLOR]
