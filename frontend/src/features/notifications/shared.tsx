import {
  Bell,
  CalendarDays,
  Clock,
  Fingerprint,
  GraduationCap,
  UserMinus,
  UserPlus,
  Wallet,
  type LucideIcon,
} from 'lucide-react'

import type { NotificationArea } from '@/api/notifications'

export type AreaMeta = {
  icon: LucideIcon
  label: string
  tile: string
}

const AREA_META: Record<string, AreaMeta> = {
  leave: { icon: CalendarDays, label: 'Leave', tile: 'bg-brand-soft text-brand-ink' },
  timesheets: { icon: Clock, label: 'Timesheets', tile: 'bg-brand-tint text-brand-ink' },
  attendance: { icon: Fingerprint, label: 'Attendance', tile: 'bg-teal-soft text-teal' },
  payroll: { icon: Wallet, label: 'Payroll', tile: 'bg-accent-soft text-accent-ink' },
  training: { icon: GraduationCap, label: 'Training', tile: 'bg-brand-soft text-brand-ink' },
  onboarding: { icon: UserPlus, label: 'Onboarding', tile: 'bg-teal-soft text-teal' },
  offboarding: { icon: UserMinus, label: 'Offboarding', tile: 'bg-attention-soft text-attention' },
}

export function areaMeta(area: NotificationArea): AreaMeta {
  return AREA_META[area] ?? { icon: Bell, label: 'Notification', tile: 'bg-surface-2 text-ink-2' }
}

const dayFmt = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' })
const shortDateFmt = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' })
const fullDateFmt = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'Asia/Kolkata',
})

/** "just now", "5 min ago", "2 hr ago", "Yesterday", then "24 Nov" (or "24 Nov 2026" for another year). */
export function formatNotificationTime(iso: string): string {
  const date = new Date(iso)
  const diffSec = Math.floor((Date.now() - date.getTime()) / 1000)
  if (diffSec < 60) return 'just now'
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)} min ago`
  if (diffSec < 86400) {
    const today = dayFmt.format(new Date())
    if (dayFmt.format(date) === today) return `${Math.floor(diffSec / 3600)} hr ago`
  }
  const yesterday = dayFmt.format(new Date(Date.now() - 86_400_000))
  if (dayFmt.format(date) === yesterday) return 'Yesterday'
  const thisYear = dayFmt.format(new Date()).slice(0, 4)
  return dayFmt.format(date).slice(0, 4) === thisYear ? shortDateFmt.format(date) : fullDateFmt.format(date)
}
