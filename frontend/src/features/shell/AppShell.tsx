import { useState } from 'react'
import { KeyRound, LogOut, Menu, X } from 'lucide-react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'

import { cx } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { NAV, ROLE_LABELS } from './nav'

function Rail({ onNavigate }: { onNavigate?: () => void }) {
  const { can } = useAuth()
  // Only screens that exist are listed; Home shows what's coming in later phases.
  const groups = NAV.map((g) => ({
    ...g,
    items: g.items.filter((i) => i.phase === undefined && (!i.permission || can(i.permission))),
  })).filter((g) => g.items.length > 0)
  return (
    <nav aria-label="Main" className="flex flex-col gap-6 px-3 pb-6">
      {groups.map((group) => (
        <div key={group.label}>
          <p className="px-3 pb-1.5 text-[13px] font-medium text-rail-ink/70">{group.label}</p>
          <ul className="flex flex-col gap-0.5">
            {group.items.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.to === '/'}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    cx(
                      'flex h-9 items-center gap-3 rounded-md px-3 text-[14.5px] transition-colors',
                      isActive
                        ? 'bg-rail-active font-medium text-rail-ink-active'
                        : 'text-rail-ink hover:bg-rail-active/60 hover:text-rail-ink-active',
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      <item.icon aria-hidden className={cx('size-4 shrink-0', isActive ? 'opacity-100' : 'opacity-70')} />
                      <span className="flex-1 truncate">{item.label}</span>
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}

function Brand() {
  return (
    <Link to="/" className="flex flex-col px-6 py-5 leading-tight text-white">
      <span className="text-[17px] font-semibold tracking-[-0.01em]">YUVA HRMS</span>
      <span className="text-[13px] text-rail-ink">YUVA Intelli Solutions</span>
    </Link>
  )
}

export function AppShell() {
  const { me, signOut } = useAuth()
  const navigate = useNavigate()
  const [drawerOpen, setDrawerOpen] = useState(false)

  const handleSignOut = async () => {
    await signOut()
    navigate('/login', { replace: true })
  }

  const roleLabel = me?.roles.map((r) => ROLE_LABELS[r] ?? r).join(', ')

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[256px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:bg-surface focus:px-3 focus:py-2">
        Skip to content
      </a>

      {/* Desktop rail */}
      <aside className="sticky top-0 hidden h-dvh overflow-y-auto bg-rail lg:block">
        <Brand />
        <Rail />
      </aside>

      {/* Mobile drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button aria-label="Close menu" className="absolute inset-0 bg-black/40" onClick={() => setDrawerOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-[280px] max-w-[85%] overflow-y-auto bg-rail">
            <div className="flex items-start justify-between">
              <Brand />
              <button onClick={() => setDrawerOpen(false)} aria-label="Close menu" className="m-3 rounded p-2 text-rail-ink hover:text-white">
                <X className="size-5" aria-hidden />
              </button>
            </div>
            <Rail onNavigate={() => setDrawerOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-line bg-surface/95 px-4 backdrop-blur sm:px-6">
          <button
            className="-ml-1 rounded-md p-2 text-ink hover:bg-sunk lg:hidden"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open menu"
          >
            <Menu className="size-5" aria-hidden />
          </button>
          <span className="font-semibold lg:hidden">YUVA HRMS</span>
          <div className="ml-auto flex items-center gap-1 sm:gap-3">
            <div className="hidden text-right leading-tight sm:block">
              <p className="text-[14.5px] font-medium">{me?.full_name}</p>
              <p className="text-[13px] text-muted">
                <span className="tabular">{me?.employee_id}</span>
                {roleLabel && <> &nbsp;|&nbsp; {roleLabel}</>}
              </p>
            </div>
            <Link to="/change-password"className="rounded-md p-2 text-muted hover:bg-sunk hover:text-ink" aria-label="Change password" title="Change password">
              <KeyRound className="size-[18px]" aria-hidden />
            </Link>
            <button onClick={handleSignOut} className="flex items-center gap-2 rounded-md px-2.5 py-2 text-sm font-medium text-muted hover:bg-sunk hover:text-ink">
              <LogOut className="size-[18px]" aria-hidden />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </header>
        <main id="main" className="mx-auto w-full max-w-[1200px] flex-1 px-4 py-8 sm:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
