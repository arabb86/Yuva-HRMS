import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Briefcase, CalendarClock, ChevronLeft, ChevronRight, FileText, Home, MapPin, Pencil, Plane, Wifi } from 'lucide-react'

import * as attApi from '@/api/attendance'
import { ApiError } from '@/api/client'
import type { AttendanceDay, AttendanceMonth, AttendanceRequest, AttendanceSummary, DayStatus, RequestKind } from '@/api/types'
import { FileViewer, type ViewedFile } from '@/components/FileViewer'
import { Banner, Button, Dialog, Drawer, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { cx } from '@/lib/cx'
import { timeAgo } from '@/lib/format'
import { formatDate } from '@/lib/labels'

/* ---------------------------------------------------------------- labels */

type Tone = 'good' | 'attention' | 'bad' | 'neutral' | 'brand'

export const STATUS: Record<DayStatus, { label: string; tone: Tone }> = {
  present: { label: 'Present', tone: 'good' },
  half_day: { label: 'Half day', tone: 'attention' },
  absent: { label: 'Absent', tone: 'bad' },
  on_leave: { label: 'On leave', tone: 'brand' },
  missing_checkout: { label: 'No check-out', tone: 'attention' },
  working: { label: 'Checked in', tone: 'brand' },
  not_checked_in: { label: 'Not checked in', tone: 'neutral' },
  weekly_off: { label: 'Weekly off', tone: 'neutral' },
  holiday: { label: 'Holiday', tone: 'brand' },
  upcoming: { label: '', tone: 'neutral' },
  not_employed: { label: '', tone: 'neutral' },
}

export const KIND: Record<RequestKind, string> = { correction: 'Correction', work_from_home: 'Work from home', on_duty: 'Client site' }
export const REQ_STATUS: Record<AttendanceRequest['status'], { label: string; tone: Tone }> = {
  pending: { label: 'Waiting', tone: 'attention' },
  manager_approved: { label: 'Waiting for HR', tone: 'brand' },
  approved: { label: 'Approved', tone: 'good' },
  rejected: { label: 'Rejected', tone: 'bad' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
}

const CELL: Record<Tone, string> = {
  good: 'bg-good-soft/70',
  attention: 'bg-attention-soft/80',
  bad: 'bg-bad-soft/70',
  brand: 'bg-brand-soft/70',
  neutral: 'bg-surface-2/70',
}
const DOT: Record<Tone, string> = { good: 'bg-good', attention: 'bg-attention', bad: 'bg-bad', brand: 'bg-brand', neutral: 'bg-ink-3' }

export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export function hours(min: number | null | undefined): string {
  if (min === null || min === undefined) return '—'
  const h = Math.floor(min / 60)
  const m = min % 60
  return h ? (m ? `${h}h ${m}m` : `${h}h`) : `${m}m`
}

export function errText(e: unknown, fallback = 'That didn’t work.') {
  if (!(e instanceof ApiError)) return fallback
  const first = Object.values(e.details ?? {})[0]
  return first && !e.message.includes(first) ? `${e.message} ${first}` : e.message
}

export function localDate(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
export const thisMonth = () => localDate().slice(0, 7)
export function shiftMonth(month: string, by: number) {
  const [y, m] = month.split('-').map(Number)
  const d = new Date(y, m - 1 + by, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}
export const monthLabel = (month: string) =>
  new Date(`${month}-01T00:00:00`).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })
export const dayLabel = (d: string) =>
  new Date(`${d}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })

export function dayText(day: AttendanceDay) {
  if (day.status === 'holiday' && day.holiday_name) return day.holiday_name
  if (day.status === 'on_leave' && day.leave) return day.leave
  return STATUS[day.status].label
}

export function StatusBadge({ day }: { day: AttendanceDay }) {
  const s = STATUS[day.status]
  if (!s.label) return null
  return <StatusPill tone={s.tone}>{dayText(day)}</StatusPill>
}

export function Flags({ day }: { day: AttendanceDay }) {
  return (
    <>
      {day.late && <Tag>Late by {hours(day.late_minutes)}</Tag>}
      {day.late_covered && <Tag>Late, covered</Tag>}
      {day.overtime_minutes > 0 && <Tag>Overtime {hours(day.overtime_minutes)}</Tag>}
      {day.left_early && <Tag>Left {hours(day.early_minutes)} early</Tag>}
      {day.remote && <Tag>{KIND[day.remote]}</Tag>}
      {day.leave && day.leave_half && <Tag>{day.leave}, {day.leave_half === 'first' ? 'morning' : 'afternoon'}</Tag>}
      {day.is_corrected && <Tag>Corrected</Tag>}
      {day.has_pending_request && <Tag>Request waiting</Tag>}
    </>
  )
}

/* ---------------------------------------------------------------- month header and summary */

export function MonthNav({ month, onChange, allowFuture = false }: { month: string; onChange: (m: string) => void; allowFuture?: boolean }) {
  const atNow = !allowFuture && month >= thisMonth()
  return (
    <div className="flex items-center gap-1">
      <Button variant="secondary" size="icon" aria-label="Previous month" onClick={() => onChange(shiftMonth(month, -1))}>
        <ChevronLeft aria-hidden className="size-[18px]" />
      </Button>
      <span className="min-w-[150px] text-center text-[15px] font-bold" aria-live="polite">{monthLabel(month)}</span>
      <Button variant="secondary" size="icon" aria-label="Next month" disabled={atNow} onClick={() => onChange(shiftMonth(month, 1))}>
        <ChevronRight aria-hidden className="size-[18px]" />
      </Button>
    </div>
  )
}

export function SummaryStrip({ s, leftEarly }: { s: AttendanceSummary; leftEarly?: boolean }) {
  const items: [string, number | string, Tone?][] = [
    ['Present', s.present, 'good'],
    ['Half days', s.half_day, 'attention'],
    ['On leave', s.on_leave],
    ['Absent', s.absent, 'bad'],
    ['Late', s.late, 'attention'],
    ...(leftEarly || s.left_early ? [['Left early', s.left_early, 'attention'] as [string, number, Tone]] : []),
    ['No check-out', s.missing_checkout, 'attention'],
    ['Remote', s.remote],
    ['Time in office', hours(s.worked_minutes)],
    ...(s.overtime_minutes > 0 ? [['Overtime', hours(s.overtime_minutes)] as [string, string]] : []),
  ]
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fill,minmax(118px,1fr))]">
      {items.map(([label, value, tone]) => (
        <div key={label} className="rounded-xl bg-surface-2 px-4 py-3">
          <dt className="text-[12.5px] font-medium text-ink-2">{label}</dt>
          <dd className={cx('tabular mt-0.5 text-[22px] leading-tight font-bold whitespace-nowrap',
            typeof value === 'number' && value > 0 && tone === 'bad' && 'text-bad',
            typeof value === 'number' && value > 0 && tone === 'attention' && 'text-attention')}>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

/* ---------------------------------------------------------------- calendar */

export function MonthCalendar({ data, onOpen }: { data: AttendanceMonth; onOpen: (d: AttendanceDay) => void }) {
  const today = localDate()
  const lead = (new Date(`${data.days[0].date}T00:00:00`).getDay() + 6) % 7
  return (
    <>
      {/* Desktop and tablet: a calendar grid */}
      <div className="hidden sm:block">
        <div className="grid grid-cols-7 gap-2 pb-2 text-center text-[12.5px] font-semibold text-ink-3">
          {WEEKDAYS.map((w) => <div key={w}>{w}</div>)}
        </div>
        <div className="grid grid-cols-7 gap-2">
          {Array.from({ length: lead }, (_, i) => <div key={`pad-${i}`} />)}
          {data.days.map((d) => {
            const s = STATUS[d.status]
            const quiet = d.status === 'upcoming' || d.status === 'not_employed'
            return (
              <button key={d.date} type="button" onClick={() => onOpen(d)} disabled={d.status === 'not_employed'}
                aria-label={`${dayLabel(d.date)}: ${s.label || 'no record'}`}
                className={cx('flex min-h-[92px] flex-col items-start gap-1 rounded-xl p-2.5 text-left transition-shadow',
                  quiet ? 'bg-surface-2/40 text-ink-3' : CELL[s.tone],
                  d.status !== 'not_employed' && 'hover:shadow-card focus-visible:shadow-card',
                  d.date === today && 'ring-2 ring-brand')}>
                <span className="flex w-full items-center justify-between">
                  <span className="tabular text-[13px] font-bold">{Number(d.date.slice(8))}</span>
                  {(d.late || d.has_pending_request || d.is_corrected) && (
                    <span className="flex gap-1">
                      {d.late && <span title="Late" className="size-1.5 rounded-full bg-attention" />}
                      {d.has_pending_request && <span title="Request waiting" className="size-1.5 rounded-full bg-brand" />}
                    </span>
                  )}
                </span>
                {!quiet && s.label && (
                  <span className="flex items-center gap-1.5 text-[12px] font-semibold leading-tight">
                    <span className={cx('size-1.5 shrink-0 rounded-full', DOT[s.tone])} />
                    <span className="line-clamp-2">{dayText(d)}</span>
                  </span>
                )}
                {d.check_in && (
                  <span className="tabular text-[11.5px] text-ink-2">{d.check_in}{d.check_out ? `–${d.check_out}` : ''}</span>
                )}
                {d.remote && !d.check_in && <span className="text-[11.5px] text-ink-2">{KIND[d.remote]}</span>}
              </button>
            )
          })}
        </div>
      </div>

      {/* Phone: a list, latest first */}
      <ul className="flex flex-col gap-2 sm:hidden">
        {[...data.days].reverse().filter((d) => d.status !== 'upcoming' && d.status !== 'not_employed' && d.date <= today).map((d) => (
          <li key={d.date}>
            <button type="button" onClick={() => onOpen(d)}
              className={cx('flex w-full items-center gap-3 rounded-xl px-3.5 py-3 text-left', CELL[STATUS[d.status].tone], d.date === today && 'ring-2 ring-brand')}>
              <span className="w-11 shrink-0 text-center">
                <span className="block text-[11px] font-semibold text-ink-3 uppercase">{WEEKDAYS[(new Date(`${d.date}T00:00:00`).getDay() + 6) % 7]}</span>
                <span className="tabular block text-[17px] font-bold">{Number(d.date.slice(8))}</span>
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-[14px] font-semibold">{dayText(d)}</span>
                <span className="tabular block text-[12.5px] text-ink-2">
                  {d.check_in ? `${d.check_in}${d.check_out ? ` – ${d.check_out}` : ''}` : d.remote ? KIND[d.remote] : ''}
                  {d.late_covered ? ' · Late, covered' : d.late ? ' · Late' : ''}
                  {d.overtime_minutes > 0 ? ` · +${hours(d.overtime_minutes)} OT` : ''}
                </span>
              </span>
              <ChevronRight aria-hidden className="size-4 text-ink-3" />
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

/* ---------------------------------------------------------------- one day */

function Row({ icon: Icon, label, children }: { icon: typeof Wifi; label: string; children: React.ReactNode }) {
  return (
    <div className="flex gap-3 py-3">
      <Icon aria-hidden className="mt-0.5 size-[18px] shrink-0 text-ink-3" />
      <div className="min-w-0">
        <p className="text-[13px] font-medium text-ink-3">{label}</p>
        <div className="font-medium break-words">{children}</div>
      </div>
    </div>
  )
}

export function DayDrawer({ day, onClose, onRequest, onEdit }: {
  day: AttendanceDay | null; onClose: () => void; onRequest?: (d: AttendanceDay) => void; onEdit?: (d: AttendanceDay) => void
}) {
  if (!day) return null
  const past = day.date <= localDate()
  return (
    <Drawer open onClose={onClose} title={dayLabel(day.date)}
      description={<span className="flex flex-wrap items-center gap-2"><StatusBadge day={day} /><Flags day={day} /></span>}
      footer={(onRequest || onEdit) && past ? (
        <>
          {onEdit && <Button variant="secondary" onClick={() => onEdit(day)}><Pencil aria-hidden className="size-4" /> Correct this day</Button>}
          {onRequest && !day.has_pending_request && <Button onClick={() => onRequest(day)}>Request a correction</Button>}
        </>
      ) : undefined}>
      <div className="divide-y divide-line">
        {day.shift ? (
          <Row icon={CalendarClock} label="Shift">
            {day.shift.name}, {day.shift.start}–{day.shift.end}
            <span className="block text-[13px] font-normal text-ink-3">
              Full day: {hours(day.shift.full_day_minutes)} in the office. Half day: {hours(day.shift.half_day_minutes)}. Late after {day.shift.grace_minutes} minutes.
            </span>
          </Row>
        ) : (
          <Row icon={CalendarClock} label="Shift">{day.day_type === 'holiday' ? `Holiday: ${day.holiday_name}` : 'Weekly off'}</Row>
        )}
        <Row icon={day.remote === 'work_from_home' ? Home : day.remote === 'on_duty' ? Plane : Wifi} label="Check-in">
          {day.check_in ? <>{day.check_in} <span className="text-ink-3">· {day.check_in_network ?? 'Unknown network'}</span></> : <span className="text-ink-3">None</span>}
        </Row>
        <Row icon={MapPin} label="Check-out">
          {day.check_out ? <>{day.check_out} <span className="text-ink-3">· {day.check_out_network ?? 'Unknown network'}</span></> : <span className="text-ink-3">None</span>}
        </Row>
        <Row icon={Briefcase} label={day.status === 'working' ? 'So far' : 'Time in office'}>{hours(day.worked_minutes)}</Row>
        {day.overtime_minutes > 0 && <Row icon={CalendarClock} label="Overtime">{hours(day.overtime_minutes)}</Row>}
        {day.note && <Row icon={Pencil} label="Note">{day.note}</Row>}
      </div>
      {day.has_pending_request && <div className="mt-4"><Banner kind="info">A request for this day is waiting for approval.</Banner></div>}
      {day.status === 'missing_checkout' && onRequest && (
        <div className="mt-4"><Banner kind="attention">There’s no check-out for this day. Request a correction with the time you left.</Banner></div>
      )}
    </Drawer>
  )
}

/* ---------------------------------------------------------------- asking for a correction or a remote day */

const selectCls = 'h-11 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'
const areaCls = 'min-h-24 w-full rounded-[10px] border border-line-2 bg-surface px-3.5 py-2.5 text-[14.5px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'

export function RequestDialog({ initial, onClose }: { initial: { kind: RequestKind; date?: string; day?: AttendanceDay }; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const rulesQ = useQuery({ queryKey: ['attendance', 'my-rules'], queryFn: attApi.myRules })
  const allowWfh = rulesQ.data?.allow_wfh_requests ?? false
  const [pickedKind, setKind] = useState<RequestKind>(initial.kind)
  const kind: RequestKind = pickedKind === 'work_from_home' && !allowWfh ? 'on_duty' : pickedKind
  const [start, setStart] = useState(initial.date ?? localDate())
  const [ci, setCi] = useState(initial.day?.check_in ?? '')
  const [co, setCo] = useState(initial.day?.check_out ?? '')
  const [reason, setReason] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: async () => {
      const req = await attApi.createRequest({
        kind, start_date: start, end_date: start, reason: reason.trim(),
        check_in_time: kind === 'correction' ? ci || null : null, check_out_time: kind === 'correction' ? co || null : null,
      })
      if (file) await attApi.uploadDocument(req.id, file)
      return req
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['attendance'] })
      toast('good', 'Request sent for approval.')
      onClose()
    },
    onError: (e) => setError(errText(e)),
  })
  const submit = () => {
    if (reason.trim().length < 3) return setError('Add a short reason.')
    if (kind === 'correction' && !ci && !co) return setError('Give the check-in time, the check-out time, or both.')
    setError(null)
    m.mutate()
  }
  return (
    <Dialog open onClose={onClose} title="New attendance request"
      description="HR approves it.">
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); submit() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <div className="flex flex-col gap-1.5">
          <label htmlFor="req-kind" className="text-[13.5px] font-semibold">What do you need?</label>
          <select id="req-kind" value={kind} onChange={(e) => setKind(e.target.value as RequestKind)} className={selectCls}>
            <option value="correction">Fix my check-in or check-out</option>
            {allowWfh && <option value="work_from_home">Work from home</option>}
            <option value="on_duty">Client site (travel, off-site)</option>
          </select>
        </div>
        {kind === 'correction' ? (
          <>
            <TextField label="Date" type="date" value={start} max={localDate()} onChange={(e) => setStart(e.target.value)} />
            <div className="grid grid-cols-2 gap-4">
              <TextField label="Check-in time" type="time" value={ci} onChange={(e) => setCi(e.target.value)} />
              <TextField label="Check-out time" type="time" value={co} onChange={(e) => setCo(e.target.value)} />
            </div>
          </>
        ) : (
          <>
            <TextField label="Date" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
            <p className="-mt-1 text-[13px] text-ink-3">
              {kind === 'work_from_home'
                ? 'One date per request. Once approved, that day counts as present.'
                : 'One date per request. Once approved, that day counts as present (check-in still requires the office network).'}
            </p>
          </>
        )}
        <div className="flex flex-col gap-1.5">
          <label htmlFor="req-reason" className="text-[13.5px] font-semibold">Reason</label>
          <textarea id="req-reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} className={areaCls}
            placeholder={kind === 'correction' ? 'e.g. Office internet was down when I arrived' : 'e.g. Client visit in Gachibowli'} />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="req-file" className="text-[13.5px] font-semibold">Supporting document <span className="font-normal text-ink-3">(optional)</span></label>
          <input id="req-file" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="block w-full text-[13.5px] text-ink-2 file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-surface-2 file:px-3 file:py-1.5 file:text-[13px] file:font-semibold file:text-ink hover:file:bg-line" />
          <p className="text-[12.5px] text-ink-3">PDF, JPG or PNG, up to 10 MB.</p>
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>Send request</Button>
        </div>
      </form>
    </Dialog>
  )
}

export function requestWhen(r: AttendanceRequest) {
  const dates = r.start_date === r.end_date ? formatDate(r.start_date) : `${formatDate(r.start_date)} – ${formatDate(r.end_date)}`
  const times = r.kind === 'correction' ? ` · ${r.check_in_time ?? '—'} to ${r.check_out_time ?? '—'}` : ''
  return dates + times
}

/** Requests the viewer can approve or reject. */
export function ReviewList({ items, emptyText }: { items: AttendanceRequest[]; emptyText: string }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [rejecting, setRejecting] = useState<AttendanceRequest | null>(null)
  const [viewing, setViewing] = useState<ViewedFile | null>(null)
  const [note, setNote] = useState('')
  const done = async (msg: string) => { await qc.invalidateQueries({ queryKey: ['attendance'] }); toast('good', msg) }
  const ok = useMutation({ mutationFn: (r: AttendanceRequest) => attApi.approve(r.id, null), onSuccess: () => done('Approved.'), onError: (e) => toast('bad', errText(e)) })
  const no = useMutation({
    mutationFn: () => attApi.reject(rejecting!.id, note.trim()),
    onSuccess: async () => { setRejecting(null); setNote(''); await done('Rejected.') },
    onError: (e) => toast('bad', errText(e)),
  })
  if (!items.length) return <p className="px-1 py-6 text-center text-[14px] text-ink-3">{emptyText}</p>
  return (
    <>
      <ul className="flex flex-col gap-3">
        {items.map((r) => (
          <li key={r.id} className="rounded-xl border border-line p-4">
            <div className="flex flex-wrap items-start gap-3">
              <div className="min-w-[min(100%,15rem)] flex-1">
                <p className="flex flex-wrap items-center gap-2 font-semibold">
                  {r.employee.full_name} <span className="tabular text-[13px] font-normal text-ink-3">{r.employee.employee_id}</span>
                  <Tag>{KIND[r.kind]}</Tag>
                  {r.status !== 'pending' && <StatusPill tone={REQ_STATUS[r.status].tone}>{REQ_STATUS[r.status].label}</StatusPill>}
                </p>
                <p className="tabular mt-0.5 text-[13.5px] font-medium text-ink-2">{requestWhen(r)}</p>
                <p className="mt-1 text-[14px]">“{r.reason}”</p>
                {r.document_name && (
                  <button type="button" onClick={() => setViewing({ title: r.document_name!, path: attApi.documentPath(r.id), filename: r.document_name! })}
                    className="mt-1.5 inline-flex items-center gap-1.5 text-[13px] font-semibold text-brand hover:underline">
                    <FileText aria-hidden className="size-3.5" /> {r.document_name}
                  </button>
                )}
                <p className="mt-1 text-[12.5px] text-ink-3">
                  Asked {timeAgo(r.created_at)}
                  {r.manager_name && ` · Approved by manager ${r.manager_name}${r.manager_note ? `: “${r.manager_note}”` : ''}`}
                  {r.reviewed_by && ` · ${REQ_STATUS[r.status].label} by ${r.reviewed_by}`}{r.review_note && `: ${r.review_note}`}
                </p>
              </div>
              {r.can_review && (
                <div className="flex gap-2">
                  <Button variant="secondary" size="sm" onClick={() => setRejecting(r)}>Reject</Button>
                  <Button size="sm" busy={ok.isPending && ok.variables?.id === r.id} onClick={() => ok.mutate(r)}>Approve</Button>
                </div>
              )}
            </div>
          </li>
        ))}
      </ul>
      <FileViewer file={viewing} onClose={() => setViewing(null)} />
      <Dialog open={!!rejecting} onClose={() => setRejecting(null)} title="Reject this request?"
        description={rejecting ? `${rejecting.employee.full_name} will see your reason.` : undefined}>
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (note.trim().length >= 3) no.mutate() }}>
          <TextField label="Reason" value={note} onChange={(e) => setNote(e.target.value)} autoFocus placeholder="e.g. You were on leave that day" />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRejecting(null)}>Cancel</Button>
            <Button type="submit" variant="danger" busy={no.isPending} disabled={note.trim().length < 3}>Reject</Button>
          </div>
        </form>
      </Dialog>
    </>
  )
}
