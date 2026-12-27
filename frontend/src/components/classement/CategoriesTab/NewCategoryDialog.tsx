import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Plus } from "lucide-react"
import { CategoryFields } from "./CategoryFields"
import type { CategoriesTabCtx } from "./useCategoriesTab"

/** Dialogue de création d'une catégorie. */
export function NewCategoryDialog({ ctx }: { ctx: CategoriesTabCtx }) {
  const { t } = useTranslation("classement")
  const { newOpen, setNewOpen, handleAddCategory, handleAddCategoryBusy } = ctx
  return (
    <>
      <Dialog open={newOpen} onOpenChange={setNewOpen}>
        <DialogTrigger asChild>
          <Button className="bg-slate-900 text-white hover:bg-slate-800 shadow-lg w-full sm:w-auto h-11 sm:h-10">
            <Plus className="h-4 w-4 mr-2" /> {t("newCategoryDialog.nouvelleCategorie")}
          </Button>
        </DialogTrigger>
        <DialogContent className="[&_input]:text-base md:[&_input]:text-sm sm:max-w-[500px]">
          <DialogHeader>
            <DialogTitle className="text-2xl font-bold">{t("newCategoryDialog.nouvelleCategorie")}</DialogTitle>
            <DialogDescription>
              {t("newCategoryDialog.creezUneCategoriePersonnaliseeAvec")}
            </DialogDescription>
          </DialogHeader>
          <CategoryFields
            idPrefix="new"
            name={ctx.newCatName}
            setName={ctx.setNewCatName}
            type={ctx.newCatType}
            setType={ctx.setNewCatType}
            role={ctx.newCatRole}
            setRole={ctx.setNewCatRole}
            group={ctx.newCatGroup}
            setGroup={ctx.setNewCatGroup}
            icon={ctx.newCatIcon}
            setIcon={ctx.setNewCatIcon}
            color={ctx.newCatColor}
            setColor={ctx.setNewCatColor}
            monthlyLimit={ctx.newMonthlyLimit}
            setMonthlyLimit={ctx.setNewMonthlyLimit}
            annualLimit={ctx.newAnnualLimit}
            setAnnualLimit={ctx.setNewAnnualLimit}
            groups={ctx.groups}
            createGroup={ctx.createGroup}
          />
          <DialogFooter className="gap-2 sm:gap-0">
            <Button variant="ghost" className="h-11 sm:h-10" onClick={() => setNewOpen(false)}>{t("newCategoryDialog.annuler")}</Button>
            <Button onClick={() => handleAddCategory()} disabled={handleAddCategoryBusy} className="h-11 bg-slate-900 text-white shadow-lg sm:h-10">{t("newCategoryDialog.creerLaCategorie")}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
