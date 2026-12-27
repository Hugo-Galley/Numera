import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { CategoryFields } from "./CategoryFields"
import type { CategoriesTabCtx } from "./useCategoriesTab"

/** Dialogue de modification d'une catégorie. */
export function EditCategoryDialog({ ctx }: { ctx: CategoriesTabCtx }) {
  const { t } = useTranslation("classement")
  const { editOpen, setEditOpen, handleUpdateCategory, handleUpdateCategoryBusy } = ctx
  return (
    <>
      <Dialog open={editOpen} onOpenChange={setEditOpen}>
        <DialogContent className="[&_input]:text-base md:[&_input]:text-sm sm:max-w-[500px]">
          <DialogHeader>
            <DialogTitle className="text-2xl font-bold">{t("editCategoryDialog.modifierLaCategorie")}</DialogTitle>
            <DialogDescription>{t("editCategoryDialog.mettezAJourLesInformations")}</DialogDescription>
          </DialogHeader>
          <CategoryFields
            idPrefix="edit"
            name={ctx.editCatName}
            setName={ctx.setEditCatName}
            type={ctx.editCatType}
            setType={ctx.setEditCatType}
            role={ctx.editCatRole}
            setRole={ctx.setEditCatRole}
            group={ctx.editCatGroup}
            setGroup={ctx.setEditCatGroup}
            icon={ctx.editCatIcon}
            setIcon={ctx.setEditCatIcon}
            color={ctx.editCatColor}
            setColor={ctx.setEditCatColor}
            monthlyLimit={ctx.editMonthlyLimit}
            setMonthlyLimit={ctx.setEditMonthlyLimit}
            annualLimit={ctx.editAnnualLimit}
            setAnnualLimit={ctx.setEditAnnualLimit}
            groups={ctx.groups}
            createGroup={ctx.createGroup}
          />
          <DialogFooter className="gap-2 sm:gap-0">
            <Button variant="ghost" className="h-11 sm:h-10" onClick={() => setEditOpen(false)}>{t("editCategoryDialog.annuler")}</Button>
            <Button onClick={() => handleUpdateCategory()} disabled={handleUpdateCategoryBusy} className="h-11 bg-slate-900 text-white shadow-lg sm:h-10">{t("editCategoryDialog.enregistrerLesModifications")}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
