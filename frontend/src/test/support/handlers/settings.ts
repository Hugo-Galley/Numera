/** Réglages : langue des notifications (envoyée à chaque changement de langue), logos de titres. */
import { http, HttpResponse } from "msw"
import { apiUrl } from "./apiUrl"

export const settingsHandlers = [
  http.put(apiUrl("/notifications/settings"), () => HttpResponse.json({})),
  http.get(apiUrl("/admin/agent-edits"), () => HttpResponse.json({ items: [], total: 0 })),
  // Logos de titres : aucun par défaut, les composants affichent les initiales
  http.get(apiUrl("/logos/securities"), ({ request }) =>
    HttpResponse.json({ refs: new URL(request.url).searchParams.getAll("ticker").map(() => null) }),
  ),
]
