import { useQuery } from '@tanstack/react-query'
import {
  ArrowRight, BookOpen, CalendarDays, ClipboardCheck, ClipboardList, Clock, DoorOpen, UserPlus, Users, Wallet, type LucideIcon,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import * as dashApi from '@/api/dashboard'
import type { HrDashboard as Data } from '@/api/types'
import { Banner, Card, Skeleton, StatusPill } from '@/components/ui'
import { CountUp } from '@/components/brand'
import { cx } from '@/lib/cx'
import { money, monthName } from '@/features/payroll/shared'
import { BarList, Columns } from './charts'

const shortMonth = (m: string) => new Date(`${m.slice(0, 7)}-01T00:00:00`).toLocaleDateString('en-IN', { month: 'short' })

/** Each section has its own brand tint, so it can be told apart at a glance (16 Nov 2026). */
const TONES = { indigo: 'bg-brand-tint text-[var(--viz-1)]', orange: 'bg-accent-soft text-accent-ink', teal: 'bg-teal-soft text-teal' } as const

export function Head({ icon: Icon, title, sub, to, link, tone = 'indigo' }: {
  icon: LucideIcon; title: string; sub?: string; to?: string; link?: string; tone?: keyof typeof TONES
}) {
  return (
    <div className="mb-4 flex items-start gap-3">
      <span className={cx('flex size-10 flex-none items-center justify-center rounded-xl', TONES[tone])}><Icon aria-hidden className="size-5" /></span>
      <div className="min-w-0 flex-1">
        <h2 className="text-[17px] font-bold tracking-[-0.01em]">{title}</h2>
        {sub && <p className="text-[13px] text-ink-3">{sub}</p>}
      </div>
      {to && <Link to={to} className="flex-none text-[14px] font-semibold text-brand hover:underline">{link}</Link>}
    </div>
  )
}

/**
 * A figure tile. Counts that need action (a tone and above zero) get a tint and a coloured edge so the eye goes there;
 * zeros stay quiet (16 Nov 2026).
 */
export function Num({ label, value, tone, small }: { label: string; value: number | string; tone?: 'attention' | 'bad' | 'good'; small?: boolean }) {
  const n = typeof value === 'number' ? value : 1
  const zero = value === 0
  const flagged = tone && n > 0
  return (
    <div className={cx('relative min-w-0 overflow-hidden rounded-xl px-4 py-3',
      flagged ? (tone === 'bad' ? 'bg-bad-soft' : tone === 'good' ? 'bg-good-soft' : 'bg-attention-soft') : 'bg-surface-2')}>
      {flagged && <span aria-hidden className={cx('absolute inset-y-0 left-0 w-[3px]', tone === 'bad' ? 'bg-bad' : tone === 'good' ? 'bg-good' : 'bg-accent')} />}
      <p className="text-[12.5px] leading-snug font-medium text-ink-2">{label}</p>
      <p className={cx('tabular mt-0.5 truncate leading-tight font-bold tracking-[-0.02em]', small ? 'text-[19px]' : 'text-[24px]',
        zero ? 'text-ink-3' : tone === 'attention' && n ? 'text-attention' : tone === 'bad' && n ? 'text-bad' : tone === 'good' && n ? 'text-good' : 'text-ink')}>
        {typeof value === 'number' ? <CountUp value={value} /> : value}
      </p>
    </div>
  )
}

/* ---------------------------------------------------------------- waiting for you */

function Waiting({ w }: { w: Data['waiting'] }) {
  const items: [number | null, string, string, string, LucideIcon][] = [
    [w.leave, 'leave request', 'leave requests', '/hr/leave', CalendarDays],
    [w.timesheets, 'timesheet day', 'timesheet days', '/hr/timesheets', ClipboardList],
    [w.attendance, 'attendance request', 'attendance requests', '/hr/attendance?view=requests', Clock],
    [w.onboarding, 'onboarding to review', 'onboardings to review', '/hr/onboarding', ClipboardCheck],
    [w.resignations, 'resignation', 'resignations', '/hr/offboarding', DoorOpen],
  ]
  const shown = items.filter(([n]) => n !== null) as [number, string, string, string, LucideIcon][]
  if (!shown.length) return null
  const total = shown.reduce((a, [n]) => a + n, 0)
  return (
    <section aria-labelledby="waiting-h">
      <h2 id="waiting-h" className="mb-3 text-[15px] font-bold">{total ? 'Waiting for you' : 'Nothing is waiting for you'}</h2>
      <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        {shown.map(([n, one, many, to, Icon]) => (
          <li key={to}>
            <Link to={to} className={cx('group relative flex h-full items-center gap-3 overflow-hidden rounded-2xl border p-4 transition motion-safe:hover:-translate-y-0.5 hover:shadow-card',
              n ? 'border-attention/40 bg-attention-soft/50 hover:bg-attention-soft' : 'border-line bg-surface hover:bg-surface-2')}>
              {n > 0 && <span aria-hidden className="absolute inset-x-0 top-0 h-[3px] bg-accent" />}
              <span className={cx('flex size-9 flex-none items-center justify-center rounded-xl', n ? 'bg-accent-soft text-accent-ink' : 'bg-surface-2 text-ink-3')}>
                <Icon aria-hidden className="size-[18px]" />
              </span>
              <span className="min-w-0 flex-1">
                <span className={cx('tabular block text-[22px] leading-tight font-bold', !n && 'text-ink-3')}><CountUp value={n} /></span>
                <span className="block text-[13px] text-ink-2">{n === 1 ? one : many}</span>
              </span>
              <ArrowRight aria-hidden className="size-4 flex-none text-ink-3 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

/* ---------------------------------------------------------------- sections */

function PeopleCard({ p }: { p: NonNullable<Data['people']> }) {
  return (
    <Card className="p-6">
      <Head icon={Users} title="People" sub="Everyone employed now, and how that changed" to="/hr/employees" link="Employees" />
      <div className="grid grid-cols-3 gap-3">
        <Num label="Active" value={p.active} />
        <Num label="Joined, last 30 days" value={p.joined_last_30_days} tone="good" />
        <Num label="Have left (all time)" value={p.left} />
      </div>
      <h3 className="mt-6 mb-2 text-[13.5px] font-semibold text-ink-2">Headcount, last 6 months</h3>
      <Columns title="Headcount at the end of each month" series={[{ name: 'Headcount', color: 'var(--viz-1)' }]} format={String}
        data={p.trend.map((m) => ({
          label: shortMonth(m.month), values: [m.headcount],
          tip: <><b className="block">{monthName(m.month)}</b>{m.headcount} employed · {m.joined} joined · {m.left} left</>,
        }))} />
      <div className="mt-6 grid gap-6 md:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div>
          <h3 className="mb-3 text-[13.5px] font-semibold text-ink-2">By department</h3>
          {p.by_department.length ? <BarList items={p.by_department} total={p.active} /> : <p className="text-[13.5px] text-ink-3">No one yet.</p>}
        </div>
        <div>
          <h3 className="mb-3 text-[13.5px] font-semibold text-ink-2">By employment type</h3>
          <ul className="flex flex-col gap-2 text-[13.5px]">
            {p.by_type.map((t) => (
              <li key={t.label} className="flex items-center justify-between gap-3">
                <span className={t.label === 'Not set' ? 'text-ink-3' : 'font-medium'}>{t.label}</span><span className="tabular font-semibold">{t.count}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Card>
  )
}

const SEGMENTS: { key: string; label: string; color: string; value: (a: NonNullable<Data['attendance']>) => number }[] = [
  { key: 'on_time', label: 'On time', color: 'var(--viz-1)', value: (a) => Math.max(0, a.checked_in - a.late) },
  { key: 'late', label: 'Late', color: 'var(--accent)', value: (a) => a.late },
  { key: 'on_leave', label: 'On leave', color: 'var(--teal)', value: (a) => a.on_leave },
  { key: 'not_in', label: 'Not in yet', color: 'var(--line-2)', value: (a) => a.not_checked_in },
]

function AttendanceCard({ a }: { a: NonNullable<Data['attendance']> }) {
  const notIn = a.not_checked_in
  return (
    <Card className="p-6">
      <Head icon={Clock} title="Attendance today" sub={new Date(`${a.date}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })}
        to="/hr/attendance" link="Register" />
      {a.expected + a.on_leave === 0 ? <p className="text-[14px] text-ink-3">Nobody is due in today.</p> : (
        <>
          {/* The day at a glance: one split bar, then the figures (16 Nov 2026). Remote check-ins are counted inside "In". */}
          <div className="mb-4 flex items-end justify-between gap-4">
            <p className="relative leading-none"><span className="tabular text-[32px] font-bold tracking-[-0.02em]"><CountUp value={a.checked_in} /></span>
              <span className="ml-1.5 text-[15px] font-semibold text-ink-2">of {a.expected} in</span></p>
            <ul className="flex flex-wrap justify-end gap-x-3 gap-y-1 text-[12px] text-ink-2">
              {SEGMENTS.map((g) => <li key={g.key} className="inline-flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-[3px]" style={{ background: g.color }} />{g.label}</li>)}
            </ul>
          </div>
          <div className="mb-4 flex h-3 gap-[2px] overflow-hidden rounded-full bg-surface-2" role="img"
            aria-label={`${a.checked_in - a.late} in on time, ${a.late} late, ${notIn} not in yet, ${a.on_leave} on leave`}>
            {SEGMENTS.map((g) => {
              const v = g.value(a)
              const all = a.expected + a.on_leave
              return v > 0 ? <span key={g.key} className="h-full first:rounded-l-full last:rounded-r-full" style={{ width: `${(v / all) * 100}%`, background: g.color }} /> : null
            })}
          </div>
          <div className="grid grid-cols-3 gap-3">
            <Num label="Checked in" value={a.checked_in} small />
            <Num label="Not in yet" value={notIn} tone="attention" small />
            <Num label="Late" value={a.late} tone="attention" small />
            <Num label="On leave" value={a.on_leave} small />
            <Num label="Working remotely" value={a.remote} small />
          </div>
        </>
      )}
    </Card>
  )
}

const RUN: Record<string, { label: string; tone: 'neutral' | 'attention' | 'good' }> = {
  not_started: { label: 'Not started', tone: 'neutral' },
  draft: { label: 'Being prepared', tone: 'attention' },
  returned: { label: 'Returned to HR', tone: 'attention' },
  submitted: { label: 'Waiting for Finance', tone: 'attention' },
  verified: { label: 'Waiting for the Director', tone: 'attention' },
  approved: { label: 'Waiting for payment', tone: 'attention' },
  paid: { label: 'Paid', tone: 'good' },
  finalized: { label: 'Paid', tone: 'good' },
}

function PayrollCard({ pay }: { pay: NonNullable<Data['payroll']> }) {
  const c = pay.current
  const lf = pay.last_finalized
  const st = RUN[c.status] ?? { label: c.status, tone: 'neutral' as const }
  return (
    <Card className="relative overflow-hidden p-6">
      <span aria-hidden className="absolute inset-x-0 top-0 h-[3px] bg-accent" />
      <Head tone="orange" icon={Wallet} title="Payroll" sub="Visible only to people with pay access" to={`/hr/payroll/${c.month.slice(0, 7)}`} link="Open" />
      <div className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-line px-4 py-3">
        <span className="font-semibold">{monthName(c.month)}</span>
        <StatusPill tone={st.tone}>{st.label}</StatusPill>
        <span className="text-[13.5px] text-ink-3">
          {c.status === 'not_started' ? 'Start it from Payroll once the month’s leave is settled.'
            : `${c.people} ${c.people === 1 ? 'person' : 'people'}`}
          {(c.status === 'draft' || c.status === 'returned') && c.blocking > 0 && <span className="font-semibold text-bad"> · {c.blocking} must be fixed</span>}
          {(c.status === 'draft' || c.status === 'returned') && c.warnings > 0 && <> · {c.warnings} to check</>}
        </span>
      </div>
      {lf ? (
        <>
          <h3 className="mb-2 text-[13.5px] font-semibold text-ink-2">Last finalised: {monthName(lf.month)} · {lf.people} paid</h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Num label="Gross" value={money(lf.gross)} small />
            <Num label="Deductions" value={money(lf.deductions)} small />
            <Num label="Net pay" value={money(lf.net)} small />
            <Num label="Employer cost" value={money(lf.employer_costs)} small />
          </div>
        </>
      ) : <p className="text-[14px] text-ink-3">No month has been finalised yet.</p>}
      {pay.trend.length > 0 && (
        <>
          <h3 className="mt-6 mb-2 text-[13.5px] font-semibold text-ink-2">Gross and net pay, last 6 months</h3>
          <Columns title="Gross and net pay by month" format={(v) => money(v)} height={140}
            series={[{ name: 'Gross', color: 'var(--viz-1)' }, { name: 'Net pay', color: 'var(--viz-2)' }]}
            data={lastSix(pay.trend).map((m) => ({
              label: shortMonth(m.month), values: m.totals ? [Number(m.totals.gross), Number(m.totals.net)] : [0, 0],
              tip: m.totals ? <><b className="block">{monthName(m.month)}</b>Gross {money(m.totals.gross)} · Net {money(m.totals.net)} · {m.totals.people} paid</>
                : <><b className="block">{monthName(m.month)}</b>Not finalised</>,
            }))} />
        </>
      )}
    </Card>
  )
}

function lastSix(trend: NonNullable<Data['payroll']>['trend']) {
  const now = new Date()
  const months = Array.from({ length: 6 }, (_, i) => {
    const d = new Date(now.getFullYear(), now.getMonth() - 6 + i, 1)
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
  })
  return months.map((m) => ({ month: m, totals: trend.find((t) => t.month === m) ?? null }))
}

function LifecycleCard({ onb, exits }: { onb: Data['onboarding']; exits: Data['exits'] }) {
  return (
    <Card className="p-6">
      <Head tone="teal" icon={UserPlus} title="Joining and leaving" />
      {onb && (
        <>
          <div className="mb-2 flex items-center justify-between"><h3 className="text-[13.5px] font-semibold text-ink-2">Onboarding</h3>
            <Link to="/hr/onboarding" className="text-[13px] font-semibold text-brand hover:underline">Open</Link></div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Num label="To review" value={onb.submitted} tone="attention" small />
            <Num label="Filling in" value={onb.in_progress + onb.returned} small />
            <Num label="Invited" value={onb.invited} small />
            <Num label="Past joining date" value={onb.overdue} tone="bad" small />
          </div>
        </>
      )}
      {exits && (
        <>
          <div className={cx('mb-2 flex items-center justify-between', onb && 'mt-5')}><h3 className="text-[13.5px] font-semibold text-ink-2">Offboarding</h3>
            <Link to="/hr/offboarding" className="text-[13px] font-semibold text-brand hover:underline">Open</Link></div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Num label="Resignations" value={exits.requested} tone="attention" small />
            <Num label="Serving notice" value={exits.scheduled} small />
            <Num label="Leaving in 30 days" value={exits.leaving_in_30_days} small />
            <Num label="Left, last 30 days" value={exits.completed_last_30_days} small />
          </div>
        </>
      )}
    </Card>
  )
}

function TrainingCard({ t }: { t: NonNullable<Data['training']> }) {
  return (
    <Card className="p-6">
      <Head tone="orange" icon={BookOpen} title="Training" to="/hr/training?view=progress" link="Progress" />
      <div className="grid grid-cols-3 gap-3">
        <Num label="Not finished" value={t.open} small />
        <Num label="Overdue" value={t.overdue} tone="bad" small />
        <Num label="Completed, 30 days" value={t.completed_last_30_days} tone="good" small />
      </div>
    </Card>
  )
}

/** People whose invite email failed: HR sends them a new invite from their profile (5 Dec 2026). */
function FailedInvites({ people }: { people: NonNullable<Data['failed_invites']> }) {
  return (
    <Banner kind="bad" title={people.length === 1 ? '1 invite email failed' : `${people.length} invite emails failed`}>
      They can’t sign in until they get a new invite. Open their profile and choose Send a new invite:{' '}
      {people.map((p, i) => (
        <span key={p.id}>
          {i > 0 && ', '}
          <Link to={`/hr/employees/${p.id}`} className="font-semibold underline">{p.full_name} ({p.employee_id})</Link>
        </span>
      ))}
    </Banner>
  )
}

/** Documents HR asked current staff for: waiting on the employee, or uploaded and waiting on HR (15 Dec 2026). */
function DocumentRequests({ items }: { items: NonNullable<Data['document_requests']> }) {
  const toCheck = items.filter((r) => r.status === 'uploaded').length
  return (
    <Banner kind="attention" title={`Waiting on documents: ${items.length}${toCheck ? `, ${toCheck} uploaded and ready for you to check` : ''}`}>
      {items.map((r, i) => (
        <span key={r.id}>
          {i > 0 && ', '}
          <Link to={`/hr/employees/${r.employee_id}?tab=documents`} className="font-semibold underline">
            {r.full_name} ({r.title}{r.status === 'uploaded' ? ', uploaded' : ''})
          </Link>
        </span>
      ))}
    </Banner>
  )
}

/* ---------------------------------------------------------------- the dashboard */

function AbscondingFlags({ flags }: { flags: NonNullable<Data['absconding_flags']> }) {
  return (
    <Banner kind="bad" title={flags.length === 1 ? '1 employee absent 7+ working days' : `${flags.length} employees absent 7+ working days`}>
      No check-in, approved leave, WFH, or on-duty:{' '}
      {flags.map((f, i) => (
        <span key={f.employee_id}>
          {i > 0 && ', '}
          <Link to={`/hr/offboarding`} className="font-semibold underline">
            {f.full_name} ({f.employee_code}, {f.absent_working_days}d{f.in_notice ? ', on notice' : ''})
          </Link>
        </span>
      ))}
    </Banner>
  )
}

function SettlementsDue({ items }: { items: NonNullable<Data['settlements_due']> }) {
  return (
    <Banner kind="attention" title={items.length === 1 ? '1 final settlement due' : `${items.length} final settlements due`}>
      Due within 7 days or overdue:{' '}
      {items.map((s, i) => (
        <span key={s.case_id}>
          {i > 0 && ', '}
          <Link to={`/hr/offboarding/${s.case_id}`} className="font-semibold underline">
            {s.full_name} ({s.employee_code}, due {s.due_date}{s.overdue ? ' — overdue' : ''})
          </Link>
        </span>
      ))}
    </Banner>
  )
}

export function HrDashboard() {
  const q = useQuery({ queryKey: ['dashboard', 'hr'], queryFn: dashApi.hr, refetchInterval: 60_000 })
  if (q.isPending) return <div className="grid gap-6 xl:grid-cols-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-64 rounded-2xl" />)}</div>
  if (q.isError) return <Banner kind="bad">Couldn’t load the dashboard. Refresh to try again.</Banner>
  const d = q.data
  return (
    <div className="flex flex-col gap-6">
      <Waiting w={d.waiting} />
      {d.failed_invites && d.failed_invites.length > 0 && <FailedInvites people={d.failed_invites} />}
      {d.absconding_flags && d.absconding_flags.length > 0 && <AbscondingFlags flags={d.absconding_flags} />}
      {d.settlements_due && d.settlements_due.length > 0 && <SettlementsDue items={d.settlements_due} />}
      {d.document_requests && d.document_requests.length > 0 && <DocumentRequests items={d.document_requests} />}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-2">
        <div className="flex flex-col gap-6">
          {d.attendance && <AttendanceCard a={d.attendance} />}
          {d.people && <PeopleCard p={d.people} />}
        </div>
        <div className="flex flex-col gap-6">
          {d.payroll && <PayrollCard pay={d.payroll} />}
          {(d.onboarding || d.exits) && <LifecycleCard onb={d.onboarding} exits={d.exits} />}
          {d.training && <TrainingCard t={d.training} />}
        </div>
      </div>
    </div>
  )
}
