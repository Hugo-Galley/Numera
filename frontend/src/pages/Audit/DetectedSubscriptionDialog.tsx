import { useTranslation } from "react-i18next"
import { DetectedQuestion } from "@/components/recurring/DetectedQuestion"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { isDetectedSubscription, type ActionItem } from "./types"

interface Props {
  action: ActionItem
  onAnswered: () => Promise<void>
  onClose: () => void
}

/** Dépense récurrente repérée : abonnement, autre récurrence, ou non. Fermer la fenêtre ne décide rien. */
export function DetectedSubscriptionDialog({ action, onAnswered, onClose }: Props) {
  const { t } = useTranslation("recurring")
  const detected = action.metadata
  if (!isDetectedSubscription(detected)) return null
  const finish = () => {
    onClose()
    return onAnswered()
  }
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{action.title}</DialogTitle>
          <DialogDescription>{t("detected.hint")}</DialogDescription>
        </DialogHeader>
        <DetectedQuestion detected={detected} onAnswered={finish} />
      </DialogContent>
    </Dialog>
  )
}
