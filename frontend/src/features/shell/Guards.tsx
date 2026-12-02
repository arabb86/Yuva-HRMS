import type { ReactNode } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { Spinner } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { NoAccess } from './StatusPages'

function Splash() {
  return (
    <div className="flex min-h-dvh items-center justify-center">
      <Spinner label="Loading YUVA HRMS" />
    </div>
  )
}

/** Signed-in area. Sends people to the right place if they can't use it yet. */
export function RequireAuth() {
  const { status, me } = useAuth()
  const location = useLocation()
  if (status === 'loading') return <Splash />
  if (status === 'anonymous' || !me) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  if (me.must_change_password) return <Navigate to="/change-password" replace />
  const allowedInOnboarding = location.pathname === '/onboarding' || location.pathname.startsWith('/me/training')
  if (me.onboarding_status !== 'active' && !allowedInOnboarding) return <Navigate to="/onboarding" replace />
  return <Outlet />
}

/** Screens for people who are signed out (login, forgot/reset password). */
export function PublicOnly() {
  const { status, me } = useAuth()
  if (status === 'loading') return <Splash />
  if (status === 'authenticated' && me) return <Navigate to={me.must_change_password ? '/change-password' : '/'} replace />
  return <Outlet />
}

/** The forced password change: only reachable while signed in. */
export function RequireSignedIn({ children }: { children: ReactNode }) {
  const { status } = useAuth()
  if (status === 'loading') return <Splash />
  if (status === 'anonymous') return <Navigate to="/login" replace />
  return <>{children}</>
}

/** Hide a page from people without the permission. The API refuses them anyway. */
export function RequirePermission({ permission, children }: { permission: string; children: ReactNode }) {
  const { can } = useAuth()
  return can(permission) ? <>{children}</> : <NoAccess />
}
