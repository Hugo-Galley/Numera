import { dateLocale } from "@/i18n/locale"
import { useState } from "react"
import { useTranslation } from "react-i18next"
import { BookMarked, Pencil, Plus, Trash2 } from "lucide-react"
import { format, parseISO } from "date-fns"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import type { FinancialEvent } from "@/components/dashboard/useDashboardData"
import { useSubmit } from "@/hooks/useSubmit"
import { todayLocal } from "@/lib/dates"
import { errorMessage } from "@/lib/utils"
import { useConfirm } from "@/providers/ConfirmProvider"
import { deleteFinancialEventsById, patchFinancialEventsById, postFinancialEvents } from "@/lib/api/analytics"

interface AccountOption {
  id: number
  name: string
  active?: boolean
}

interface Props {
  events: FinancialEvent[]
  accounts: AccountOption[]
  onChanged: () => void
}

const NO_ACCOUNT = "none"

/** Journal des décisions financières : notes datées affichées comme repères sur les courbes. */
export function DecisionJournal({ events, accounts, onChanged }: Props) {
  const { t } = useTranslation("dashboard")
  const { t: tc } = useTranslation()
  const confirm = useConfirm()
  const [editing, setEditing] = useState<FinancialEvent | null>(null)
  const [open, setOpen] = useState(false)
  const [day, setDay] = useState(todayLocal())
  const [title, setTitle] = useState("")
  const [note, setNote] = useState("")
  const [accountId, setAccountId] = useState(NO_ACCOUNT)

  const openForm = (event: FinancialEvent | null) => {
    setEditing(event)
    setDay(event?.date ?? todayLocal())
    setTitle(event?.title ?? "")
    setNote(event?.note ?? "")
    setAccountId(event?.account_id ? String(event.account_id) : NO_ACCOUNT)
    setOpen(true)
  }

  const [handleSave, saving] = useSubmit(async () => {
    if (!title.trim() || !day) {
      toast.error(t("journal.needDateTitle"))
      return
    }
    const payload = {
      date: day,
      title: title.trim(),
      note: note.trim() || null,
      account_id: accountId === NO_ACCOUNT ? null : Number(accountId),
    }
    try {
      if (editing) await patchFinancialEventsById(editing.id, payload)
      else await postFinancialEvents(payload)
      toast.success(editing ? t("journal.updated") : t("journal.added"))
      setOpen(false)
      onChanged()
    } catch (e) {
      toast.error(errorMessage(e, t("journal.saveError")))
    }
  })

  const handleDelete = async (event: FinancialEvent) => {
    if (!(await confirm(t("journal.confirmDelete", { title: event.title })))) return
    try {
      await deleteFinancialEventsById(event.id)
      toast.success(t("journal.deleted"))
      onChanged()
    } catch (e) {
      toast.error(errorMessage(e, t("journal.deleteError")))
    }
  }

  const selectableAccounts = accounts.filter((a) => a.active !== false || String(a.id) === accountId)

  return (
    <Card className="shadow-xs border-slate-100 overflow-hidden">
      <CardHeader className="bg-slate-50/50 border-b p-4 pb-3 md:p-6 md:pb-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <BookMarked className="h-5 w-5 text-slate-400" />
            <CardTitle className="text-lg">{t("journal.title")}</CardTitle>
          </div>
          <Button size="sm" variant="outline" className="h-10 md:h-8" onClick={() => openForm(null)}>
            <Plus className="mr-1.5 h-4 w-4" /> {tc("actions.add")}
          </Button>
        </div>
        <CardDescription>{t("journal.subtitle")}</CardDescription>
      </CardHeader>
      <CardContent className="p-3 md:p-6">
        {events.length === 0 ? (
          <div className="flex flex-col items-center gap-2 py-8 text-center text-sm text-slate-400">
            <BookMarked className="h-8 w-8 text-slate-300" />
            <p>{t("journal.empty")}</p>
          </div>
        ) : (
          <ul className="max-h-[22.5rem] space-y-2 overflow-y-auto">
            {events.map((event) => (
              <li key={event.id} className="group flex gap-3 rounded-xl border p-3">
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-semibold tabular-nums text-slate-500">
                    {format(parseISO(event.date), "d MMM yyyy", { locale: dateLocale() })}
                    {event.account_name && <span className="font-normal text-slate-400"> · {event.account_name}</span>}
                  </p>
                  <p className="font-medium text-slate-900">{event.title}</p>
                  {event.note && <p className="whitespace-pre-line text-sm text-slate-500">{event.note}</p>}
                </div>
                <div className="flex shrink-0 gap-1 md:opacity-0 md:transition-opacity md:group-hover:opacity-100">
                  <Button size="icon" variant="ghost" className="h-10 w-10 md:h-8 md:w-8" aria-label={tc("actions.edit")} onClick={() => openForm(event)}>
                    <Pencil className="h-4 w-4" />
                  </Button>
                  <Button size="icon" variant="ghost" className="h-10 w-10 md:h-8 md:w-8 text-rose-600" aria-label={tc("actions.delete")} onClick={() => handleDelete(event)}>
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-sm:[&_input]:text-base sm:max-w-[27.5rem] rounded-2xl">
          <DialogHeader>
            <DialogTitle>{editing ? t("journal.editTitle") : t("journal.newTitle")}</DialogTitle>
            <DialogDescription>{t("journal.dialogHint")}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-4">
            <div className="grid gap-2">
              <Label htmlFor="event-date">{tc("actions.date")}</Label>
              <Input id="event-date" type="date" value={day} onChange={(e) => setDay(e.target.value)} />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="event-title">{t("journal.fieldTitle")}</Label>
              <Input id="event-title" maxLength={200} placeholder={t("journal.titlePlaceholder")} value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="event-note">{t("journal.fieldNote")}</Label>
              <textarea
                id="event-note"
                maxLength={1000}
                rows={3}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="w-full rounded-md border border-slate-200 bg-white p-3 text-base md:text-sm"
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="event-account">{t("journal.fieldAccount")}</Label>
              <Select value={accountId} onValueChange={setAccountId}>
                <SelectTrigger id="event-account"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value={NO_ACCOUNT}>{tc("actions.none")}</SelectItem>
                  {selectableAccounts.map((a) => (
                    <SelectItem key={a.id} value={String(a.id)}>{a.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setOpen(false)}>{tc("actions.cancel")}</Button>
            <Button onClick={() => handleSave()} disabled={saving} className="bg-slate-900 text-white">
              {saving ? tc("actions.saving") : tc("actions.save")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  )
}
