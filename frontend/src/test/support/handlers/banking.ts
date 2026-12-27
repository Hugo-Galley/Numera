/** `lib/api/banking.ts`. Par défaut Enable Banking n'est pas configuré (l'en-tête des comptes courants le lit à chaque rendu) et aucun compte n'est relié. */
import { http, HttpResponse, type HttpHandler } from "msw"
import { apiUrl } from "./apiUrl"

export const NOT_CONFIGURED = { app_id: null, has_private_key: false, redirect_url: "", configured: false }

export const bankingHandlers: HttpHandler[] = [
  http.get(apiUrl("/banking/settings"), () => HttpResponse.json(NOT_CONFIGURED)),
  http.get(apiUrl("/banking/links"), () => HttpResponse.json([])),
]
