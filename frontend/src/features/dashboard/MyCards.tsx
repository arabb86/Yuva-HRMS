import { useQuery } from '@tanstack/react-query'
import { CalendarHeart, ChevronRight, ClipboardList, Receipt, Sun, Wallet } from 'lucide-react'
import { Link } from 'react-router-dom'
import { SectionIcon } from '@/components/brand'

import * as attApi from '@/api/attendance'
import * as dashApi from '@/api/dashboard'
import * as payApi from '@/api/payroll'
import { Card } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { formatDate } from '@/lib/labels'
import { money, monthName } from '@/features/payroll/shared'

/** Home: the latest released payslip; until there is one, a line saying when it comes (20 Nov 2026). */
export function LatestPayslipCard() {
  const { can } = useAuth()
  const list = useQuery({ queryKey: ['payslips'], queryFn: payApi.myPayslips, enabled: can('me.payslips') })
  const p = list.data?.[0]
  if (!can('me.payslips') || list.isPending || list.isError) return null
  if (!p) return (
    <Card className="p-6">
      <span className="mb-3 flex items-center gap-3"><SectionIcon icon={Wallet} tone="orange" /><h2 className="text-[17px] font-bold tracking-[-0.01em]">Latest payslip</h2></span>
      <p className="rounded-xl bg-surface-2 px-4 py-3 text-[14px] text-ink-2">No payslips yet. Your first one shows here once HR finalises a month’s payroll.</p>
    </Card>
  )
  return (
    <Card className="p-6">
      <div className="mb-3 flex items-center justify-between">
        <span className="flex items-center gap-3"><SectionIcon icon={Wallet} tone="orange" /><h2 className="text-[17px] font-bold tracking-[-0.01em]">Latest payslip</h2></span>
        <Link to="/me/payslips" className="text-[14px] font-semibold text-brand hover:underline">All payslips</Link>
      </div>
      <Link to="/me/payslips" className="-mx-2 flex items-center gap-3 rounded-xl px-2 py-2 hover:bg-surface-2/60" aria-label={`${monthName(p.month)} payslip, net pay ${money(p.net)}`}>
        <span className="flex size-10 flex-none items-center justify-center rounded-xl bg-brand-soft text-brand"><Receipt aria-hidden className="size-5" /></span>
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{monthName(p.month)}{p.version > 1 && <span className="ml-2 text-[12.5px] font-normal text-ink-3">Corrected</span>}</span>
          <span className="block text-[13px] text-ink-3">Released {formatDate(p.released_at.slice(0, 10))}</span>
        </span>
        <span className="text-right"><span className="block text-[12px] text-ink-3">Net pay</span><span className="tabular text-[20px] font-bold">{money(p.net)}</span></span>
        <ChevronRight aria-hidden className="size-4 flex-none text-ink-3" />
      </Link>
    </Card>
  )
}

/** Home: past working days with no timesheet sent. Hidden when there are none. */
export function UnsentTimesheetsCard() {
  const { can } = useAuth()
  const q = useQuery({ queryKey: ['timesheets', 'unsent'], queryFn: dashApi.unsentTimesheets, enabled: can('me.timesheets') })
  if (!q.data?.count) return null
  const n = q.data.count
  return (
    <Card className="p-6">
      <Link to="/me/timesheets" className="flex items-center gap-3 rounded-xl bg-attention-soft/70 px-4 py-3 hover:bg-attention-soft">
        <ClipboardList aria-hidden className="size-5 flex-none text-attention" />
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{n} {n === 1 ? 'day’s timesheet hasn’t' : 'days’ timesheets haven’t'} been sent</span>
          {q.data.oldest && <span className="block text-[13px] text-ink-2">The oldest is {formatDate(q.data.oldest)}. You can fill in up to 30 days back.</span>}
        </span>
        <span className="flex-none text-[14px] font-semibold text-brand">Fill in</span>
      </Link>
    </Card>
  )
}

const dayName = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', { weekday: 'long' })

/** Home: the next company holidays (this year, and next year's once December comes); a line when none are set (20 Nov 2026). */
export function NextHolidayCard() {
  const now = new Date()
  const y = now.getFullYear()
  const today = `${y}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
  const thisYear = useQuery({ queryKey: ['holidays', y], queryFn: () => attApi.holidays(y), staleTime: 3_600_000 })
  const nextYear = useQuery({ queryKey: ['holidays', y + 1], queryFn: () => attApi.holidays(y + 1), staleTime: 3_600_000, enabled: now.getMonth() === 11 })
  const upcoming = [...(thisYear.data ?? []), ...(nextYear.data ?? [])].filter((h) => h.date >= today).sort((a, b) => a.date.localeCompare(b.date))
  if (thisYear.isPending || thisYear.isError) return null
  if (!upcoming.length) return (
    <Card className="p-6">
      <span className="mb-3 flex items-center gap-3"><SectionIcon icon={Sun} tone="teal" /><h2 className="text-[17px] font-bold tracking-[-0.01em]">Next holiday</h2></span>
      <p className="rounded-xl bg-surface-2 px-4 py-3 text-[14px] text-ink-2">No upcoming holidays added yet. They show here once HR adds them.</p>
    </Card>
  )
  const [next, ...rest] = upcoming
  const inDays = Math.round((new Date(`${next.date}T00:00:00`).getTime() - new Date(`${today}T00:00:00`).getTime()) / 86_400_000)
  return (
    <Card className="p-6">
      <span className="mb-3 flex items-center gap-3"><SectionIcon icon={Sun} tone="teal" /><h2 className="text-[17px] font-bold tracking-[-0.01em]">Next holiday</h2></span>
      <div className="flex items-center gap-3">
        <span className="flex size-10 flex-none items-center justify-center rounded-xl bg-accent-soft text-accent-ink"><CalendarHeart aria-hidden className="size-5" /></span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold">{next.name}</span>
          <span className="block text-[13px] text-ink-2">{dayName(next.date)}, {formatDate(next.date)}</span>
        </span>
        <span className="flex-none rounded-full bg-surface-2 px-2.5 py-1 text-[12.5px] font-semibold text-ink-2">
          {inDays === 0 ? 'Today' : inDays === 1 ? 'Tomorrow' : `In ${inDays} days`}
        </span>
      </div>
      {rest.length > 0 && (
        <ul className="mt-3 border-t border-line pt-2">
          {rest.slice(0, 2).map((h) => (
            <li key={h.id} className="flex justify-between gap-3 py-1.5 text-[13.5px]">
              <span className="truncate">{h.name}</span><span className="tabular flex-none text-ink-3">{formatDate(h.date)}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
