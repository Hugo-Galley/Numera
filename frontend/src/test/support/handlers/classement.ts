/** `lib/api/classement.ts`. Chaque test déclare ses réponses avec `server.use(...)` ou complète ce fichier. */
import { http, HttpResponse, type HttpHandler } from "msw"
import { apiUrl } from "./apiUrl"

export const classementHandlers: HttpHandler[] = [
  // Lu par l'onglet Catégories à chaque ouverture : aucun groupe par défaut
  http.get(apiUrl("/category-groups"), () => HttpResponse.json([])),
]
