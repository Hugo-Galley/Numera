/**
 * Garde de type pour une chaîne venue d'un composant (Select, Tabs, `<select>`, paramètre d'URL) :
 * remplace l'assertion `v as Union`, qui laisserait passer une valeur inattendue sans rien dire.
 */
export function isOneOf<T extends string>(values: readonly T[], value: string | null | undefined): value is T {
  return value != null && (values as readonly string[]).includes(value)
}
