import { useEffect, useRef } from 'react'
import { useQueries, useQuery } from '@tanstack/react-query'
import { BookOpen, CalendarCheck, CalendarRange, ChevronRight, IdCard, Inbox, Rocket, Sun, Wallet, type LucideIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import * as attApi from '@/api/attendance'
import * as leaveApi from '@/api/leave'
import * as tsApi from '@/api/timesheets'
import * as trApi from '@/api/training'
import type { AttendanceDay, TsDay } from '@/api/types'
import { CardHead, EmptyLine } from '@/components/brand'
import { Card, Skeleton, StatusPill } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { DocumentRequestsCard, LatestPayslipCard, UnsentTimesheetsCard } from '@/features/dashboard/MyCards'
import { LeaveCard } from '@/features/leave/LeaveCard'
import { HomeTrainingCard } from '@/features/training/TrainingCard'
import { dueText } from '@/features/training/shared'
import { KIND, STATUS, localDate } from '@/features/attendance/shared'
import { LEAVE_STATUS, TypeDot, num } from '@/features/leave/shared'
import { cx } from '@/lib/cx'
import { timeAgo } from '@/lib/format'
import { formatDate } from '@/lib/labels'

/* ---------------------------------------------------------------- This week (20 Nov 2026) */

/** Monday to Sunday of the week containing `today`, as YYYY-MM-DD in local time. */
function weekOf(today: string): string[] {
  const d = new Date(`${today}T00:00:00`)
  const back = (d.getDay() + 6) % 7 // Monday = 0
  return Array.from({ length: 7 }, (_, i) => localDate(new Date(d.getFullYear(), d.getMonth(), d.getDate() - back + i)))
}

const DOT: Record<string, string> = {
  good: 'bg-good', attention: 'bg-attention', bad: 'bg-bad', brand: 'bg-brand', neutral: 'bg-ink-3/50',
}

/** Text for a day's timesheet, or null when there's nothing to say (a day off, a future day, before joining). */
function sheetText(day: AttendanceDay, ts: TsDay | undefined): { text: string; tone: string } | null {
  if (day.status === 'upcoming' || day.status === 'not_employed' || !ts) return null
  if (ts.status === 'approved') return { text: 'Timesheet approved', tone: 'text-good' }
  if (ts.status === 'submitted') return { text: 'Timesheet sent', tone: 'text-ink-2' }
  if (ts.status === 'rejected') return { text: 'Timesheet sent back', tone: 'text-bad font-semibold' }
  if (ts.status === 'draft') return { text: 'Timesheet not sent', tone: 'text-attention font-semibold' }
  if (ts.missing) return { text: 'No timesheet yet', tone: 'text-attention font-semibold' }
  return null
}

/** Home: the week at a glance. Each day's attendance, and whether its timesheet went in. */
export function ThisWeekCard() {
  const { can } = useAuth()
  const today = localDate()
  const days = weekOf(today)
  const months = [...new Set(days.map((d) => d.slice(0, 7)))]
  const att = useQueries({ queries: months.map((m) => ({ queryKey: ['attendance', 'mine', m], queryFn: () => attApi.myMonth(m), enabled: can('me.attendance') })) })
  const ts = useQueries({ queries: months.map((m) => ({ queryKey: ['timesheets', 'mine', m], queryFn: () => tsApi.myMonth(m), enabled: can('me.timesheets') })) })
  // On a phone the strip scrolls sideways: open it on today, not Monday.
  const strip = useRef<HTMLOListElement>(null)
  const ready = att.every((q) => q.isSuccess)
  useEffect(() => {
    const el = strip.current
    const now = el?.querySelector<HTMLElement>('[aria-current="date"]')
    if (el && now && el.scrollWidth > el.clientWidth) el.scrollLeft = now.offsetLeft - el.offsetLeft - 8
  }, [ready])
  if (!can('me.attendance')) return null
  if (att.some((q) => q.isError)) return null
  const loading = att.some((q) => q.isPending)
  const byDate = new Map(att.flatMap((q) => q.data?.days ?? []).map((d) => [d.date, d]))
  const tsByDate = new Map(ts.flatMap((q) => q.data?.days ?? []).map((d) => [d.date, d]))
  const week = days.map((d) => byDate.get(d)).filter((d): d is AttendanceDay => !!d)
  const notYet = week.length > 0 && week.every((d) => d.status === 'not_employed')
  const range = `${formatDate(days[0])} – ${formatDate(days[6])}`

  return (
    <Card className="p-6">
      <CardHead icon={CalendarRange} tone="teal" title="This week" note={range} to={can('me.timesheets') ? '/me/timesheets' : '/me/attendance'} link={can('me.timesheets') ? 'Timesheets' : 'Attendance'} />
      {loading ? <Skeleton className="h-24" /> : notYet ? (
        <EmptyLine>Your first week starts on your joining date. Your days will show here from then.</EmptyLine>
      ) : (
        <ol ref={strip} className="-mx-1 flex snap-x gap-2 overflow-x-auto px-1 pb-1 md:grid md:grid-cols-7 md:overflow-visible">
          {week.map((d) => {
            const isToday = d.date === today
            const off = d.day_type !== 'working' && d.status !== 'on_leave'
            const st = d.day_type === 'holiday' ? STATUS.holiday : d.day_type === 'weekly_off' ? STATUS.weekly_off : STATUS[d.status]
            const label = d.status === 'not_employed' ? 'Before joining'
              : d.day_type === 'holiday' ? (d.holiday_name ?? 'Holiday')
              : d.day_type === 'weekly_off' ? 'Weekly off'
              : d.status === 'on_leave' ? (d.leave ?? 'On leave')
              : d.status === 'upcoming' ? ''
              : d.remote && d.status !== 'not_checked_in' ? `${st.label} · ${KIND[d.remote]}` : st.label
            const sheet = d.day_type === 'working' ? sheetText(d, tsByDate.get(d.date)) : null
            const date = new Date(`${d.date}T00:00:00`)
            return (
              <li key={d.date} aria-current={isToday ? 'date' : undefined}
                className={cx('flex min-w-[124px] snap-start flex-col gap-1.5 rounded-xl border px-3 py-2.5 md:min-w-0',
                  isToday ? 'border-brand/40 bg-brand-soft' : off ? 'border-transparent bg-surface-2/60' : 'border-line')}>
                <span className="flex items-baseline justify-between gap-2">
                  <span className={cx('text-[13px] font-semibold', isToday ? 'text-brand-ink' : 'text-ink-2')}>
                    {date.toLocaleDateString('en-GB', { weekday: 'short' })}{isToday && ' · Today'}
                  </span>
                  <span className="tabular text-[13px] text-ink-3">{date.getDate()}</span>
                </span>
                {label ? (
                  <span className="flex items-center gap-1.5 text-[13px] leading-snug">
                    <span aria-hidden className={cx('size-2 flex-none rounded-full', DOT[st.tone])} />
                    <span className={cx('line-clamp-2', off ? 'text-ink-3' : 'text-ink')}>{label}</span>
                  </span>
                ) : <span className="text-[13px] text-ink-3">—</span>}
                {d.check_in && <span className="tabular text-[12.5px] text-ink-3">{d.check_in}{d.check_out ? `–${d.check_out}` : ''}</span>}
                {sheet && <span className={cx('text-[12.5px] leading-snug', sheet.tone)}>{sheet.text}</span>}
              </li>
            )
          })}
        </ol>
      )}
    </Card>
  )
}

/* ---------------------------------------------------------------- My requests (20 Nov 2026) */

type Row = { key: string; to: string; title: string; when: string; dot?: string; status: { label: string; tone: 'good' | 'attention' | 'bad' | 'neutral' | 'brand' }; at: string }

const RECENT_DAYS = 7

/** Home: your leave and attendance requests still waiting, and the ones decided in the last week. */
export function MyRequestsCard() {
  const { can } = useAuth()
  const leave = useQuery({ queryKey: ['leave', 'mine', 'requests'], queryFn: leaveApi.myRequests, enabled: can('me.leave') })
  const att = useQuery({ queryKey: ['attendance', 'mine', 'requests'], queryFn: attApi.myRequests, enabled: can('me.attendance') })
  if (!can('me.leave') && !can('me.attendance')) return null
  const since = Date.now() - RECENT_DAYS * 86_400_000
  const fresh = (status: string, decided: string | null) => status === 'pending' || (!!decided && new Date(decided).getTime() >= since && status !== 'cancelled')
  const dates = (a: string, b: string) => (a === b ? formatDate(a) : `${formatDate(a)} – ${formatDate(b)}`)
  const rows: Row[] = [
    ...(leave.data ?? []).filter((r) => fresh(r.status, r.reviewed_at)).map((r) => ({
      key: `l-${r.id}`, to: '/me/leave', title: `${r.leave_type.name}, ${num(r.days)} ${Number(r.days) === 1 ? 'day' : 'days'}`,
      when: dates(r.start_date, r.end_date), dot: r.leave_type.color,
      status: r.status === 'pending' ? { label: 'Waiting for approval', tone: 'attention' as const } : LEAVE_STATUS[r.status], at: r.reviewed_at ?? r.created_at,
    })),
    ...(att.data ?? []).filter((r) => fresh(r.status, r.reviewed_at)).map((r) => ({
      key: `a-${r.id}`, to: '/me/attendance', title: KIND[r.kind], when: dates(r.start_date, r.end_date),
      status: r.status === 'pending' ? { label: 'Waiting for approval', tone: 'attention' as const }
        : { label: r.status === 'approved' ? 'Approved' : 'Rejected', tone: r.status === 'approved' ? 'good' as const : 'bad' as const },
      at: r.reviewed_at ?? r.created_at,
    })),
  ].sort((a, b) => Number(b.status.tone === 'attention') - Number(a.status.tone === 'attention') || b.at.localeCompare(a.at))
  const loading = (can('me.leave') && leave.isPending) || (can('me.attendance') && att.isPending)
  const waiting = rows.filter((r) => r.status.tone === 'attention').length

  return (
    <Card className="p-6">
      <CardHead icon={Inbox} title="My requests" note={waiting ? `${waiting} waiting for a decision` : undefined} />
      {loading ? <Skeleton className="h-16" /> : rows.length === 0 ? (
        <EmptyLine>Nothing waiting. Leave and attendance requests you send show here until they’re decided.</EmptyLine>
      ) : (
        <ul className="divide-y divide-line">
          {rows.slice(0, 4).map((r) => (
            <li key={r.key}>
              <Link to={r.to} className="-mx-2 flex items-center gap-3 rounded-lg px-2 py-2.5 hover:bg-surface-2/60">
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-1.5 font-semibold">{r.dot && <TypeDot color={r.dot} />}<span className="truncate">{r.title}</span></span>
                  <span className="block text-[13px] text-ink-3">{r.when} · {r.status.tone === 'attention' ? `sent ${timeAgo(r.at)}` : `decided ${timeAgo(r.at)}`}</span>
                </span>
                <StatusPill tone={r.status.tone}>{r.status.label}</StatusPill>
                <ChevronRight aria-hidden className="size-4 flex-none text-ink-3" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      {rows.length > 4 && <p className="mt-2 text-[13px] text-ink-3">And {rows.length - 4} more.</p>}
    </Card>
  )
}

/* ---------------------------------------------------------------- the layout (20 Nov 2026) */

/**
 * Your own cards, laid out the same on an employee's Home and in HR's My Space.
 * Before the joining date: one Getting started card beside Leave, instead of a row of empty cards.
 * After: This week, then an even grid of same-height cards.
 */
export function MyHome() {
  const { can } = useAuth()
  const today = useQuery({ queryKey: ['attendance', 'today'], queryFn: attApi.today, enabled: can('me.attendance') })
  // Two even columns: requests beside leave, training beside pay. The next holiday sits in the Leave card.
  const grid = 'grid grid-cols-[minmax(0,1fr)] items-stretch gap-6 md:grid-cols-2 [&>*]:h-full'
  if (today.data?.starts_on) {
    return (
      <div className={grid}>
        <GettingStartedCard startsOn={today.data.starts_on} shift={today.data.first_day?.shift ?? null} />
        <LeaveCard holiday={false} />
      </div>
    )
  }
  return (
    <>
      <DocumentRequestsCard />
      <ThisWeekCard />
      <UnsentTimesheetsCard />
      <div className={grid}>
        <MyRequestsCard />
        <LeaveCard />
        <HomeTrainingCard />
        <LatestPayslipCard />
      </div>
    </>
  )
}

/** Before the first day: what's coming, in one place, instead of five empty cards. */
function GettingStartedCard({ startsOn, shift }: { startsOn: string; shift: { name: string; start: string; end: string } | null }) {
  const { can } = useAuth()
  const y = Number(startsOn.slice(0, 4))
  const training = useQuery({ queryKey: ['training', 'mine'], queryFn: trApi.mine, enabled: can('me.training') })
  const holidays = useQuery({ queryKey: ['holidays', y], queryFn: () => attApi.holidays(y), staleTime: 3_600_000 })
  const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })
  const nextHoliday = (holidays.data ?? []).filter((h) => h.date >= startsOn).sort((a, b) => a.date.localeCompare(b.date))[0]
  const assigned = training.data?.length ?? 0
  const open = (training.data ?? []).filter((a) => !a.completed_at)
  const rows: { icon: LucideIcon; title: string; text: string; to?: string; link?: string }[] = [
    { icon: CalendarCheck, title: `First day: ${day(startsOn)}`,
      text: `${shift ? `${shift.name} shift, ${shift.start}–${shift.end}. ` : ''}Check in from the office network when you arrive.` },
    { icon: IdCard, title: 'Your details', text: 'Check your profile is correct. To change anything other than your contact details, ask HR.', to: '/me/profile', link: 'My profile' },
    // Training with something to do gets its own highlighted block above the list (21 Nov 2026).
    ...(can('me.training') && !open.length ? [{ icon: BookOpen, title: 'Training',
      text: assigned ? 'All done: you’ve finished the training HR assigned you.' : 'Nothing assigned yet. Anything HR assigns you shows here.',
      ...(assigned ? { to: '/me/training', link: 'Open' } : {}) }] : []),
    ...(can('me.payslips') ? [{ icon: Wallet, title: 'Pay', text: 'Your first payslip shows here once HR finalises your first month’s payroll.' }] : []),
    { icon: Sun, title: 'Holidays', text: nextHoliday ? `Next: ${nextHoliday.name}, ${day(nextHoliday.date)}.` : 'No upcoming holidays added yet.' },
  ]
  return (
    <Card className="p-6">
      <CardHead icon={Rocket} tone="orange" title="Getting started" note={`You join on ${day(startsOn)}. Here’s what to expect.`} />
      {can('me.training') && open.length > 0 && (
        <div className="mb-4 rounded-xl bg-attention-soft p-4 ring-1 ring-attention/30">
          <div className="flex items-center gap-2">
            <BookOpen aria-hidden className="size-[18px] flex-none text-attention" />
            <span className="font-semibold">Training to do</span>
            <span className="rounded-full bg-attention px-2 py-0.5 text-[12px] font-semibold text-white">{open.length}</span>
          </div>
          <p className="mt-1 text-[14px] text-ink-2">You can start before your first day.</p>
          <ul className="mt-3 space-y-2">
            {open.slice(0, 3).map((a) => (
              <li key={a.id}>
                <Link to={`/me/training/${a.id}`} className="flex items-center gap-3 rounded-lg bg-surface px-3 py-2.5 shadow-card hover:bg-surface-2">
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold [overflow-wrap:anywhere]">{a.program.title}</span>
                    <span className={cx('block text-[13px]', a.overdue ? 'font-semibold text-bad' : 'text-ink-3')}>
                      {dueText(a)}{a.steps_total ? ` · ${a.steps_done} of ${a.steps_total} steps` : ''}
                    </span>
                  </span>
                  <span className="flex-none rounded-lg bg-brand px-3 py-1.5 text-[13.5px] font-semibold text-on-brand">{a.started_at ? 'Continue' : 'Start'}</span>
                </Link>
              </li>
            ))}
          </ul>
          {open.length > 3 && <Link to="/me/training" className="mt-2 inline-block text-[13px] font-semibold text-brand hover:underline">See all {open.length}</Link>}
        </div>
      )}
      <ul className="divide-y divide-line">
        {rows.map((r) => (
          <li key={r.title} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
            <r.icon aria-hidden className="mt-0.5 size-[18px] flex-none text-brand" />
            <span className="min-w-0 flex-1">
              <span className="block font-semibold">{r.title}</span>
              <span className="block text-[14px] text-ink-2">{r.text}</span>
            </span>
            {r.to && <Link to={r.to} className="flex-none text-[14px] font-semibold text-brand hover:underline">{r.link}</Link>}
          </li>
        ))}
      </ul>
    </Card>
  )
}
