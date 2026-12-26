import { useEffect, useMemo, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Landmark, Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Skeleton } from "@/components/ui/skeleton"
import { ErrorState } from "@/components/layout/ErrorState"
import { getBankingAspsps, postBankingAuthorize, type Aspsp } from "@/lib/api/banking"
import { appLocale } from "@/i18n/locale"
import { errorMessage } from "@/lib/utils"

/** Pays couverts par Enable Banking proposés d'abord (la liste des banques est demandée par pays). */
const COUNTRIES = ["FR", "BE", "LU", "DE", "ES", "IT", "NL", "PT", "AT", "IE", "FI"] as const

/** Logo d'une banque, remplacé par une icône s'il ne charge pas. */
export function BankLogo({ src }: { src?: string }) {
  const [failed, setFailed] = useState(false)
  if (!src || failed) return <Landmark aria-hidden className="h-6 w-6 shrink-0 text-slate-400" />
  return <img src={src} alt="" className="h-6 w-6 shrink-0 rounded object-contain" onError={() => setFailed(true)} />
}

/** Envoie le navigateur vers la banque (nouvelle connexion ou renouvellement d'un consentement). */
export async function goToBank(body: { aspsp_name: string; country: string; renew_session_id?: number }) {
  const { url } = await postBankingAuthorize(body)
  window.location.assign(url)
}

/** Choix de la banque : recherche par nom dans la liste d'Enable Banking, puis redirection vers la banque. */
export function BankPickerDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { t } = useTranslation("banking")
  const [country, setCountry] = useState<string>("FR")
  const [banks, setBanks] = useState<Aspsp[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [search, setSearch] = useState("")
  const [selected, setSelected] = useState<Aspsp | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!open) return
    let cancelled = false
    setBanks(null)
    setLoadError(null)
    setSelected(null)
    getBankingAspsps(`?country=${country}`)
      .then((list) => { if (!cancelled) setBanks(list) })
      .catch((err) => { if (!cancelled) setLoadError(errorMessage(err, t("loadError"))) })
    return () => { cancelled = true }
  }, [open, country, attempt, t])

  const names = useMemo(() => new Intl.DisplayNames([appLocale()], { type: "region" }), [])
  const query = search.trim().toLowerCase()
  const shown = (banks ?? []).filter((b) => b.name.toLowerCase().includes(query))

  const submit = async () => {
    if (!selected) return
    setBusy(true)
    try {
      await goToBank({ aspsp_name: selected.name, country: selected.country })
    } catch (err) {
      toast.error(errorMessage(err, t("error")))
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-sm:max-h-[90dvh] max-sm:overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t("picker.title")}</DialogTitle>
          <DialogDescription>{t("picker.description")}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-3 sm:grid-cols-[8rem_1fr]">
          <div className="grid gap-1">
            <Label htmlFor="bank-country">{t("picker.country")}</Label>
            <select id="bank-country" value={country} onChange={(e) => setCountry(e.target.value)}
              className="h-11 w-full rounded-md border border-slate-200 bg-white px-2 text-base sm:h-10 sm:text-sm">
              {COUNTRIES.map((c) => <option key={c} value={c}>{names.of(c) ?? c}</option>)}
            </select>
          </div>
          <div className="grid gap-1">
            <Label htmlFor="bank-search">{t("picker.search")}</Label>
            <Input id="bank-search" type="search" value={search} onChange={(e) => setSearch(e.target.value)} autoComplete="off" />
          </div>
        </div>
        <div role="listbox" aria-label={t("picker.title")} className="max-h-72 space-y-1 overflow-y-auto">
          {loadError && <ErrorState message={loadError} onRetry={() => setAttempt((n) => n + 1)} />}
          {banks === null && !loadError && [0, 1, 2].map((i) => <Skeleton key={i} className="h-11 w-full" />)}
          {banks !== null && shown.length === 0 && <p className="py-6 text-center text-sm text-slate-500">{t("picker.empty")}</p>}
          {shown.map((bank) => (
            <button key={bank.name} type="button" role="option" aria-selected={selected?.name === bank.name} onClick={() => setSelected(bank)}
              className={`flex min-h-11 w-full items-center gap-3 rounded-md px-3 py-2 text-left text-sm ${selected?.name === bank.name ? "bg-slate-900 text-white" : "hover:bg-slate-100 text-slate-900"}`}>
              <BankLogo src={bank.logo} /><span className="truncate">{bank.name}</span>
            </button>
          ))}
        </div>
        <DialogFooter>
          <Button className="h-11 w-full sm:h-10 sm:w-auto" disabled={!selected || busy} onClick={submit}>
            {busy && <Loader2 className="h-4 w-4 animate-spin" />}{busy ? t("picker.redirecting") : t("picker.continue")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
