/** `lib/api/accounts.ts`. Par défaut, seules les connexions automatiques (alpha) répondent, désactivées ; chaque test déclare le reste avec `server.use(...)`. */
import { http, HttpResponse, type HttpHandler } from "msw"
import { apiUrl } from "./apiUrl"

export const accountsHandlers: HttpHandler[] = [http.get(apiUrl("/connections/settings"), () => HttpResponse.json({ enabled: false }))]

/** `GET /accounts` → la liste donnée (`server.use(listAccounts([...]))`). */
export const listAccounts = (accounts: object[]) => http.get(apiUrl("/accounts"), () => HttpResponse.json(accounts))
