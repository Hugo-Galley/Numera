import { safeStorage } from "@/lib/storage"
import React, { createContext, useContext, useState, useEffect, useEffectEvent } from "react"
import { isTokenExpired } from "@/lib/utils"
import { ApiError, TOKEN_REFRESHED_EVENT } from "@/lib/api"
import { getAdminProfile } from "@/lib/api/settings"
import { resetApiCache } from "@/lib/apiCache"
import { logger } from "@/lib/logger"

interface UserProfile {
  username: string
  profile_picture_url: string | null
  mcp_enabled: boolean
  privacy_on_start: boolean
}

interface AuthContextType {
  token: string | null
  username: string | null
  profile: UserProfile | null
  login: (token: string) => void
  logout: () => void
  isAuthenticated: boolean
  refreshProfile: () => Promise<void>
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

function getUsernameFromToken(token: string | null): string | null {
  if (!token) return null
  try {
    const base64 = token.split(".")[1].replace(/-/g, '+').replace(/_/g, '/')
    const pad = base64.length % 4
    const payload = JSON.parse(atob(pad ? base64 + "=".repeat(4 - pad) : base64))
    return payload.sub || null
  } catch {
    return null
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(() => {
    const savedToken = safeStorage.getItem("token")
    if (savedToken && isTokenExpired(savedToken)) {
      safeStorage.removeItem("token")
      return null
    }
    return savedToken
  })
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const username = profile?.username || getUsernameFromToken(token)

  const refreshProfile = async () => {
    if (!token) return
    try {
      setProfile(await getAdminProfile<UserProfile>())
    } catch (error) {
      // lib/api a déjà vidé le jeton sur un 401 / 403 de session : l'état React suit
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) logout()
      else logger.error("Failed to fetch profile:", error)
    }
  }

  const loadProfile = useEffectEvent(() => { refreshProfile() })
  useEffect(() => {
    if (token) {
      loadProfile()
    } else {
      setProfile(null)
    }
  }, [token])

  // Jeton renouvelé par lib/api : sans cette synchro, la vérification périodique ci-dessous
  // déconnecterait sur l'ancien jeton
  useEffect(() => {
    const onRefreshed = (event: Event) => setToken((event as CustomEvent<string>).detail)
    window.addEventListener(TOKEN_REFRESHED_EVENT, onRefreshed)
    return () => window.removeEventListener(TOKEN_REFRESHED_EVENT, onRefreshed)
  }, [])

  useEffect(() => {
    // Vérifier l'expiration périodiquement (optionnel mais utile si l'onglet reste ouvert)
    const interval = setInterval(() => {
      if (token && isTokenExpired(token)) {
        logout()
      }
    }, 60000) // Toutes les minutes

    return () => clearInterval(interval)
  }, [token])

  const login = (newToken: string) => {
    resetApiCache()
    safeStorage.setItem("token", newToken)
    setToken(newToken)
  }

  const logout = () => {
    safeStorage.removeItem("token")
    resetApiCache()
    setToken(null)
    setProfile(null)
  }

  const isAuthenticated = !!token

  return (
    <AuthContext.Provider value={{ token, username, profile, login, logout, isAuthenticated, refreshProfile }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error("useAuth must be used within an AuthProvider")
  }
  return context
}
