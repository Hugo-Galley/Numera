/** `lib/api/recurring.ts`. Par défaut, aucun compte relié à une banque : rien n'est attendu. Le reste se déclare avec `server.use(...)`. */
import { http, HttpResponse, type HttpHandler } from "msw"
import { makeExpected } from "../expected"
import { apiUrl } from "./apiUrl"

export const recurringHandlers: HttpHandler[] = [
  http.get(apiUrl("/recurring-transactions/expected"), () => HttpResponse.json(makeExpected())),
]
