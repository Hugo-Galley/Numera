import { BrandMark } from "@/components/layout/BrandMark"
import { useEffect, useRef, useState } from "react"
import { Navigate, useNavigate, useLocation, useSearchParams } from "react-router-dom"
import { useTranslation } from "react-i18next"
import { useAuth } from "@/providers/AuthProvider"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Card, CardHeader, CardTitle, CardContent, CardFooter } from "@/components/ui/card"
import { Label } from "@/components/ui/label"
import { API_BASE } from "@/lib/api"
import { toast } from "sonner"
import { Fingerprint, FlaskConical, ShieldCheck } from "lucide-react"
import { loginWithPasskey, passkeySupported } from "@/lib/passkey"
import { DEMO_CREDENTIALS, useDemoMode } from "@/hooks/useDemoMode"
import { errorMessage } from "@/lib/utils"

export default function Login() {
  const { t, i18n } = useTranslation("auth")
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [loading, setLoading] = useState(false)
  // Double authentification : jeton intermédiaire reçu après un mot de passe correct
  const [mfaToken, setMfaToken] = useState<string | null>(null)
  const [code, setCode] = useState("")
  const { login, isAuthenticated } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams] = useSearchParams()

  // Retour après connexion : état du routeur (ProtectedRoute) ou ?from= (session expirée en cours de route).
  // Seuls les chemins internes sont acceptés (pas de redirection vers un site externe).
  const stateFrom = (location.state as { from?: { pathname: string; search?: string } } | null)?.from
  const queryFrom = searchParams.get("from")
  const candidate = stateFrom ? `${stateFrom.pathname}${stateFrom.search || ""}` : queryFrom
  const from = candidate && candidate.startsWith("/") && !candidate.startsWith("//") && !candidate.startsWith("/login") ? candidate : "/"
  const [passkeyAvailable, setPasskeyAvailable] = useState(false)
  const isDemo = useDemoMode()

  useEffect(() => {
    if (!isDemo) return
    setUsername(DEMO_CREDENTIALS.username)
    setPassword(DEMO_CREDENTIALS.password)
  }, [isDemo])

  useEffect(() => {
    if (!passkeySupported()) return
    fetch(`${API_BASE}/auth/passkey/available`)
      .then((r) => (r.ok ? r.json() : { available: false }))
      .then((d) => setPasskeyAvailable(!!d.available))
      .catch(() => {})
  }, [])

  const handlePasskey = async () => {
    setLoading(true)
    try {
      login(await loginWithPasskey())
      toast.success(t("success"))
      navigate(from, { replace: true })
    } catch (err) {
      // Annulation (ou navigateur exigeant un geste) : le bouton reste disponible, sans message d'erreur.
      if (!(err instanceof Error && err.name === "NotAllowedError")) toast.error(errorMessage(err, ""))
    } finally {
      setLoading(false)
    }
  }

  // Une clé enregistrée : on propose Face ID / Touch ID dès l'ouverture de la page, une seule fois.
  const autoPrompted = useRef(false)
  const promptPasskey = useRef(handlePasskey)
  promptPasskey.current = handlePasskey
  useEffect(() => {
    if (!passkeyAvailable || autoPrompted.current || isAuthenticated) return
    autoPrompted.current = true
    void promptPasskey.current()
  }, [passkeyAvailable, isAuthenticated])

  if (isAuthenticated) return <Navigate to={from} replace />

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)

    try {
      const params = new URLSearchParams()
      params.append("username", username)
      params.append("password", password)

      const response = await fetch(`${API_BASE}/auth/token`, {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
          "Accept-Language": i18n.language, // messages du serveur dans la langue de l'interface
        },
        body: params,
      })

      if (!response.ok) {
        const error = await response.json().catch(() => null)
        const detail = error?.detail
        if (response.status === 429) throw new Error(t("tooManyAttempts"))
        throw new Error(typeof detail === "string" && detail ? detail : t("badCredentials"))
      }

      const data = await response.json()
      if (data.mfa_required) {
        setMfaToken(data.mfa_token)
        setCode("")
        return
      }
      login(data.access_token)
      toast.success(t("success"))
      navigate(from, { replace: true })
    } catch (err) {
      toast.error(errorMessage(err, ""))
    } finally {
      setLoading(false)
    }
  }

  const handleCode = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    try {
      const response = await fetch(`${API_BASE}/auth/totp/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept-Language": i18n.language },
        body: JSON.stringify({ mfa_token: mfaToken, code }),
      })
      if (!response.ok) {
        const body = (await response.json().catch(() => null))?.detail
        if (response.status === 429) throw new Error(t("tooManyAttempts"))
        // Le code d'erreur, jamais le texte : il est traduit
        if (body?.code === "login_step_expired") setMfaToken(null)
        const detail = body?.detail ?? body
        throw new Error(typeof detail === "string" && detail ? detail : t("mfa.badCode"))
      }
      login((await response.json()).access_token)
      toast.success(t("success"))
      navigate(from, { replace: true })
    } catch (err) {
      setCode("")
      toast.error(errorMessage(err, ""))
    } finally {
      setLoading(false)
    }
  }

  if (mfaToken) {
    return (
      <div className="flex min-h-dvh items-start justify-center bg-muted/40 px-4 pb-8 pt-[12dvh] sm:items-center sm:py-4">
        <Card className="w-full max-w-sm">
          <CardHeader className="space-y-1 text-center">
            <ShieldCheck className="mx-auto h-8 w-8 text-primary" />
            <CardTitle className="text-2xl font-bold">{t("mfa.title")}</CardTitle>
            <p className="text-sm text-muted-foreground">
              {t("mfa.hint")}
            </p>
          </CardHeader>
          <form onSubmit={handleCode}>
            <CardContent>
              <Label htmlFor="totp-code" className="sr-only">{t("mfa.codeLabel")}</Label>
              <Input
                id="totp-code"
                autoFocus
                inputMode="text"
                autoComplete="one-time-code"
                autoCapitalize="none"
                autoCorrect="off"
                placeholder="123456"
                className="h-12 text-center font-mono text-lg tracking-[0.3em] sm:h-11"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                required
              />
            </CardContent>
            <CardFooter className="flex-col gap-3">
              <Button className="h-12 w-full text-base sm:h-10 lg:text-sm" type="submit" disabled={loading || !code.trim()}>
                {loading ? t("mfa.verifying") : t("mfa.validate")}
              </Button>
              <Button type="button" variant="ghost" className="h-11 w-full" onClick={() => setMfaToken(null)} disabled={loading}>
                {t("mfa.back")}
              </Button>
            </CardFooter>
          </form>
        </Card>
      </div>
    )
  }

  return (
    <div className="flex min-h-dvh items-start justify-center bg-muted/40 px-4 pb-8 pt-[12dvh] sm:items-center sm:py-4">
      <Card className="w-full max-w-sm">
        <CardHeader className="space-y-1 text-center">
          <BrandMark className="mx-auto mb-2 h-12 w-12 rounded-xl" />
          <CardTitle className="text-3xl font-bold sm:text-2xl">Numera</CardTitle>
          <p className="text-sm text-muted-foreground">
            {t("subtitle")}
          </p>
          {isDemo && (
            <div className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-left text-sm text-amber-900">
              <FlaskConical className="mt-0.5 h-4 w-4 shrink-0" />
              <p>
                {t("demoIntro")}
                <span className="font-semibold"> {DEMO_CREDENTIALS.username} / {DEMO_CREDENTIALS.password}</span> {t("demoFilled")}
              </p>
            </div>
          )}
        </CardHeader>
        <form onSubmit={handleSubmit}>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="username">{t("username")}</Label>
              <Input
                id="username"
                type="text"
                autoComplete="username"
                autoCapitalize="none"
                autoCorrect="off"
                className="h-12 text-base sm:h-10 lg:text-sm"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="password">{t("password")}</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                className="h-12 text-base sm:h-10 lg:text-sm"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>
          </CardContent>
          <CardFooter className="flex-col gap-3">
            <Button className="h-12 w-full text-base sm:h-10 lg:text-sm" type="submit" disabled={loading}>
              {loading ? t("submitting") : isDemo ? t("demoSubmit") : t("submit")}
            </Button>
            {passkeyAvailable && (
              <Button type="button" variant="outline" className="h-12 w-full text-base sm:h-10 lg:text-sm" onClick={handlePasskey} disabled={loading}>
                <Fingerprint className="mr-2 h-4 w-4" />
                {t("passkey")}
              </Button>
            )}
          </CardFooter>
        </form>
      </Card>
    </div>
  )
}
