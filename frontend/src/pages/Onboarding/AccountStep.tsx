import { useState } from "react"
import { toast } from "sonner"
import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useSubmit } from "@/hooks/useSubmit"
import { postAccounts } from "@/lib/api/accounts"
import { isOneOf } from "@/lib/guards"
import { errorMessage } from "@/lib/utils"
import type { OnboardingFocus } from "@/providers/OnboardingProvider"

type AccountType = "courant" | "epargne" | "investissement" | "assurance_vie"
const CURRENCIES = ["EUR", "USD", "GBP", "CHF"] as const

/** Types de compte proposés selon les sections suivies (courant toujours possible). */
export function accountTypesFor(focus: readonly OnboardingFocus[]): AccountType[] {
  const types: AccountType[] = ["courant"]
  if (focus.includes("savings")) types.push("epargne")
  if (focus.includes("investments")) types.push("investissement", "assurance_vie")
  return types
}

interface Props {
  focus: readonly OnboardingFocus[]
  created: readonly string[]
  onCreated: (name: string) => void
}

/** Étape 3 : création d'un premier compte (les autres se créent depuis la page Comptes). */
export function AccountStep({ focus, created, onCreated }: Props) {
  const { t } = useTranslation("onboarding")
  const { t: tc } = useTranslation("common")
  const types = accountTypesFor(focus)
  const [name, setName] = useState("")
  const [type, setType] = useState<AccountType>(focus.includes("budget") ? "courant" : types[types.length > 1 ? 1 : 0])
  const [currency, setCurrency] = useState<(typeof CURRENCIES)[number]>("EUR")

  const [create, busy] = useSubmit(async () => {
    const trimmed = name.trim()
    if (!trimmed) {
      toast.error(t("account.nameRequired"))
      return
    }
    try {
      await postAccounts({
        name: trimmed,
        type,
        currency,
        valuation_mode: type === "assurance_vie" ? "snapshot" : "positions",
      })
      toast.success(t("account.created", { name: trimmed }))
      onCreated(trimmed)
      setName("")
    } catch (error) {
      toast.error(errorMessage(error, t("account.error")))
    }
  })

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-bold text-slate-900">{t("account.title")}</h2>
      <p className="text-sm text-slate-500">{t("account.help")}</p>
      {created.length > 0 && <p role="status" className="text-sm font-medium text-emerald-700">{t("account.createdList", { names: created.join(", ") })}</p>}
      <form
        className="grid gap-4 sm:grid-cols-2"
        onSubmit={(event) => {
          event.preventDefault()
          void create()
        }}
      >
        <div className="grid gap-2 sm:col-span-2">
          <Label htmlFor="onboarding-account-name">{t("account.name")}</Label>
          <Input id="onboarding-account-name" value={name} placeholder={t("account.namePlaceholder")} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="grid gap-2">
          <Label htmlFor="onboarding-account-type">{t("account.type")}</Label>
          <Select value={type} onValueChange={(v) => { if (isOneOf(types, v)) setType(v) }}>
            <SelectTrigger id="onboarding-account-type"><SelectValue /></SelectTrigger>
            <SelectContent>
              {types.map((value) => <SelectItem key={value} value={value}>{tc(`accountTypes.${value}`)}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="grid gap-2">
          <Label htmlFor="onboarding-account-currency">{t("account.currency")}</Label>
          <Select value={currency} onValueChange={(v) => { if (isOneOf(CURRENCIES, v)) setCurrency(v) }}>
            <SelectTrigger id="onboarding-account-currency"><SelectValue /></SelectTrigger>
            <SelectContent>
              {CURRENCIES.map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" disabled={busy}>{created.length > 0 ? t("account.another") : t("account.create")}</Button>
        </div>
      </form>
      {focus.includes("loans") && <p className="text-sm text-slate-500">{t("account.loansHint")}</p>}
    </div>
  )
}
