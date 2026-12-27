import { useEffect, useRef, useState, type ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { ArrowLeft, ArrowRight } from "lucide-react"
import { Button } from "@/components/ui/button"
import { DialogFooter } from "@/components/ui/dialog"
import { cn } from "@/lib/utils"

export interface GuideStep {
  id: string
  title: string
  content: ReactNode
  /** Rend `false` (et montre l'erreur) s'il manque quelque chose à cette étape : on n'avance pas. */
  check?: () => boolean
}

interface Props {
  steps: GuideStep[]
  busy: boolean
  onCancel: () => void
  onSubmit: () => void
  /** Appelé à chaque changement d'étape (effacer les erreurs affichées). */
  onStep?: () => void
}

/** Création en étapes dans une pop-in : progression, contenu de l'étape, « Précédent » / « Suivant » puis « Enregistrer ». */
export function StepGuide({ steps, busy, onCancel, onSubmit, onStep }: Props) {
  const { t } = useTranslation("common")
  const [index, setIndex] = useState(0)
  const heading = useRef<HTMLHeadingElement>(null)
  const moved = useRef(false)
  const step = steps[index]

  // Clavier et lecteur d'écran : la nouvelle étape est annoncée, le focus ne reste pas sur un bouton disparu
  useEffect(() => {
    if (moved.current) heading.current?.focus()
  }, [index])

  const go = (target: number) => {
    moved.current = true
    onStep?.()
    setIndex(target)
  }

  return (
    <>
      <div className="grid gap-4 py-2">
        <div className="space-y-2">
          <div aria-hidden className="flex gap-1.5">
            {steps.map(({ id }, i) => (
              <span key={id} className={cn("h-1 flex-1 rounded-full", i <= index ? "bg-slate-900" : "bg-slate-200")} />
            ))}
          </div>
          <p className="text-xs text-slate-500">{t("guide.progress", { step: index + 1, total: steps.length })}</p>
          <h3 ref={heading} tabIndex={-1} className="text-base font-semibold text-slate-900 outline-none">{step.title}</h3>
        </div>
        {step.content}
      </div>

      <DialogFooter className="gap-2 sm:justify-between">
        {index > 0 ? (
          <Button variant="outline" className="h-11 sm:h-10" onClick={() => go(index - 1)} disabled={busy}>
            <ArrowLeft className="h-4 w-4" /> {t("guide.previous")}
          </Button>
        ) : (
          <Button variant="outline" className="h-11 sm:h-10" onClick={onCancel}>{t("actions.cancel")}</Button>
        )}
        {index < steps.length - 1 ? (
          <Button className="h-11 sm:h-10" onClick={() => { if (step.check?.() ?? true) go(index + 1) }}>
            {t("guide.next")} <ArrowRight className="h-4 w-4" />
          </Button>
        ) : (
          <Button className="h-11 sm:h-10" onClick={onSubmit} disabled={busy}>
            {busy ? t("actions.saving") : t("actions.save")}
          </Button>
        )}
      </DialogFooter>
    </>
  )
}
