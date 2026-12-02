import { useEffect, useState } from 'react'
import { KeyRound, LogOut, Menu as MenuIcon, Search, X } from 'lucide-react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'

import { Avatar, Menu } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { NotificationBell } from '@/features/notifications/NotificationBell'
import { CommandPalette } from './CommandPalette'
import { roleNames } from './nav'
import { Sidebar } from './Sidebar'
import { TabBar, useTabs } from './TabBar'
import { cx } from '@/lib/cx'

/** The Y from the YUVA logo on a white circle, as in the browser tab and on yuva-ai.com. A hairline ring keeps the circle visible on white. */
export function LogoMark({ size = 36 }: { size?: number }) {
  return (
    <span aria-hidden className="inline-flex shrink-0 rounded-full bg-white shadow-[0_1px_3px_rgb(26_28_46/0.10)] ring-1 ring-line" style={{ width: size, height: size }}>
      <img src="/brand/yuva-y-circle.png" alt="" width={size} height={size} className="size-full" />
    </span>
  )
}

function Brand() {
  return (
    <Link to="/" className="flex items-center gap-3 px-5 py-5">
      <LogoMark />
      <span className="flex flex-col leading-tight">
        <span className="text-[15.5px] font-bold tracking-[-0.01em] text-ink">YUVA HRMS</span>
        <span className="text-[12.5px] text-ink-3">YUVA Intelli AI Solutions</span>
      </span>
    </Link>
  )
}

export function AppShell() {
  const { me, signOut } = useAuth()
  const navigate = useNavigate()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [paletteOpen, setPaletteOpen] = useState(false)
  const hasTabs = useTabs().length > 0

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
  const home = useLocation().pathname === '/'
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

      <div className="relative isolate flex min-w-0 flex-col">
        {/* The website's warm glow at the top of every page; Home also gets its diagonal bands. */}
        <div aria-hidden className="wash-glow pointer-events-none absolute inset-x-0 top-0 -z-10 h-[560px]" />
        {home && <div aria-hidden className="wash-stripes pointer-events-none absolute inset-x-0 top-0 -z-10 h-[560px]" />}
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-line bg-canvas/70 px-4 backdrop-blur-md sm:px-8">
          <button className={cx('-ml-1 rounded-lg p-2 text-ink hover:bg-surface-2 lg:hidden', hasTabs && 'hidden')} onClick={() => setDrawerOpen(true)} aria-label="Open menu">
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

          <div className="ml-auto flex items-center gap-1.5">
            <NotificationBell />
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
                    <Avatar name={me.full_name} seed={me.employee_id} size={34} self />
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
        <main id="main" className={cx('mx-auto w-full max-w-[1280px] flex-1 px-4 py-8 sm:px-8', hasTabs && 'pb-28 lg:pb-8')}>
          <Outlet />
        </main>
      </div>
      <TabBar onMore={() => setDrawerOpen(true)} moreOpen={drawerOpen} />
      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
    </div>
  )
}
