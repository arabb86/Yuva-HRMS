import { CalendarDays, Clock, FileText, Home, Menu as MenuIcon, type LucideIcon } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'

import { useAuth } from '@/features/auth/AuthProvider'
import { cx } from '@/lib/cx'

/** The pages people open most on a phone. Each shows only with the person's access. */
const TABS: { to: string; label: string; icon: LucideIcon; permission?: string }[] = [
  { to: '/', label: 'Home', icon: Home },
  { to: '/me/attendance', label: 'Attendance', icon: Clock, permission: 'me.attendance' },
  { to: '/me/leave', label: 'Leave', icon: CalendarDays, permission: 'me.leave' },
  { to: '/me/payslips', label: 'Payslips', icon: FileText, permission: 'me.payslips' },
]

export function useTabs() {
  const { can } = useAuth()
  const tabs = TABS.filter((t) => !t.permission || can(t.permission))
  // Someone with only Home (a System Admin) keeps the usual menu button instead.
  return tabs.length > 1 ? tabs : []
}

/**
 * Phones only: a bar fixed to the bottom of the screen with the everyday pages and "More",
 * which opens the full menu. Hidden from tablets in landscape up, where the side menu shows.
 */
export function TabBar({ onMore, moreOpen }: { onMore: () => void; moreOpen: boolean }) {
  const { pathname } = useLocation()
  const tabs = useTabs()
  if (!tabs.length) return null
  const on = (to: string) => (to === '/' ? pathname === '/' : pathname === to || pathname.startsWith(`${to}/`))
  const item = 'flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 pt-2 pb-1.5 text-[11.5px] font-medium'
  return (
    <nav aria-label="Quick" className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur-md lg:hidden">
      <ul className="mx-auto flex max-w-[560px]">
        {tabs.map((t) => {
          const active = on(t.to) && !moreOpen
          return (
            <li key={t.to} className="flex min-w-0 flex-1">
              <Link to={t.to} aria-current={active ? 'page' : undefined}
                className={cx(item, 'relative', active ? 'text-brand-ink' : 'text-ink-3 hover:text-ink')}>
                {active && <span aria-hidden className="absolute top-0 h-[3px] w-8 rounded-b-full bg-accent" />}
                <t.icon aria-hidden className={cx('size-[22px]', active && 'text-brand')} strokeWidth={active ? 2.25 : 2} />
                <span className="truncate">{t.label}</span>
              </Link>
            </li>
          )
        })}
        <li className="flex min-w-0 flex-1">
          <button type="button" onClick={onMore} aria-expanded={moreOpen} aria-haspopup="dialog"
            className={cx(item, 'w-full', moreOpen ? 'text-brand-ink' : 'text-ink-3 hover:text-ink')}>
            <MenuIcon aria-hidden className="size-[22px]" />
            <span>More</span>
          </button>
        </li>
      </ul>
    </nav>
  )
}
