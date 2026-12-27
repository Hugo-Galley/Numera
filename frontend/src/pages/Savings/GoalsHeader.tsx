import { useTranslation } from "react-i18next"
import { FormSection } from "@/components/forms/FormSection"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Plus, Target } from "lucide-react"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { GOAL_COLORS } from "./types"
import type { SavingsCtx } from "./useSavings"

/** En-tête des objectifs et dialogue de création / modification. */
export function GoalsHeader({ ctx }: { ctx: SavingsCtx }) {
  const { t } = useTranslation("savings")
  const { accounts, categories, editingGoal, goalForm, handleCreateOrUpdateGoal, handleCreateOrUpdateGoalBusy, isDialogOpen, setEditingGoal, setGoalForm, setIsDialogOpen } = ctx
  const link = [
    accounts.find((a) => String(a.id) === goalForm.account_id)?.name,
    categories.find((c) => String(c.id) === goalForm.category_id)?.name,
    goalForm.keyword,
  ].filter(Boolean).join(" · ")
  return (
    <>
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b pb-3 md:gap-4 md:pb-2">
        <div className="flex items-center gap-2">
          <Target className="h-5 w-5 text-slate-400" />
          <h2 className="text-xl font-bold text-slate-900">{t("goalsHeader.mesObjectifs")}</h2>
        </div>

        <Dialog open={isDialogOpen} onOpenChange={(open) => {
          setIsDialogOpen(open)
          if (!open) {
            setEditingGoal(null)
            setGoalForm({ name: "", target_amount: "", keyword: "", color: GOAL_COLORS[0], deadline: "", account_id: "none", category_id: "none" })
          }
        }}>
          <DialogTrigger asChild>
            <Button className="h-11 w-full rounded-xl shadow-xs sm:h-10 sm:w-auto">
              <Plus className="h-4 w-4 mr-2" />
              {t("goalsHeader.nouvelObjectif")}
            </Button>
          </DialogTrigger>
          <DialogContent className="rounded-2xl sm:max-w-[500px]">
            <DialogHeader>
              <DialogTitle>{editingGoal ? t("goalsHeader.modifierLObjectif") : t("goalsHeader.creerUnObjectif")}</DialogTitle>
              <DialogDescription>
                {t("goalsHeader.liezVotreObjectifAUn")}
              </DialogDescription>
            </DialogHeader>
            <div className="grid gap-4 py-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="grid gap-2">
                  <Label htmlFor="name">{t("goalsHeader.nomDeLObjectif")}</Label>
                  <Input 
                    id="name" 
                    placeholder={t("goalsHeader.exVacancesJapon")} 
                    value={goalForm.name}
                    onChange={(e) => setGoalForm({ ...goalForm, name: e.target.value })}
                  />
                </div>
                <div className="grid gap-2">
                  <Label htmlFor="target">{t("goalsHeader.montantCible")}</Label>
                  <Input 
                    id="target" 
                    type="number" inputMode="decimal" 
                    placeholder="5000" 
                    value={goalForm.target_amount}
                    onChange={(e) => setGoalForm({ ...goalForm, target_amount: e.target.value })}
                  />
                </div>
              </div>

              <div className="grid gap-2">
                <Label htmlFor="deadline">{t("goalsHeader.dateCibleOptionnel")}</Label>
                <Input 
                  id="deadline" 
                  type="date" 
                  value={goalForm.deadline}
                  onChange={(e) => setGoalForm({ ...goalForm, deadline: e.target.value })}
                />
              </div>

              <FormSection title={t("goalsHeader.sectionLink")} summary={link || t("goalsHeader.linkHint")}>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div className="grid gap-2">
                    <Label htmlFor="goals-header-1">{t("goalsHeader.lierAUnCompteOptionnel")}</Label>
                    <Select value={goalForm.account_id} onValueChange={(v) => setGoalForm({ ...goalForm, account_id: v })}>
                      <SelectTrigger id="goals-header-1">
                        <SelectValue placeholder={t("goalsHeader.choisirUnCompte")} />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="none">{t("goalsHeader.aucunCompte")}</SelectItem>
                        {accounts.map(acc => (
                          <SelectItem key={acc.id} value={String(acc.id)}>{acc.name}</SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="grid gap-2">
                    <Label htmlFor="goals-header-2">{t("goalsHeader.lierAUneCategorieOptionnel")}</Label>
                    <Select value={goalForm.category_id} onValueChange={(v) => setGoalForm({ ...goalForm, category_id: v })}>
                      <SelectTrigger id="goals-header-2">
                        <SelectValue placeholder={t("goalsHeader.choisirUneCategorie")} />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="none">{t("goalsHeader.aucuneCategorie")}</SelectItem>
                        {categories.map(cat => (
                          <SelectItem key={cat.id} value={String(cat.id)}>{cat.name}</SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                </div>
                <div className="grid gap-2">
                  <Label htmlFor="keyword">{t("goalsHeader.motCleTagOptionnel")}</Label>
                  <Input 
                    id="keyword" 
                    placeholder={t("goalsHeader.exJapon")} 
                    value={goalForm.keyword}
                    onChange={(e) => setGoalForm({ ...goalForm, keyword: e.target.value })}
                  />
                </div>
              </FormSection>

              <FormSection
                title={t("goalsHeader.couleur")}
                summary={<span aria-hidden className="inline-block h-4 w-4 rounded-full align-middle" style={{ backgroundColor: goalForm.color }} />}
              >
                <div className="grid gap-2">
                                    <div className="flex flex-wrap gap-2">
                    {GOAL_COLORS.map((c) => (
                      <button
                        key={c}
                        type="button"
                        className={`h-10 w-10 rounded-full border-2 transition-all md:h-8 md:w-8 ${goalForm.color === c ? 'border-slate-900 scale-110 shadow-md' : 'border-transparent'}`}
                        style={{ backgroundColor: c }}
                        onClick={() => setGoalForm({ ...goalForm, color: c })}
                        aria-label={`Couleur ${c}`}
                      />
                    ))}
                  </div>
                </div>
              </FormSection>
            </div>
            <DialogFooter>
              <Button onClick={() => handleCreateOrUpdateGoal()} disabled={handleCreateOrUpdateGoalBusy} className="h-11 w-full rounded-xl sm:h-10">
                {editingGoal ? t("goalsHeader.mettreAJour") : t("goalsHeader.creerLObjectif")}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>
    </>
  )
}
