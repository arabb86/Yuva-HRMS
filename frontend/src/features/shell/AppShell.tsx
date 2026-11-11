import { useEffect, useState } from 'react'
import { KeyRound, LogOut, Menu as MenuIcon, Search, X } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'

import { ThemeSwitch } from '@/components/ThemeSwitch'
import { Avatar, Menu } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { cx } from '@/lib/cx'
import { CommandPalette } from './CommandPalette'
import { NAV, roleNames } from './nav'

export function LogoMark({ size = 32 }: { size?: number }) {
  return (
    <span
      aria-hidden
      className="inline-flex shrink-0 items-center justify-center rounded-[10px] bg-brand text-on-brand"
      style={{ width: size, height: size }}
    >
      <svg viewBox="0 0 24 24" width={size * 0.56} height={size * 0.56} fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
        <path d="M5 5l7 8 7-8M12 13v7" />
      </svg>
    </span>
  )
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { can } = useAuth()
  // Only screens that exist are listed; Home shows what's coming.
  const groups = NAV.map((g) => ({
    ...g,
    items: g.items.filter((i) => i.phase === undefined && (!i.permission || can(i.permission))),
  })).filter((g) => g.items.length > 0)
  // Highlight the most specific match only, so /team/attendance doesn't also light up "My team".
  const { pathname } = useLocation()
  const active = groups.flatMap((g) => g.items).map((i) => i.to)
    .filter((to) => (to === '/' ? pathname === '/' : pathname === to || pathname.startsWith(`${to}/`)))
    .sort((a, b) => b.length - a.length)[0]

  return (
    <nav aria-label="Main" className="flex flex-col gap-5 px-3 pb-6">
      {groups.map((group) => (
        <div key={group.label}>
          <p className="px-3 pb-1.5 text-[12.5px] font-semibold text-ink-3">{group.label}</p>
          <ul className="flex flex-col gap-0.5">
            {group.items.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.to === '/'}
                  onClick={onNavigate}
                  aria-current={item.to === active ? 'page' : undefined}
                  className={cx(
                    'flex h-9 items-center gap-3 rounded-[10px] px-3 text-[14.5px] font-medium transition-colors',
                    item.to === active ? 'bg-brand-soft text-brand-ink' : 'text-ink-2 hover:bg-surface-2 hover:text-ink',
                  )}
                >
                  <item.icon aria-hidden className="size-[18px] shrink-0" />
                  <span className="truncate">{item.label}</span>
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
    <Link to="/" className="flex items-center gap-3 px-5 py-5">
      <LogoMark />
      <span className="flex flex-col leading-tight">
        <span className="text-[15.5px] font-bold tracking-[-0.01em] text-ink">YUVA HRMS</span>
        <span className="text-[12.5px] text-ink-3">YUVA Intelli Solutions</span>
      </span>
    </Link>
  )
}

export function AppShell() {
  const { me, signOut } = useAuth()
  const navigate = useNavigate()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPaletteOpen(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const handleSignOut = async () => {
    await signOut()
    navigate('/login', { replace: true })
  }

  const roleLabel = me ? (me.role_names?.length ? me.role_names : roleNames(me.roles)).join(', ') : ''
  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[256px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2 focus:shadow-pop">
        Skip to content
      </a>

      <aside className="sticky top-0 hidden h-dvh flex-col overflow-y-auto border-r border-line bg-surface lg:flex">
        <Brand />
        <Sidebar />
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Menu">
          <button aria-label="Close menu" className="absolute inset-0 bg-black/40" onClick={() => setDrawerOpen(false)} />
          <aside className="animate-sheet absolute inset-y-0 left-0 w-[280px] max-w-[85%] overflow-y-auto bg-surface">
            <div className="flex items-start justify-between">
              <Brand />
              <button onClick={() => setDrawerOpen(false)} aria-label="Close menu" className="m-4 rounded-lg p-2 text-ink-3 hover:bg-surface-2 hover:text-ink">
                <X className="size-5" aria-hidden />
              </button>
            </div>
            <Sidebar onNavigate={() => setDrawerOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-line bg-canvas/85 px-4 backdrop-blur-md sm:px-8">
          <button className="-ml-1 rounded-lg p-2 text-ink hover:bg-surface-2 lg:hidden" onClick={() => setDrawerOpen(true)} aria-label="Open menu">
            <MenuIcon className="size-5" aria-hidden />
          </button>
          <button
            onClick={() => setPaletteOpen(true)}
            className="flex h-10 w-full min-w-0 max-w-[420px] items-center gap-2.5 rounded-[10px] bg-surface px-3 text-left text-[14px] text-ink-3 shadow-card hover:text-ink-2"
          >
            <Search aria-hidden className="size-[18px]" />
            <span className="flex-1 truncate">Search or jump to…</span>
            <kbd className="hidden rounded-md bg-surface-2 px-1.5 py-0.5 text-[12px] font-semibold sm:inline">{isMac ? '⌘K' : 'Ctrl K'}</kbd>
          </button>

          <div className="ml-auto flex items-center gap-1">
            <ThemeSwitch className="mr-2 hidden sm:inline-flex" />
            {me && (
              <Menu
                label="Account"
                header={
                  <div>
                    <p className="font-semibold text-ink">{me.full_name}</p>
                    <p className="tabular text-[13px] text-ink-3">{me.employee_id}</p>
                    <p className="text-[13px] text-ink-3">{roleLabel}</p>
                  </div>
                }
                items={[
                  { label: 'Change password', icon: KeyRound, onSelect: () => navigate('/change-password') },
                  { label: 'Sign out', icon: LogOut, onSelect: handleSignOut, tone: 'danger' },
                ]}
                trigger={(props) => (
                  <button {...props} className="flex items-center gap-2.5 rounded-full py-1 pr-1 pl-1 hover:bg-surface-2 sm:pr-3">
                    <Avatar name={me.full_name} seed={me.employee_id} size={34} />
                    <span className="hidden text-left leading-tight sm:block">
                      <span className="block text-[14px] font-semibold text-ink">{me.full_name.split(' ')[0]}</span>
                      <span className="block text-[12px] text-ink-3">{roleLabel}</span>
                    </span>
                  </button>
                )}
              />
            )}
          </div>
        </header>
        <main id="main" className="mx-auto w-full max-w-[1280px] flex-1 px-4 py-8 sm:px-8">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  )
}
