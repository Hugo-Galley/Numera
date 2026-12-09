import { BrandMark } from "./BrandMark"
import { Suspense, useEffect, useRef } from "react"
import { Outlet, useLocation } from "react-router-dom"
import { useTranslation } from "react-i18next"
import { Sidebar } from "./Sidebar"
import { Omnibox } from "./Omnibox"
import { Toaster } from "@/components/ui/sonner"
import { Button } from "@/components/ui/button"
import { Eye, EyeOff, FlaskConical, Search } from "lucide-react"
import { MobileNav } from "./MobileNav"
import { useUI } from "@/providers/UIProvider"
import { useAuth } from "@/providers/AuthProvider"
import { OnboardingProvider } from "@/providers/OnboardingProvider"
import { WorkTimeProvider } from "@/providers/WorkTimeProvider"
import { PageLoader } from "./PageLoader"
import { ErrorBoundary } from "./ErrorBoundary"
import { PwaExtras } from "./PwaExtras"
import { DrilldownSheet } from "@/components/transactions/DrilldownSheet"
import { useDemoMode } from "@/hooks/useDemoMode"

// « Ouvrir montants masqués » (Paramètres → Général) : appliqué une seule fois par ouverture de l'app
let privacyOnStartChecked = false

export function AppLayout() {
  const { t } = useTranslation("nav")
  const { isPrivacyMode, togglePrivacyMode, setPrivacyMode, setSearchOpen } = useUI()
  const { profile } = useAuth()
  const isDemo = useDemoMode()

  useEffect(() => {
    if (!profile || privacyOnStartChecked) return
    privacyOnStartChecked = true
    if (profile.privacy_on_start) setPrivacyMode(true)
  }, [profile, setPrivacyMode])
  const mainRef = useRef<HTMLElement>(null)
  const { pathname } = useLocation()

  return (
    <OnboardingProvider>
    <WorkTimeProvider>
      <div className="flex h-dvh w-full overflow-x-hidden bg-slate-50/50 flex-col md:flex-row">
        {/* En-tête mobile : marque + confidentialité + recherche ; la navigation est dans MobileNav */}
        <header className="flex h-14 items-center justify-between border-b bg-white px-4 md:hidden shrink-0 pt-[env(safe-area-inset-top)] box-content">
          <div className="flex items-center">
            <BrandMark className="mr-2 h-6 w-6" />
            <span className="text-lg font-bold tracking-tight text-slate-900">Numera</span>
          </div>
          <div className="flex items-center">
            <Button variant="ghost" size="icon" className="h-11 w-11" onClick={togglePrivacyMode} aria-label={isPrivacyMode ? t("privacy.showAmounts") : t("privacy.hideAmounts")}>
              {isPrivacyMode ? <Eye className="h-5 w-5" /> : <EyeOff className="h-5 w-5" />}
            </Button>
            <Button variant="ghost" size="icon" className="h-11 w-11" onClick={() => setSearchOpen(true)} aria-label={t("search")}>
              <Search className="h-5 w-5" />
            </Button>
          </div>
        </header>

        {/* Desktop Sidebar */}
        <Sidebar className="hidden md:flex h-full w-64 border-r shrink-0" />

        {/* Main Content */}
        <main ref={mainRef} className="flex-1 overscroll-y-contain min-w-0 overflow-y-auto overflow-x-hidden pb-[calc(4rem+env(safe-area-inset-bottom)*0.45)] md:pb-0">
          {isDemo && (
            <div className="flex items-center justify-center gap-2 border-b border-amber-200 bg-amber-50 px-4 py-1.5 text-xs font-medium text-amber-900">
              <FlaskConical className="h-3.5 w-3.5 shrink-0" />
              <span>{t("demoBanner")}</span>
            </div>
          )}
          <div className="container mx-auto p-4 md:p-8 max-w-7xl">
            {/* Le menu reste affiché pendant le chargement d'une page */}
            {/* key : naviguer vers une autre page réinitialise l'erreur affichée */}
            <ErrorBoundary key={pathname}>
              <Suspense fallback={<PageLoader />}>
                <Outlet />
              </Suspense>
            </ErrorBoundary>
          </div>
        </main>
        <PwaExtras scrollRef={mainRef} />
        <MobileNav />
        <Omnibox />
        <DrilldownSheet />
        <Toaster />
      </div>
    </WorkTimeProvider>
    </OnboardingProvider>
  )
}
