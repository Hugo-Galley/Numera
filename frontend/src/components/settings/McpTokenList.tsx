import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { Trash2 } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { appLocale } from "@/i18n/locale"

export interface McpToken {
  id: number
  name: string
  token_prefix: string
  created_at: string
  last_used_at: string | null
  expires_at?: string | null
  can_write?: boolean
}

const formatDateTime = (value: string | null) =>
  value
    ? new Date(`${value}Z`).toLocaleString(appLocale(), { dateStyle: "short", timeStyle: "short" })
    : i18n.t("misc.neverCap", { ns: "settings" })

function expiryLabel(expiresAt: string | null | undefined): string {
  if (!expiresAt) return i18n.t("misc.tokenNoExpiry", { ns: "settings" })
  if (new Date(`${expiresAt}Z`).getTime() <= Date.now()) return i18n.t("misc.tokenExpired", { ns: "settings" })
  return i18n.t("misc.tokenExpiresOn", { ns: "settings", date: formatDateTime(expiresAt) })
}

/** Tokens MCP existants : droit, dates et révocation. */
export function McpTokenList({ tokens, onRevoke }: { tokens: McpToken[] | null; onRevoke: (token: McpToken) => void }) {
  const { t } = useTranslation("settings")
  return (
    <div className="border-t pt-4 space-y-2">
      <Label className="text-sm font-semibold">{t("mcpAccessCard.tokensActifs")}</Label>
      {tokens === null ? (
        <Skeleton className="h-12 w-full" />
      ) : tokens.length === 0 ? (
        <p className="text-sm text-slate-500 py-2">{t("mcpAccessCard.aucunTokenGenerezEnUn")}</p>
      ) : (
        <ul className="divide-y rounded-md border">
          {tokens.map((token) => (
            <li key={token.id} className="flex items-center justify-between gap-3 p-3">
              <div className="min-w-0 space-y-1">
                <p className="text-sm font-medium truncate">{token.name}</p>
                <Badge variant="outline" className={token.can_write ? "border-amber-200 bg-amber-50 text-[0.6875rem] text-amber-800" : "text-[0.6875rem] text-slate-600"}>
                  {token.can_write ? t("agentEdits.rightWrite") : t("agentEdits.rightRead")}
                </Badge>
                <p className="text-xs text-slate-500">
                  <code>{token.token_prefix}…</code> · {t("misc.createdOn", { date: formatDateTime(token.created_at) })}
                  <span className="block sm:inline"><span className="hidden sm:inline"> · </span>{t("misc.lastUsed", { date: formatDateTime(token.last_used_at) })}</span>
                  <span className="block sm:inline"><span className="hidden sm:inline"> · </span>{expiryLabel(token.expires_at)}</span>
                </p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-10 w-10 shrink-0 p-0 text-rose-600 hover:text-rose-700 hover:bg-rose-50"
                onClick={() => onRevoke(token)}
                aria-label={t("misc.revokeAria", { name: token.name })}
              >
                <Trash2 className="h-4 w-4" />
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
