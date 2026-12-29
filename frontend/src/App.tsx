import { lazy, Suspense } from "react"
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import { AppLayout } from "@/components/layout/AppLayout"
import { Toaster } from "@/components/ui/sonner"
import { UIProvider } from "@/providers/UIProvider"
import { AuthProvider } from "@/providers/AuthProvider"
import { ConfirmProvider } from "@/providers/ConfirmProvider"
import { ProtectedRoute } from "@/components/layout/ProtectedRoute"
import { PageLoader } from "@/components/layout/PageLoader"
import { ErrorBoundary } from "@/components/layout/ErrorBoundary"
import { RedirectKeepingSearch } from "@/components/layout/RedirectKeepingSearch"
import { LanguageBoundary } from "@/i18n/LanguageBoundary"

// Une page = un fichier JS chargé à la demande (le bundle unique pesait 1,7 Mo)
const Dashboard = lazy(() => import("@/pages/Dashboard"))
const Accounts = lazy(() => import("@/pages/Accounts"))
const AccountDetail = lazy(() => import("@/pages/AccountDetail"))
const Investments = lazy(() => import("@/pages/Investments"))
const EtfSheet = lazy(() => import("@/pages/EtfSheet"))
const Settings = lazy(() => import("@/pages/Settings"))
const Classement = lazy(() => import("@/pages/Classement"))
const Savings = lazy(() => import("@/pages/Savings"))
const CategorySpending = lazy(() => import("@/pages/CategorySpending"))
const MerchantSpending = lazy(() => import("@/pages/MerchantSpending"))
const Comparison = lazy(() => import("@/pages/Comparison"))
const IntelligentReport = lazy(() => import("@/pages/MonthlyReport"))
const RecurringTransactions = lazy(() => import("@/pages/RecurringTransactions"))
const Reimbursements = lazy(() => import("@/pages/Reimbursements"))
const MonthReview = lazy(() => import("@/pages/MonthReview"))
const Wrapped = lazy(() => import("@/pages/Wrapped"))
const Login = lazy(() => import("@/pages/Login"))
const Audit = lazy(() => import("@/pages/Audit"))
const Tools = lazy(() => import("@/pages/Tools"))
const Tax = lazy(() => import("@/pages/Tax"))
const ReportHub = lazy(() => import("@/pages/ReportHub"))
const Onboarding = lazy(() => import("@/pages/Onboarding"))
const NotFound = lazy(() => import("@/pages/NotFound"))
const BankingCallback = lazy(() => import("@/pages/BankingCallback"))

/** Anciennes adresses de la section « Bilan » (séparée en « Mois » et « Bilan annuel » jusqu'au 2026-12-29). */
const OLD_REPORT_PATHS = [
  ["/report", "mois"], ["/month-review", "revue"], ["/comparison", "comparaison"], ["/wrapped", "annee"], ["/month", "mois"],
  ["/month/bilan", "mois"], ["/month/categories", "categories"], ["/month/marchands", "marchands"], ["/month/revue", "revue"],
  ["/month/comparaison", "comparaison"],
  // Adresse courte, jamais utilisée par l'appli mais déjà partagée
  ["/marchands", "marchands"],
] as const

export function App() {
  return (
    <ErrorBoundary fullPage>
    <UIProvider>
      <AuthProvider>
        <ConfirmProvider>
        <LanguageBoundary>
        <BrowserRouter>
          <Suspense fallback={<PageLoader />}>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route
              element={
                <ProtectedRoute>
                  <AppLayout />
                </ProtectedRoute>
              }
            >
              <Route path="/" element={<Dashboard />} />
              <Route path="/accounts" element={<Accounts />} />
              <Route path="/accounts/:id" element={<AccountDetail />} />
              <Route path="/savings" element={<Savings />} />
              <Route path="/investments" element={<Investments />} />
              <Route path="/investments/etf/:profileId" element={<EtfSheet />} />
              <Route path="/bilan" element={<ReportHub />}>
                <Route index element={<Navigate to="mois" replace />} />
                <Route path="mois" element={<IntelligentReport />} />
                <Route path="annee" element={<Wrapped />} />
                <Route path="categories" element={<CategorySpending />} />
                <Route path="marchands" element={<MerchantSpending />} />
                <Route path="revue" element={<MonthReview />} />
                <Route path="comparaison" element={<Comparison />} />
              </Route>
              <Route path="/recurring" element={<RecurringTransactions />} />
              <Route path="/reimbursements" element={<Reimbursements />} />
              {/* Anciennes adresses (favoris, liens internes) */}
              {OLD_REPORT_PATHS.map(([from, to]) => <Route key={from} path={from} element={<RedirectKeepingSearch to={`/bilan/${to}`} />} />)}
              <Route path="/calendar" element={<RedirectKeepingSearch to="/recurring?tab=calendar" />} />
              <Route path="/audit" element={<Audit />} />
              <Route path="/tools" element={<Tools />} />
              <Route path="/tax" element={<Tax />} />
              <Route path="/classement" element={<Classement />} />
              <Route path="/settings" element={<Settings />} />
              <Route path="/onboarding" element={<Onboarding />} />
              <Route path="/banking/callback" element={<BankingCallback />} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
          </Suspense>
        </BrowserRouter>
        </LanguageBoundary>
        {/* Ici et non dans AppLayout : l'écran de connexion affiche aussi des messages */}
        <Toaster />
        </ConfirmProvider>
      </AuthProvider>
    </UIProvider>
    </ErrorBoundary>
  )
}
