import i18n from "i18next"
import { useTranslation } from "react-i18next"
import { Archive, ArchiveRestore, Pencil, Trash2 } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { IconComponent } from "@/components/dashboard/IconComponent"
import { categoryTypeLabel } from "@/lib/labels"
import { formatCurrency } from "@/lib/utils"
import type { CategoriesTabCtx } from "./useCategoriesTab"

/** Cartes des catégories. */
export function CategoriesGrid({ ctx }: { ctx: CategoriesTabCtx }) {
  const { t } = useTranslation("classement")
  const { categories, handleDeleteCategory, handleEditClick, handleToggleArchiveCategory, showArchivedCats } = ctx
  return (
    <>
      <div className="grid gap-3 md:gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {categories.filter((cat) => showArchivedCats || !cat.archived).map((cat) => (
          <Card key={cat.id} className={`group hover:border-slate-300 transition-all shadow-xs border-slate-100 overflow-hidden ${cat.archived ? "opacity-60" : ""}`}>
            <CardContent className="p-0">
              <div className="p-3 pl-4 md:p-4 flex items-center gap-3 md:gap-4">
                <div className="h-12 w-12 shrink-0 rounded-2xl flex items-center justify-center shadow-xs" style={{ backgroundColor: cat.color || "#64748b" }}>
                  <IconComponent name={cat.icon} className="h-6 w-6 text-white" />
                </div>
                <div className="flex-1 min-w-0">
                  <p className="font-bold text-slate-900 line-clamp-2 wrap-break-word" title={cat.name}>{cat.name}</p>
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1 mt-1">
                    <Badge variant="outline" className={`
                      text-[11px] uppercase font-black border-none px-0
                      ${cat.type === 'depense' ? 'text-rose-500' : ''}
                      ${cat.type === 'revenu' ? 'text-emerald-500' : ''}
                      ${cat.type === 'neutre' ? 'text-slate-400' : ''}
                    `}>
                      {categoryTypeLabel(cat.type)}
                    </Badge>
                    {cat.group && (
                      <Badge variant="secondary" className="text-[11px] h-5 px-1 bg-slate-100 text-slate-500 border-none font-bold">
                        {cat.group}
                      </Badge>
                    )}
                    {cat.role && (
                      <Badge variant="secondary" title={t("categoryRole.label")} className="text-[11px] min-h-5 px-1 bg-indigo-50 text-indigo-700 border-none font-bold">
                        {t(`categoryRole.names.${cat.role}`)}
                      </Badge>
                    )}
                  </div>
                  {cat.monthly_limit != null && (
                    <p className="text-[11px] text-amber-600 font-semibold mt-0.5">{i18n.t("misc.perMonth", { ns: "classement", amount: formatCurrency(cat.monthly_limit) })}</p>
                  )}
                  {cat.archived && <p className="text-[11px] text-slate-400 font-semibold mt-0.5">{t("categoriesGrid.archivee")}</p>}
                </div>
                <div className="flex shrink-0 gap-0 md:hidden">
                  <Button variant="ghost" size="sm" onClick={() => handleEditClick(cat)} aria-label={t("categoriesGrid.modifier")} className="h-10 w-10 p-0 text-slate-500">
                    <Pencil className="h-4 w-4" />
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => handleToggleArchiveCategory(cat)} aria-label={cat.archived ? t("categoriesGrid.reactiver") : t("categoriesGrid.archiver")} title={cat.archived ? t("categoriesGrid.reactiver") : t("categoriesGrid.archiver")} className="h-10 w-10 p-0 text-slate-500">
                    {cat.archived ? <ArchiveRestore className="h-4 w-4" /> : <Archive className="h-4 w-4" />}
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => handleDeleteCategory(cat.id)} aria-label={t("categoriesGrid.supprimer")} className="h-10 w-10 p-0 text-rose-500 hover:bg-rose-50">
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </div>
              <div className="hidden md:flex px-4 py-3 bg-slate-50/50 border-t justify-end items-center md:opacity-0 md:group-hover:opacity-100 transition-opacity">
                <div className="flex gap-1">
                  <Button aria-label={t("categoriesGrid.modifier")} variant="ghost" size="sm" onClick={() => handleEditClick(cat)} className="h-10 w-10 md:h-8 md:w-8 p-0 text-slate-500 hover:text-slate-900">
                    <Pencil className="h-4 w-4" />
                  </Button>
                  <Button aria-label={cat.archived ? t("categoriesGrid.reactiver") : t("categoriesGrid.archiver")} title={cat.archived ? t("categoriesGrid.reactiver") : t("categoriesGrid.archiver")} variant="ghost" size="sm" onClick={() => handleToggleArchiveCategory(cat)} className="h-10 w-10 md:h-8 md:w-8 p-0 text-slate-500 hover:text-slate-900">
                    {cat.archived ? <ArchiveRestore className="h-4 w-4" /> : <Archive className="h-4 w-4" />}
                  </Button>
                  <Button aria-label={t("categoriesGrid.supprimer")} variant="ghost" size="sm" onClick={() => handleDeleteCategory(cat.id)} className="h-10 w-10 md:h-8 md:w-8 p-0 text-rose-500 hover:text-rose-600 hover:bg-rose-50">
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </>
  )
}
