import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'

import * as authApi from '@/api/auth'
import { refreshSession, setAccessToken, setOnboardingRequiredHandler, setSessionExpiredHandler } from '@/api/client'
import type { Me } from '@/api/types'

type Status = 'loading' | 'anonymous' | 'authenticated'

type AuthState = {
  status: Status
  me: Me | null
  sessionExpired: boolean
  signIn: (employeeId: string, password: string) => Promise<Me>
  signOut: () => Promise<void>
  reload: () => Promise<Me | null>
  can: (permission: string) => boolean
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [status, setStatus] = useState<Status>('loading')
  const [me, setMe] = useState<Me | null>(null)
  const [sessionExpired, setSessionExpired] = useState(false)

  const clear = useCallback(() => {
    setAccessToken(null)
    setMe(null)
    setStatus('anonymous')
    queryClient.clear()
  }, [queryClient])

  const reload = useCallback(async () => {
    try {
      const current = await authApi.getMe()
      setMe(current)
      setStatus('authenticated')
      return current
    } catch {
      clear()
      return null
    }
  }, [clear])

  // On first load, try to resume a session from the refresh cookie.
  useEffect(() => {
    let cancelled = false
    refreshSession().then(async (ok) => {
      if (cancelled) return
      if (ok) await reload()
      else setStatus('anonymous')
    })
    return () => {
      cancelled = true
    }
  }, [reload])

  useEffect(() => {
    setOnboardingRequiredHandler(() => { void reload() })
  }, [reload])

  useEffect(() => {
    setSessionExpiredHandler(() => {
      setSessionExpired(true)
      clear()
    })
  }, [clear])

  const signIn = useCallback(
    async (employeeId: string, password: string) => {
      await authApi.login(employeeId, password)
      setSessionExpired(false)
      const current = await authApi.getMe()
      setMe(current)
      setStatus('authenticated')
      return current
    },
    [],
  )

  const signOut = useCallback(async () => {
    try {
      await authApi.logout()
    } finally {
      setSessionExpired(false)
      try { sessionStorage.removeItem('yuva.greeted') } catch { /* ignore */ } // the next sign-in types the greeting again
      clear()
    }
  }, [clear])

  const value = useMemo<AuthState>(
    () => ({
      status,
      me,
      sessionExpired,
      signIn,
      signOut,
      reload,
      can: (permission) => !!me?.permissions.includes(permission),
    }),
    [status, me, sessionExpired, signIn, signOut, reload],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
