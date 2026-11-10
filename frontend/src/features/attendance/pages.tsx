import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, CalendarDays, Download, Plus, Search, Settings2 } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import * as attApi from '@/api/attendance'
import { ApiError, downloadFile } from '@/api/client'
import type { AttendanceDay, AttendanceRequest, RegisterRow, RequestKind } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, EmptyState, PageHeader, Segmented, Skeleton, StatusPill, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { timeAgo } from '@/lib/format'
import { AttendanceSettings } from './Settings'
import {
  DayDrawer, Flags, KIND, MonthCalendar, MonthNav, REQ_STATUS, RequestDialog, ReviewList, StatusBadge, SummaryStrip,
  errText, hours, localDate, requestWhen, thisMonth,
} from './shared'
import { TodayCard } from './TodayCard'

function useParam(name: string, fallback: string): [string, (v: string) => void] {
  const [params, setParams] = useSearchParams()
  const value = params.get(name) || fallback
  return [value, (v) => { const n = new URLSearchParams(params); if (v && v !== fallback) n.set(name, v); else n.delete(name); setParams(n, { replace: true }) }]
}

/* ---------------------------------------------------------------- My attendance */

export function MyAttendancePage() {
  const [month, setMonth] = useParam('month', thisMonth())
  const q = useQuery({ queryKey: ['attendance', 'mine', month], queryFn: () => attApi.myMonth(month) })
  const reqs = useQuery({ queryKey: ['attendance', 'my-requests'], queryFn: attApi.myRequests })
  const [open, setOpen] = useState<AttendanceDay | null>(null)
  const [asking, setAsking] = useState<{ kind: RequestKind; date?: string; day?: AttendanceDay } | null>(null)
  return (
    <>
      <PageHeader title="My attendance" description="Check in and out from the office network. Ask for a correction if something’s wrong."
        actions={<Button onClick={() => setAsking({ kind: 'correction' })}><Plus aria-hidden className="size-[18px]" /> New request</Button>} />
      <div className="flex flex-col gap-6">
        <TodayCard compact />
        <Card className="p-6">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-[17px] font-bold">Month</h2>
            <MonthNav month={month} onChange={setMonth} />
          </div>
          {q.isPending ? <Skeleton className="h-96" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner> : (
            <div className="flex flex-col gap-5">
              <SummaryStrip s={q.data.summary} />
              <MonthCalendar data={q.data} onOpen={setOpen} />
            </div>
          )}
        </Card>
        <Card className="p-6">
          <h2 className="mb-4 text-[17px] font-bold">My requests</h2>
          {reqs.isPending ? <Skeleton className="h-24" /> : <MyRequests items={reqs.data ?? []} />}
        </Card>
      </div>
      <DayDrawer day={open} onClose={() => setOpen(null)}
        onRequest={(d) => { setOpen(null); setAsking({ kind: 'correction', date: d.date, day: d }) }} />
      {asking && <RequestDialog initial={asking} onClose={() => setAsking(null)} />}
    </>
  )
}

function MyRequests({ items }: { items: AttendanceRequest[] }) {
  const qc = useQueryClient()
  const toast = useToast()
  const cancel = useMutation({
    mutationFn: (id: string) => attApi.cancelRequest(id),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['attendance'] }); toast('good', 'Request cancelled.') },
    onError: (e) => toast('bad', errText(e)),
  })
  if (!items.length) return <p className="text-[14px] text-ink-3">No requests yet. Use “New request” to fix a day or to work from home.</p>
  return (
    <ul className="divide-y divide-line">
      {items.map((r) => (
        <li key={r.id} className="flex flex-wrap items-center gap-3 py-3">
          <div className="min-w-0 flex-1">
            <p className="flex flex-wrap items-center gap-2 font-semibold">
              {KIND[r.kind]} <StatusPill tone={REQ_STATUS[r.status].tone}>{REQ_STATUS[r.status].label}</StatusPill>
            </p>
            <p className="tabular text-[13.5px] text-ink-2">{requestWhen(r)}</p>
            <p className="text-[12.5px] text-ink-3">
              {r.reviewed_by ? `${REQ_STATUS[r.status].label} by ${r.reviewed_by}${r.review_note ? `: ${r.review_note}` : ''}` : `Sent ${timeAgo(r.created_at)}`}
            </p>
          </div>
          {r.can_cancel && <Button variant="ghost" size="sm" busy={cancel.isPending && cancel.variables === r.id} onClick={() => cancel.mutate(r.id)}>Cancel</Button>}
        </li>
      ))}
    </ul>
  )
}

/* ---------------------------------------------------------------- the register (one day, many people) */

type Filter = 'all' | 'not_in' | 'late' | 'remote'

function Register({ scope, base }: { scope: attApi.Scope; base: string }) {
  const [day, setDay] = useParam('day', localDate())
  const [filter, setFilter] = useState<Filter>('all')
  const [q, setQ] = useState('')
  const navigate = useNavigate()
  const rows = useQuery({ queryKey: ['attendance', 'register', scope, day], queryFn: () => attApi.register(day, scope) })
  const list = rows.data ?? []
  const working = list.filter((r) => r.day.day_type === 'working')
  const counts = {
    all: list.length,
    not_in: list.filter((r) => ['not_checked_in', 'absent'].includes(r.day.status)).length,
    late: list.filter((r) => r.day.late).length,
    remote: list.filter((r) => r.day.remote).length,
  }
  const shown = list.filter((r) => {
    if (filter === 'not_in' && !['not_checked_in', 'absent'].includes(r.day.status)) return false
    if (filter === 'late' && !r.day.late) return false
    if (filter === 'remote' && !r.day.remote) return false
    const t = q.trim().toLowerCase()
    return !t || r.employee.full_name.toLowerCase().includes(t) || r.employee.employee_id.toLowerCase().includes(t)
  })
  return (
    <Card>
      <div className="flex flex-col gap-3 border-b border-line p-4 xl:flex-row xl:items-center">
        <div className="flex items-center gap-3">
          <label htmlFor="reg-day" className="sr-only">Date</label>
          <input id="reg-day" type="date" value={day} max={localDate()} onChange={(e) => setDay(e.target.value)}
            className="h-10 rounded-[10px] border border-line-2 bg-surface px-3 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
          <span className="text-[13.5px] text-ink-3">{working.length} expected</span>
        </div>
        <div className="xl:flex-1"><Segmented<Filter> label="Filter" value={filter} onChange={setFilter} options={[
          { value: 'all', label: 'Everyone', count: counts.all },
          { value: 'not_in', label: day === localDate() ? 'Not in yet' : 'Absent', count: counts.not_in },
          { value: 'late', label: 'Late', count: counts.late },
          { value: 'remote', label: 'Remote', count: counts.remote },
        ]} /></div>
        <div className="relative xl:w-60">
          <label htmlFor="reg-q" className="sr-only">Search</label>
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
          <input id="reg-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or Employee ID"
            className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
        </div>
      </div>
      {rows.isPending ? <div className="flex flex-col gap-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
        : rows.isError ? <div className="p-5"><Banner kind="bad">{errText(rows.error, 'Couldn’t load.')}</Banner></div>
          : shown.length === 0 ? <EmptyState icon={CalendarDays} title={list.length ? 'No one matches' : 'No one to show'}>{list.length ? 'Try another filter.' : 'People appear here from their joining date.'}</EmptyState>
            : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-[14.5px] md:min-w-[760px]">
                  <thead>
                    <tr className="text-[12.5px] font-semibold text-ink-3">
                      <th scope="col" className="px-5 pt-4 pb-2 font-semibold">Person</th>
                      <th scope="col" className="px-3 pt-4 pb-2 font-semibold">Status</th>
                      <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">In</th>
                      <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">Out</th>
                      <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold lg:table-cell">Time</th>
                      <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold lg:table-cell">Network</th>
                    </tr>
                  </thead>
                  <tbody>{shown.map((r) => <RegisterLine key={r.employee.id} r={r} onOpen={() => navigate(`${base}/${r.employee.id}?month=${day.slice(0, 7)}`)} />)}</tbody>
                </table>
              </div>
            )}
    </Card>
  )
}

function RegisterLine({ r, onOpen }: { r: RegisterRow; onOpen: () => void }) {
  const d = r.day
  return (
    <tr onClick={onOpen} className="cursor-pointer border-t border-line hover:bg-surface-2/60">
      <td className="px-5 py-3">
        <span className="flex items-center gap-3">
          <Avatar name={r.employee.full_name} seed={r.employee.employee_id} />
          <span className="min-w-0">
            <span className="block truncate font-semibold">{r.employee.full_name}</span>
            <span className="tabular block text-[13px] text-ink-3">{r.employee.employee_id}{r.employee.department && `, ${r.employee.department.name}`}</span>
          </span>
        </span>
      </td>
      <td className="px-3 py-3">
        <div className="flex flex-wrap items-center gap-1.5"><StatusBadge day={d} /><Flags day={d} /></div>
        <p className="tabular mt-1 text-[12.5px] text-ink-3 md:hidden">{d.check_in ?? '—'} – {d.check_out ?? '—'}</p>
      </td>
      <td className="tabular hidden px-3 py-3 md:table-cell">{d.check_in ?? '—'}</td>
      <td className="tabular hidden px-3 py-3 md:table-cell">{d.check_out ?? '—'}</td>
      <td className="tabular hidden px-3 py-3 lg:table-cell">{d.check_in ? hours(d.worked_minutes) : '—'}</td>
      <td className="hidden px-3 py-3 text-[13px] text-ink-2 lg:table-cell">{d.check_in_network ?? '—'}</td>
    </tr>
  )
}

/* ---------------------------------------------------------------- the monthly report */

function Report({ scope, base }: { scope: attApi.Scope; base: string }) {
  const [month, setMonth] = useParam('month', thisMonth())
  const navigate = useNavigate()
  const toast = useToast()
  const q = useQuery({ queryKey: ['attendance', 'report', scope, month], queryFn: () => attApi.report(month, scope) })
  const [busy, setBusy] = useState(false)
  const download = async () => {
    setBusy(true)
    try { await downloadFile(attApi.reportCsvPath(month, scope), `attendance-${month}.csv`) } catch { toast('bad', 'Couldn’t download the report.') } finally { setBusy(false) }
  }
  const cols = ['Working days', 'Present', 'Half days', 'On leave', 'Absent', 'Late', 'No check-out', 'Remote', 'Time in office']
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4">
        <MonthNav month={month} onChange={setMonth} />
        <Button variant="secondary" busy={busy} onClick={download}><Download aria-hidden className="size-4" /> Download CSV</Button>
      </div>
      {q.isPending ? <div className="p-5"><Skeleton className="h-48" /></div>
        : q.isError ? <div className="p-5"><Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner></div>
          : !q.data.length ? <EmptyState icon={CalendarDays} title="No one to show" />
            : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[860px] text-left text-[14px]">
                  <thead>
                    <tr className="text-[12.5px] font-semibold text-ink-3">
                      <th scope="col" className="px-5 pt-4 pb-2 font-semibold">Person</th>
                      {cols.map((c) => <th key={c} scope="col" className="px-3 pt-4 pb-2 text-right font-semibold">{c}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {q.data.map(({ employee: e, summary: s }) => (
                      <tr key={e.id} onClick={() => navigate(`${base}/${e.id}?month=${month}`)} className="cursor-pointer border-t border-line hover:bg-surface-2/60">
                        <td className="px-5 py-3">
                          <span className="block font-semibold">{e.full_name}</span>
                          <span className="tabular block text-[12.5px] text-ink-3">{e.employee_id}</span>
                        </td>
                        {[s.working_days, s.present, s.half_day, s.on_leave, s.absent, s.late, s.missing_checkout, s.remote].map((v, i) => (
                          <td key={i} className={cx('tabular px-3 py-3 text-right', v > 0 && i === 4 && 'font-semibold text-bad', v > 0 && (i === 5 || i === 6) && 'font-semibold text-attention')}>{v}</td>
                        ))}
                        <td className="tabular px-3 py-3 text-right">{hours(s.worked_minutes)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
    </Card>
  )
}

/* ---------------------------------------------------------------- requests queue */

function Requests({ scope }: { scope: attApi.Scope }) {
  const [status, setStatus] = useParam('requests', 'pending')
  const q = useQuery({ queryKey: ['attendance', 'requests', scope, status], queryFn: () => attApi.requests(status as AttendanceRequest['status'], scope) })
  return (
    <Card className="p-5">
      <div className="mb-4">
        <Segmented<string> label="Request status" value={status} onChange={setStatus} options={[
          { value: 'pending', label: 'Waiting' }, { value: 'approved', label: 'Approved' }, { value: 'rejected', label: 'Rejected' },
        ]} />
      </div>
      {q.isPending ? <Skeleton className="h-32" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner>
        : <ReviewList items={q.data} emptyText={status === 'pending' ? 'Nothing waiting for you.' : 'Nothing here.'} />}
    </Card>
  )
}

/* ---------------------------------------------------------------- Team attendance (managers) */

type TeamTab = 'today' | 'month' | 'requests'

export function TeamAttendancePage() {
  const { can } = useAuth()
  const [tab, setTab] = useParam('view', 'today')
  const counts = useQuery({ queryKey: ['attendance', 'counts', 'team'], queryFn: () => attApi.counts('team') })
  const canReview = can('attendance.approve.team') || can('attendance.manage')
  return (
    <>
      <PageHeader title="Team attendance" description="Your direct reports: who’s in, the month so far, and requests waiting for you." />
      <div className="mb-5">
        <Segmented<TeamTab> label="View" value={tab as TeamTab} onChange={setTab} options={[
          { value: 'today', label: 'Day' },
          { value: 'month', label: 'Month' },
          ...(canReview ? [{ value: 'requests' as TeamTab, label: 'Requests', count: counts.data?.pending_requests }] : []),
        ]} />
      </div>
      {tab === 'month' ? <Report scope="team" base="/team/attendance" /> : tab === 'requests' && canReview ? <Requests scope="team" /> : <Register scope="team" base="/team/attendance" />}
    </>
  )
}

/* ---------------------------------------------------------------- HR attendance */

type HrTab = 'today' | 'month' | 'requests' | 'settings'

export function HrAttendancePage() {
  const [tab, setTab] = useParam('view', 'today')
  const counts = useQuery({ queryKey: ['attendance', 'counts', 'all'], queryFn: () => attApi.counts('all') })
  const c = counts.data
  return (
    <>
      <PageHeader title="Attendance" description="Office-network check-ins for everyone, corrections, shifts, holidays and the networks that count as the office."
        actions={tab !== 'settings' && <Button variant="secondary" onClick={() => setTab('settings')}><Settings2 aria-hidden className="size-[18px]" /> Settings</Button>} />
      {tab !== 'settings' && (
        <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-5">
          {([['Expected today', c?.expected], ['Checked in', c?.checked_in], ['Not in yet', c?.not_checked_in], ['Late', c?.late], ['Requests waiting', c?.pending_requests]] as const).map(([l, v]) => (
            <div key={l} className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
              <p className="text-[13px] font-medium text-ink-2">{l}</p>
              {counts.isPending ? <Skeleton className="mt-2 h-7 w-12" /> : <p className={cx('tabular mt-1 text-[24px] leading-tight font-bold', l === 'Requests waiting' && v ? 'text-attention' : '')}>{v ?? 0}</p>}
            </div>
          ))}
        </div>
      )}
      <div className="mb-5">
        <Segmented<HrTab> label="View" value={tab as HrTab} onChange={setTab} options={[
          { value: 'today', label: 'Day' }, { value: 'month', label: 'Monthly report' },
          { value: 'requests', label: 'Requests', count: c?.pending_requests }, { value: 'settings', label: 'Settings' },
        ]} />
      </div>
      {tab === 'month' ? <Report scope="all" base="/hr/attendance" /> : tab === 'requests' ? <Requests scope="all" />
        : tab === 'settings' ? <AttendanceSettings /> : <Register scope="all" base="/hr/attendance" />}
    </>
  )
}

/* ---------------------------------------------------------------- one person's month (HR and managers) */

export function EmployeeAttendancePage({ back }: { back: { to: string; label: string } }) {
  const { id = '' } = useParams()
  const [month, setMonth] = useParam('month', thisMonth())
  const q = useQuery({ queryKey: ['attendance', 'employee', id, month], queryFn: () => attApi.employeeMonth(id, month) })
  const [open, setOpen] = useState<AttendanceDay | null>(null)
  const [editing, setEditing] = useState<AttendanceDay | null>(null)
  if (q.isError && q.error instanceof ApiError && q.error.status === 404) return <NotFound />
  const e = q.data?.employee
  return (
    <div className="flex flex-col gap-6">
      <Link to={back.to} className="-mb-2 inline-flex items-center gap-1.5 self-start text-[14px] font-semibold text-ink-2 hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> {back.label}
      </Link>
      <Card className="p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
          {e ? <Avatar name={e.full_name} seed={e.employee_id} size={56} /> : <Skeleton className="size-14 rounded-full" />}
          <div className="flex-1">
            <h1 className="text-[24px] leading-tight font-bold tracking-[-0.02em]">{e?.full_name ?? '…'}</h1>
            <p className="text-ink-2"><span className="tabular font-semibold">{e?.employee_id}</span>{e?.designation && `, ${e.designation.name}`}</p>
          </div>
          <MonthNav month={month} onChange={setMonth} />
        </div>
      </Card>
      <Card className="p-6">
        {q.isPending ? <Skeleton className="h-96" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner> : (
          <div className="flex flex-col gap-5">
            <SummaryStrip s={q.data.summary} />
            <MonthCalendar data={q.data} onOpen={setOpen} />
            {q.data.can_edit && <p className="text-[13px] text-ink-3">Open a day to correct it. Every correction is recorded with your note.</p>}
          </div>
        )}
      </Card>
      <DayDrawer day={open} onClose={() => setOpen(null)} onEdit={q.data?.can_edit ? (d) => { setOpen(null); setEditing(d) } : undefined} />
      {editing && <EditDayDialog employeeId={id} day={editing} onClose={() => setEditing(null)} />}
    </div>
  )
}

function EditDayDialog({ employeeId, day, onClose }: { employeeId: string; day: AttendanceDay; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [ci, setCi] = useState(day.check_in ?? '')
  const [co, setCo] = useState(day.check_out ?? '')
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => attApi.editDay(employeeId, day.date, { check_in_time: ci || null, check_out_time: co || null, note: note.trim() }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['attendance'] }); toast('good', 'Day corrected.'); onClose() },
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title="Correct this day" description={`${new Date(`${day.date}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}. Leave both times empty to clear the day.`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (note.trim().length < 3) setError('Add a note saying why.'); else m.mutate() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <div className="grid grid-cols-2 gap-4">
          <TextField label="Check-in" type="time" value={ci} onChange={(e) => setCi(e.target.value)} />
          <TextField label="Check-out" type="time" value={co} onChange={(e) => setCo(e.target.value)} />
        </div>
        <TextField label="Note" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Network outage, confirmed by the manager" />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>Save</Button>
        </div>
      </form>
    </Dialog>
  )
}

