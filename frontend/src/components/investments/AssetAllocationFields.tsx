import { useTranslation } from "react-i18next"
import { FormSection } from "@/components/forms/FormSection"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { COUNTRIES } from "@/lib/countries"

interface Props {
  assetClass: string
  sector: string
  zone: string
  onAssetClass: (value: string) => void
  onSector: (value: string) => void
  onZone: (value: string) => void
  suggestions: { asset_classes: string[]; sectors: string[] }
}

const LABEL = "text-xs uppercase tracking-wider font-bold text-slate-500"

/** Section repliée « Répartition des actifs » d'un titre : classe, secteur, zone (flux d'investissement et récurrences). */
export function AssetAllocationFields({ assetClass, sector, zone, onAssetClass, onSector, onZone, suggestions }: Props) {
  const { t } = useTranslation("investments")
  const country = COUNTRIES.find((c) => c.code === zone)?.name
  const suggested = (id: string, label: string, placeholder: string, value: string, onChange: (value: string) => void, options: string[]) => (
    <div className="grid gap-2">
      <Label htmlFor={id} className={LABEL}>{label}</Label>
      <Input id={id} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} list={`${id}-list`} />
      <datalist id={`${id}-list`}>{options.map((o) => <option key={o} value={o} />)}</datalist>
    </div>
  )
  return (
    <FormSection title={t("assetAllocation.title")} summary={[assetClass, sector, country].filter(Boolean).join(" · ") || t("assetAllocation.hint")}>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {suggested("aclass", t("assetAllocation.assetClass"), t("assetAllocation.assetClassPlaceholder"), assetClass, onAssetClass, suggestions.asset_classes)}
        {suggested("asector", t("assetAllocation.sector"), t("assetAllocation.sectorPlaceholder"), sector, onSector, suggestions.sectors)}
      </div>
      <div className="grid gap-2">
        <Label htmlFor="azone" className={LABEL}>{t("assetAllocation.zone")}</Label>
        <Select value={zone} onValueChange={onZone}>
          <SelectTrigger id="azone"><SelectValue placeholder={t("assetAllocation.pickCountry")} /></SelectTrigger>
          <SelectContent>
            {COUNTRIES.map((c) => <SelectItem key={c.code} value={c.code}>{c.name}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
    </FormSection>
  )
}
