import type { ApiResponse } from "@/lib/api/types"

export type LinkTarget = { id: number; name: string }

/** Comptes Numera qu'une banque peut alimenter : courants et épargne, actifs. */
export const linkTargets = (accounts: ApiResponse<"/accounts", "get">): LinkTarget[] =>
  accounts.filter((a) => a.active && (a.type === "courant" || a.type === "epargne")).map((a) => ({ id: a.id, name: a.name }))
