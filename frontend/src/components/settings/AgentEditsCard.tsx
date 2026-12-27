import { useCallback, useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { PencilLine, Undo2 } from "lucide-react"
import { toast } from "sonner"
import { AgentEditRow, type AgentEdit } from "@/components/settings/AgentEditRow"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { getAdminAgentEdits, postAdminAgentEditsUndo } from "@/lib/api/settings"
import type { ApiResponse } from "@/lib/api/types"
import { errorMessage } from "@/lib/utils"
import { useConfirm } from "@/providers/ConfirmProvider"

type Skipped = ApiResponse<"/admin/agent-edits/undo", "post">["skipped"]

const PAGE = 20

/** Journal des modifications faites par Claude (token MCP autorisé) : avant / après et annulation. */
export function AgentEditsCard({ hasWritableToken }: { hasWritableToken: boolean }) {
  const { t } = useTranslation("settings")
  const confirm = useConfirm()
  const [edits, setEdits] = useState<AgentEdit[]>([])
  const [total, setTotal] = useState(0)
  const [selected, setSelected] = useState<number[]>([])
  const [skipped, setSkipped] = useState<Skipped>([])
  const [busy, setBusy] = useState(false)

  const load = useCallback(async (offset: number) => {
    try {
      const page = await getAdminAgentEdits(`?limit=${PAGE}&offset=${offset}`)
      setEdits((current) => [...current.slice(0, offset), ...page.items])
      setTotal(page.total)
    } catch (error) {
      toast.error(errorMessage(error, t("agentEdits.loadFailed")))
    }
  }, [t])

  useEffect(() => {
    load(0)
  }, [load])

  const undo = async () => {
    const ok = await confirm(t("agentEdits.confirmText", { count: selected.length }), {
      title: t("agentEdits.confirmTitle"), confirmLabel: t("agentEdits.confirm"), cancelLabel: t("agentEdits.keep"),
    })
    if (!ok) return
    setBusy(true)
    try {
      const result = await postAdminAgentEditsUndo({ ids: selected })
      toast.success(t("agentEdits.restored", { count: result.restored }))
      setSkipped(result.skipped)
      setSelected([])
      await load(0)
    } catch (error) {
      toast.error(errorMessage(error, t("agentEdits.undoFailed")))
    } finally {
      setBusy(false)
    }
  }

  if (!hasWritableToken && total === 0) return null

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <PencilLine className="h-5 w-5" />
          {t("agentEdits.title")}
        </CardTitle>
        <CardDescription>{t("agentEdits.intro")}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {skipped.length > 0 && (
          <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
            <p className="font-medium">{t("agentEdits.skippedTitle")}</p>
            <ul>
              {skipped.map((row, index) => (
                <li key={index}>{`${row.label ?? t(`agentEdits.entity.${row.entity}`, row.entity)} : ${row.reason}`}</li>
              ))}
            </ul>
          </div>
        )}
        {edits.length === 0 ? (
          <p className="text-sm text-slate-500">{t("agentEdits.empty")}</p>
        ) : (
          <>
            <ul className="divide-y rounded-md border">
              {edits.map((edit) => (
                <AgentEditRow
                  key={edit.id}
                  edit={edit}
                  selected={selected.includes(edit.id)}
                  onSelect={(value) => setSelected((ids) => (value ? [...ids, edit.id] : ids.filter((id) => id !== edit.id)))}
                />
              ))}
            </ul>
            <div className="flex flex-col gap-2 sm:flex-row sm:justify-between">
              {edits.length < total ? (
                <Button variant="ghost" className="h-11 sm:h-10" onClick={() => load(edits.length)}>{t("agentEdits.more")}</Button>
              ) : <span />}
              <Button variant="outline" className="h-11 gap-2 sm:h-10" disabled={busy || selected.length === 0} onClick={undo}>
                <Undo2 className="h-4 w-4" />
                {t("agentEdits.undoSelection")}
              </Button>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
