/**
 * Journal du navigateur : n'écrit qu'en développement (`vite dev`, tests). En production, la console
 * reste vide (aucun détail technique exposé) ; l'utilisateur voit l'erreur par un toast ou un `ErrorState`.
 * Seul endroit autorisé à appeler `console` (règle ESLint `no-console`).
 */
const enabled = () => import.meta.env.DEV

export const logger = {
  error: (...args: unknown[]) => { if (enabled()) console.error(...args) },
  warn: (...args: unknown[]) => { if (enabled()) console.warn(...args) },
}
