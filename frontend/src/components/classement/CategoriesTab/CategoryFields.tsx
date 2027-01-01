import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { FormSection } from "@/components/forms/FormSection"
import { ICON_OPTIONS, IconComponent } from "@/components/dashboard/IconComponent"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { isOneOf } from "@/lib/guards"
import { formatCurrency, parsePositiveAmount } from "@/lib/utils"
import { CategoryRoleSelect } from "./CategoryRoleSelect"
import { SankeyGroupSelect } from "./SankeyGroupSelect"
import { CATEGORY_TYPES, COLOR_OPTIONS, type Category, type CategoryGroup, type CategoryRole } from "./types"

interface Props {
  /** Préfixe des `id` : création et modification ont chacune leur dialogue. */
  idPrefix: string
  name: string
  setName: (value: string) => void
  type: Category["type"]
  setType: (value: Category["type"]) => void
  /** `undefined` : rôle suggéré d'après le nom à la création. */
  role: CategoryRole | null | undefined
  setRole: (value: CategoryRole | null) => void
  group: number | null
  setGroup: (value: number | null) => void
  icon: string
  setIcon: (value: string) => void
  color: string
  setColor: (value: string) => void
  monthlyLimit: string
  setMonthlyLimit: (value: string) => void
  annualLimit: string
  setAnnualLimit: (value: string) => void
  groups: CategoryGroup[]
  createGroup: (name: string) => Promise<number | null>
}

const LABEL = "text-xs font-bold uppercase tracking-wider text-slate-500"

/** Champs d'une catégorie : nom et nature visibles ; apparence, plafonds, rôle et groupe en sections repliées. */
export function CategoryFields(props: Props) {
  const { t } = useTranslation("classement")
  const { idPrefix, name, type, role, group, icon, color, monthlyLimit, annualLimit, groups } = props
  const id = (field: string) => `${idPrefix}-${field}`

  const monthly = parsePositiveAmount(monthlyLimit)
  const annual = parsePositiveAmount(annualLimit)
  const limits = [
    monthly !== null && t("categoryFields.perMonth", { amount: formatCurrency(monthly) }),
    annual !== null && t("categoryFields.perYear", { amount: formatCurrency(annual) }),
  ].filter(Boolean).join(" · ")
  const roleName = role === undefined ? t("categoryRole.auto") : t(`categoryRole.names.${role ?? "none"}`)
  const groupName = groups.find((g) => g.id === group)?.name ?? t("sankeyGroupSelect.aucunGroupe")

  const limitField = (field: string, label: string, placeholder: string, value: string, onChange: (value: string) => void) => (
    <div className="grid gap-2">
      <Label htmlFor={id(field)} className={LABEL}>{label}</Label>
      <Input id={id(field)} type="number" inputMode="decimal" min="0" placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} className="bg-slate-50 border-slate-200" />
    </div>
  )

  return (
    <div className="grid gap-4 py-2">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="grid gap-2">
          <Label htmlFor={id("name")} className={LABEL}>{t("categoryFields.nom")}</Label>
          <Input id={id("name")} placeholder={t("categoryFields.exStreaming")} value={name} onChange={(e) => props.setName(e.target.value)} className="bg-slate-50 border-slate-200" />
        </div>
        <div className="grid gap-2">
          <Label htmlFor={id("type")} className={LABEL}>{t("categoryFields.nature")}</Label>
          <Select value={type} onValueChange={(v) => { if (isOneOf(CATEGORY_TYPES, v)) props.setType(v) }}>
            <SelectTrigger id={id("type")} className="bg-slate-50 border-slate-200"><SelectValue /></SelectTrigger>
            <SelectContent>
              {CATEGORY_TYPES.map((v) => <SelectItem key={v} value={v}>{t(`categoryFields.${v}`)}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      </div>

      <FormSection
        title={t("categoryFields.appearance")}
        summary={
          <span aria-hidden className="inline-flex h-7 w-7 items-center justify-center rounded-lg align-middle" style={{ backgroundColor: color }}>
            <IconComponent name={icon} className="h-4 w-4 text-white" />
          </span>
        }
      >
        <div className="grid gap-2">
          <Label className={LABEL}>{t("categoryFields.icone")}</Label>
          <div className="grid max-h-[12.5rem] grid-cols-6 gap-1 overflow-y-auto pr-2 custom-scrollbar sm:grid-cols-10">
            {ICON_OPTIONS.map((iconName) => (
              <button
                key={iconName}
                type="button"
                aria-label={i18n.t("misc.iconLabel", { ns: "classement", name: iconName })}
                aria-pressed={icon === iconName}
                onClick={() => props.setIcon(iconName)}
                className={`p-3 sm:p-2 rounded-lg flex items-center justify-center transition-all ${icon === iconName ? "bg-slate-900 text-white" : "hover:bg-slate-200 text-slate-500"}`}
              >
                <IconComponent name={iconName} className="h-4 w-4" />
              </button>
            ))}
          </div>
        </div>
        <div className="grid gap-2">
          <Label className={LABEL}>{t("categoryFields.couleur")}</Label>
          <div className="flex flex-wrap gap-2">
            {COLOR_OPTIONS.map((opt) => (
              <button
                key={opt.name}
                type="button"
                aria-pressed={color === opt.value}
                onClick={() => props.setColor(opt.value)}
                className={`h-10 w-10 sm:h-8 sm:w-8 rounded-full border-4 transition-all ${color === opt.value ? "border-slate-300 scale-110" : "border-transparent hover:scale-105"}`}
                style={{ backgroundColor: opt.value }}
                title={opt.name}
              />
            ))}
          </div>
        </div>
        <div className="theme-island flex items-center gap-4 rounded-2xl bg-slate-900 p-3 text-white">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl" style={{ backgroundColor: color }}>
            <IconComponent name={icon} className="h-6 w-6 text-white" />
          </div>
          <p className="text-sm font-bold">{name || i18n.t("misc.categoryNamePreview", { ns: "classement" })}</p>
        </div>
      </FormSection>

      <FormSection title={t("categoryFields.limits")} summary={limits || t("categoryFields.noLimit")}>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {limitField("monthly-limit", t("categoryFields.limiteMensuelle"), t("categoryFields.ex200"), monthlyLimit, props.setMonthlyLimit)}
          {limitField("annual-limit", t("categoryFields.limiteAnnuelle"), t("categoryFields.ex2400"), annualLimit, props.setAnnualLimit)}
        </div>
      </FormSection>

      <FormSection title={t("categoryFields.roleAndGroup")} summary={`${roleName} · ${groupName}`}>
        <CategoryRoleSelect id={id("role")} value={role} onChange={props.setRole} />
        <div className="grid gap-2">
          <Label htmlFor={id("group")} className={LABEL}>{t("categoryFields.groupePourSankey")}</Label>
          <SankeyGroupSelect id={id("group")} value={group} onChange={props.setGroup} groups={groups} onCreate={props.createGroup} />
        </div>
      </FormSection>
    </div>
  )
}
