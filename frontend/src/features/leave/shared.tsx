import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarX2, FileUp, Paperclip, Scale, Users } from 'lucide-react'

import * as leaveApi from '@/api/leave'
import { ApiError, downloadFile } from '@/api/client'
import type { CalendarRow, HalfDay, LeaveBalance, LeaveRequest, LeaveStatus, LedgerLine, ReviewContext } from '@/api/types'
import { Avatar, Banner, Button, Dialog, Drawer, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { cx } from '@/lib/cx'
import { timeAgo } from '@/lib/format'
import { formatDate } from '@/lib/labels'

type Tone = 'good' | 'attention' | 'bad' | 'neutral' | 'brand'

export const LEAVE_STATUS: Record<LeaveStatus, { label: string; tone: Tone }> = {
  pending: { label: 'Waiting', tone: 'attention' },
  manager_approved: { label: 'Waiting for HR', tone: 'brand' },
  approved: { label: 'Approved', tone: 'good' },
  rejected: { label: 'Rejected', tone: 'bad' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
}

export function num(v: string | number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  const n = Number(v)
  return Number.isInteger(n) ? String(n) : String(Number(n.toFixed(2)))
}
export const days = (v: string | number) => `${num(v)} ${Number(v) === 1 ? 'day' : 'days'}`

export function errText(e: unknown, fallback = 'That didn’t work.') {
  if (!(e instanceof ApiError)) return fallback
  const first = Object.values(e.details ?? {})[0]
  return first && !e.message.includes(first) ? `${e.message} ${first}` : e.message
}

export const localDate = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

export function when(r: { start_date: string; end_date: string; half_day: HalfDay | null }) {
  if (r.start_date === r.end_date) {
    return formatDate(r.start_date) + (r.half_day ? (r.half_day === 'first' ? ', morning' : ', afternoon') : '')
  }
  return `${formatDate(r.start_date)} – ${formatDate(r.end_date)}`
}

export function TypeDot({ color, className }: { color: string; className?: string }) {
  return <span aria-hidden className={cx('inline-block size-2.5 shrink-0 rounded-full', className)} style={{ background: color }} />
}

/* ---------------------------------------------------------------- balances */

export function BalanceCards({ balances }: { balances: LeaveBalance[] }) {
  if (!balances.length) return null
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(210px,1fr))] gap-3">
      {balances.map((b) => {
        const t = b.leave_type
        const total = Number(b.year_total ?? 0) + Number(b.carried) + Number(b.adjusted)
        const used = Number(b.used)
        const pct = total > 0 ? Math.min(100, Math.round((used / total) * 100)) : 0
        return (
          <div key={t.id} className="rounded-2xl border border-line bg-surface p-4">
            <div className="flex items-center gap-2">
              <TypeDot color={t.color} />
              <span className="min-w-0 truncate text-[14px] font-semibold">{t.name}</span>
            </div>
            <p className="mt-2 flex items-baseline gap-1.5">
              <span className={cx('tabular text-[30px] leading-none font-bold', Number(b.available) < 0 && 'text-bad')}>{num(b.available)}</span>
              <span className="text-[13px] text-ink-3">available</span>
            </p>
            {total > 0 && (
              <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-surface-3" title={`${num(used)} used`}>
                <div className="h-full rounded-full" style={{ width: `${pct}%`, background: t.color }} />
              </div>
            )}
            <p className="mt-2 text-[12.5px] leading-snug text-ink-3">
              {num(b.used)} used
              {Number(b.booked) > 0 && <> · {num(b.booked)} waiting</>}
              {t.credit_method === 'none' ? ' · granted by HR' : b.year_total && (t.credit_method === 'monthly'
                ? <> · {num(Number(b.year_total) / 12)} a month</>
                : <> · {num(b.year_total)} a year</>)}
              {Number(b.carried) !== 0 && <> · {num(b.carried)} brought forward</>}
              {!t.is_paid && ' · unpaid'}
            </p>
          </div>
        )
      })}
    </div>
  )
}

/* ---------------------------------------------------------------- requests */

export function RequestList({ items, showPerson, emptyText, mine = false }: { items: LeaveRequest[]; showPerson?: boolean; emptyText: string; mine?: boolean }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [deciding, setDeciding] = useState<{ r: LeaveRequest; approve: boolean } | null>(null)
  const [cancelling, setCancelling] = useState<LeaveRequest | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const [attachFor, setAttachFor] = useState<string | null>(null)
  const done = async (msg: string) => { await qc.invalidateQueries({ queryKey: ['leave'] }); await qc.invalidateQueries({ queryKey: ['attendance'] }); toast('good', msg) }
  const upload = useMutation({
    mutationFn: ({ id, file }: { id: string; file: File }) => leaveApi.attach(id, file),
    onSuccess: () => done('Document added.'), onError: (e) => toast('bad', errText(e)),
  })
  const download = async (r: LeaveRequest) => {
    try { await downloadFile(leaveApi.documentPath(r.id), r.document_name ?? 'document') } catch { toast('bad', 'Couldn’t download the document.') }
  }
  if (!items.length) return <p className="px-1 py-6 text-center text-[14px] text-ink-3">{emptyText}</p>
  return (
    <>
      <ul className="flex flex-col gap-3">
        {items.map((r) => {
          const st = LEAVE_STATUS[r.status]
          return (
            <li key={r.id} className="rounded-xl border border-line p-4">
              <div className="flex flex-wrap items-start gap-3">
                {showPerson && <Avatar name={r.employee.full_name} seed={r.employee.employee_id} />}
                {/* Wide enough that on a phone the buttons drop below instead of squeezing the text. */}
                <div className="min-w-[min(100%,15rem)] flex-1">
                  <p className="flex flex-wrap items-center gap-2 font-semibold">
                    {showPerson && <>{r.employee.full_name} <span className="tabular text-[13px] font-normal text-ink-3">{r.employee.employee_id}</span></>}
                    <span className="inline-flex items-center gap-1.5"><TypeDot color={r.leave_type.color} />{r.leave_type.name}</span>
                    <StatusPill tone={st.tone}>{st.label}</StatusPill>
                    {r.exception_reason && <Tag>{r.exception_reason}</Tag>}
                  </p>
                  <p className="tabular mt-0.5 text-[14px] font-medium text-ink-2">
                    {when(r)} · {days(r.days)}
                    {Number(r.unpaid_days) > 0 && ` (${num(r.unpaid_days)} d Leave Without Pay)`}
                  </p>
                  <p className="mt-1 text-[14px]">“{r.reason}”</p>
                  <p className="mt-1 text-[12.5px] text-ink-3">
                    Applied {timeAgo(r.created_at)}
                    {r.manager_name && ` · Approved by manager ${r.manager_name}${r.manager_note ? `: “${r.manager_note}”` : ''}`}
                    {r.reviewed_by && ` · ${st.label === 'Cancelled' ? 'Approved' : st.label} by ${r.reviewed_by}`}
                    {r.review_note && `: ${r.review_note}`}
                    {r.cancelled_by && ` · ${r.original_end_date ? `Shortened from ${formatDate(r.original_end_date)}` : 'Cancelled'} by ${r.cancelled_by}`}
                    {r.cancel_note && `: ${r.cancel_note}`}
                  </p>
                  {r.review_context && <ReviewFacts ctx={r.review_context} />}
                  {(r.document_name || r.document_required) && (
                    <p className="mt-1.5 flex flex-wrap items-center gap-2 text-[13px]">
                      {r.document_name ? (
                        <button type="button" onClick={() => download(r)} className="inline-flex items-center gap-1.5 font-semibold text-brand hover:underline">
                          <Paperclip aria-hidden className="size-3.5" /> {r.document_name}
                        </button>
                      ) : <span className="font-semibold text-attention">A supporting document is needed before this can be approved.</span>}
                    </p>
                  )}
                </div>
                <div className="flex flex-wrap gap-2">
                  {r.can_attach && (
                    <Button variant="ghost" size="sm" busy={upload.isPending && attachFor === r.id}
                      onClick={() => { setAttachFor(r.id); fileRef.current?.click() }}>
                      <FileUp aria-hidden className="size-4" /> {r.document_name ? 'Replace document' : 'Add document'}
                    </Button>
                  )}
                  {r.can_cancel && <Button variant="ghost" size="sm" onClick={() => setCancelling(r)}>{r.cancel_needs_date ? 'Cancel remaining days' : 'Cancel'}</Button>}
                  {r.can_review && (
                    <>
                      <Button variant="secondary" size="sm" onClick={() => setDeciding({ r, approve: false })}>Reject</Button>
                      <Button size="sm" onClick={() => setDeciding({ r, approve: true })}>Approve</Button>
                    </>
                  )}
                </div>
              </div>
            </li>
          )
        })}
      </ul>
      <input ref={fileRef} type="file" accept="application/pdf,image/png,image/jpeg" className="hidden" aria-label="Choose a document"
        onChange={(e) => { const f = e.target.files?.[0]; if (f && attachFor) upload.mutate({ id: attachFor, file: f }); e.target.value = '' }} />
      {deciding && <DecideDialog {...deciding} onClose={() => setDeciding(null)} onDone={(m) => { setDeciding(null); done(m) }} />}
      {cancelling && <CancelDialog r={cancelling} mine={mine} onClose={() => setCancelling(null)} onDone={(m) => { setCancelling(null); done(m) }} />}
    </>
  )
}

const shortDay = (iso: string) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
const span = (o: { start_date: string; end_date: string; half_day: HalfDay | null }) =>
  o.start_date === o.end_date ? shortDay(o.start_date) + (o.half_day ? ' (half)' : '') : `${shortDay(o.start_date)} – ${shortDay(o.end_date)}`

/** What the approver should weigh up: the balance, who else is away, and the days that aren't counted. */
function ReviewFacts({ ctx }: { ctx: ReviewContext }) {
  const after = Number(ctx.available_after)
  const short = after < 0
  const shown = ctx.others_off.slice(0, 3)
  const more = ctx.others_off.length - shown.length
  const notCounted = [
    ctx.not_counted - ctx.holidays.length > 0 && `${ctx.not_counted - ctx.holidays.length} weekly off${ctx.not_counted - ctx.holidays.length === 1 ? '' : 's'}`,
    ...ctx.holidays.map((h) => `${h.name} (${shortDay(h.date)})`),
  ].filter(Boolean)
  return (
    <dl className="mt-3 grid gap-2 rounded-xl bg-surface-2 px-3.5 py-3 text-[13.5px]">
      <div className="flex gap-2.5">
        <dt className="shrink-0"><Scale aria-hidden className="mt-0.5 size-4 text-ink-3" /><span className="sr-only">Balance</span></dt>
        <dd className={cx(short && !ctx.allow_negative && 'font-semibold text-attention')}>
          <span className="tabular">{days(ctx.available_before)}</span> free now
          {' → '}<span className="tabular font-semibold">{days(ctx.available_after)}</span> left if approved
          {short && (ctx.allow_negative ? ' (this leave type can go below zero)' : '. Not enough balance.')}
        </dd>
      </div>
      <div className="flex gap-2.5">
        <dt className="shrink-0"><Users aria-hidden className="mt-0.5 size-4 text-ink-3" /><span className="sr-only">Also away</span></dt>
        <dd>
          {shown.length === 0 ? 'No one else is away on these days.' : (
            <>
              Also away:{' '}
              {shown.map((o, i) => (
                <span key={`${o.employee.id}-${o.start_date}`}>
                  {i > 0 && ', '}
                  <span className="font-semibold">{o.employee.full_name}</span>{' '}
                  <span className="text-ink-2">({span(o)}{o.status === 'pending' ? ', waiting' : ''})</span>
                </span>
              ))}
              {more > 0 && ` and ${more} more`}
            </>
          )}
        </dd>
      </div>
      {notCounted.length > 0 && (
        <div className="flex gap-2.5">
          <dt className="shrink-0"><CalendarX2 aria-hidden className="mt-0.5 size-4 text-ink-3" /><span className="sr-only">Not counted</span></dt>
          <dd>Not counted: {notCounted.join(', ')}</dd>
        </div>
      )}
    </dl>
  )
}

function DecideDialog({ r, approve, onClose, onDone }: { r: LeaveRequest; approve: boolean; onClose: () => void; onDone: (msg: string) => void }) {
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => (approve ? leaveApi.approve(r.id, note.trim() || null) : leaveApi.reject(r.id, note.trim())),
    onSuccess: () => onDone(approve ? 'Leave approved.' : 'Leave rejected.'),
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title={approve ? 'Approve this leave?' : 'Reject this leave?'}
      description={`${r.employee.full_name}: ${r.leave_type.name}, ${when(r)} (${days(r.days)}). They’ll get an email.`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (!approve && note.trim().length < 3) setError('Say why you’re rejecting it.'); else m.mutate() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <TextField label={approve ? 'Note (optional)' : 'Reason'} value={note} onChange={(e) => setNote(e.target.value)} autoFocus
          placeholder={approve ? 'e.g. Enjoy your break' : 'e.g. Release week; can you move it by a week?'} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant={approve ? 'primary' : 'danger'} busy={m.isPending}>{approve ? 'Approve' : 'Reject'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

function CancelDialog({ r, mine, onClose, onDone }: { r: LeaveRequest; mine: boolean; onClose: () => void; onDone: (msg: string) => void }) {
  const [note, setNote] = useState('')
  const [from, setFrom] = useState(localDate())
  const [error, setError] = useState<string | null>(null)
  const needsNote = !mine
  const m = useMutation({
    mutationFn: () => leaveApi.cancel(r.id, { note: note.trim() || null, from_date: r.cancel_needs_date ? from : null }),
    onSuccess: (x) => onDone(x.status === 'cancelled' ? 'Leave cancelled.' : 'Remaining days cancelled.'),
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title={r.cancel_needs_date ? 'Cancel the remaining days?' : 'Cancel this leave?'}
      description={`${r.leave_type.name}, ${when(r)}. ${r.status === 'approved' ? 'The days come back to the balance.' : ''}`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (needsNote && note.trim().length < 3) setError('Add a short reason.'); else m.mutate() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        {r.cancel_needs_date && (
          <TextField label="Back at work from" type="date" min={r.start_date} max={r.end_date} value={from} onChange={(e) => setFrom(e.target.value)}
            hint="Leave before this date stays. Choose the first day to cancel all of it." />
        )}
        <TextField label={needsNote ? 'Reason' : 'Reason (optional)'} value={note} onChange={(e) => setNote(e.target.value)} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Keep it</Button>
          <Button type="submit" variant="danger" busy={m.isPending}>Cancel leave</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- applying */

const selectCls = 'h-11 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'
const areaCls = 'min-h-24 w-full rounded-[10px] border border-line-2 bg-surface px-3.5 py-2.5 text-[14.5px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'

export function ApplyDrawer({ open, onClose, balances }: { open: boolean; onClose: () => void; balances: LeaveBalance[] }) {
  const qc = useQueryClient()
  const toast = useToast()
  const usable = balances.filter((b) => b.leave_type.is_active)
  const [typeId, setTypeId] = useState('')
  const [start, setStart] = useState(localDate())
  const [end, setEnd] = useState(localDate())
  const [half, setHalf] = useState<'' | HalfDay>('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const type = usable.find((b) => b.leave_type.id === typeId)?.leave_type
  const single = start === end
  const body: leaveApi.ApplyBody = { leave_type_id: typeId, start_date: start, end_date: end < start ? start : end, half_day: single && half ? half : null, reason: reason.trim() || 'preview' }
  const [debounced, setDebounced] = useState(body)
  useEffect(() => { const t = setTimeout(() => setDebounced(body), 250); return () => clearTimeout(t) }, [typeId, start, end, half]) // eslint-disable-line react-hooks/exhaustive-deps
  const pv = useQuery({ queryKey: ['leave', 'preview', debounced], queryFn: () => leaveApi.preview(debounced), enabled: open && !!debounced.leave_type_id })
  useEffect(() => { if (open && !typeId && usable[0]) setTypeId(usable[0].leave_type.id) }, [open]) // eslint-disable-line react-hooks/exhaustive-deps
  const reset = () => { setTypeId(''); setStart(localDate()); setEnd(localDate()); setHalf(''); setReason(''); setError(null) }
  const m = useMutation({
    mutationFn: () => leaveApi.apply({ ...body, reason: reason.trim() }),
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: ['leave'] })
      await qc.invalidateQueries({ queryKey: ['attendance'] })
      toast('good', r.document_required ? 'Leave requested. Add the supporting document from My leave.' : 'Leave requested. Your approver has been emailed.')
      reset(); onClose()
    },
    onError: (e) => setError(errText(e)),
  })
  const p = pv.data
  return (
    <Drawer open={open} onClose={() => { reset(); onClose() }} title="Apply for leave" description="HR approves it."
      footer={<><Button variant="secondary" onClick={() => { reset(); onClose() }}>Cancel</Button>
        <Button busy={m.isPending} onClick={() => { if (reason.trim().length < 3) setError('Add a short reason.'); else m.mutate() }}>Apply</Button></>}>
      <form className="flex flex-col gap-4" onSubmit={(e) => e.preventDefault()}>
        {error && <Banner kind="bad">{error}</Banner>}
        <div className="flex flex-col gap-1.5">
          <label htmlFor="lv-type" className="text-[13.5px] font-semibold">Leave type</label>
          <select id="lv-type" value={typeId} onChange={(e) => { setTypeId(e.target.value); setError(null) }} className={selectCls}>
            {usable.map((b) => <option key={b.leave_type.id} value={b.leave_type.id}>{b.leave_type.name} ({num(b.available)} available)</option>)}
          </select>
          {type?.description && <p className="text-[13px] text-ink-3">{type.description}</p>}
        </div>
        <div className="grid grid-cols-2 gap-4">
          <TextField label="From" type="date" value={start} onChange={(e) => { setStart(e.target.value); if (end < e.target.value) setEnd(e.target.value) }} />
          <TextField label="To" type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
        </div>
        {single && type?.allow_half_day && (
          <fieldset className="flex flex-col gap-1.5">
            <legend className="mb-1.5 text-[13.5px] font-semibold">Length</legend>
            <div className="flex flex-wrap gap-2">
              {([['', 'Full day'], ['first', 'Morning (first half)'], ['second', 'Afternoon (second half)']] as const).map(([v, l]) => (
                <label key={v} className={cx('cursor-pointer rounded-[10px] border px-3 py-2 text-[14px] font-medium', half === v ? 'border-brand bg-brand-soft text-brand-ink' : 'border-line-2')}>
                  <input type="radio" name="half" className="sr-only" checked={half === v} onChange={() => setHalf(v)} />{l}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <div className="rounded-xl bg-surface-2 px-4 py-3 text-[14px]" aria-live="polite">
          {!typeId ? 'Choose a leave type.' : pv.isFetching && !p ? 'Working out the days…' : p?.message ? <span className="font-medium text-bad">{p.message}</span> : p && (
            <>
              <p><span className="font-bold">{days(p.days)}</span> of leave{type && !type.count_non_working_days ? ', not counting weekly offs and holidays' : ''}.</p>
              {p.available !== null && (
                <p className={cx('text-[13.5px]', p.enough ? 'text-ink-2' : 'font-semibold text-attention')}>
                  {p.enough ? `${num(Number(p.available) - Number(p.days))} left after this.` : `Only ${num(p.available)} available — extra days go to HR as Leave Without Pay.`}
                </p>
              )}
              {p.document_required && <p className="text-[13.5px] font-semibold text-attention">Needs a supporting document; add it after applying.</p>}
            </>
          )}
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="lv-reason" className="text-[13.5px] font-semibold">Reason</label>
          <textarea id="lv-reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} className={areaCls} placeholder="e.g. Family function in Vijayawada" />
        </div>
      </form>
    </Drawer>
  )
}

/* ---------------------------------------------------------------- calendar (people × days) */

export function LeaveCalendar({ month, rows, onOpen }: { month: string; rows: CalendarRow[]; onOpen?: (employeeId: string) => void }) {
  const [y, m] = month.split('-').map(Number)
  const count = new Date(y, m, 0).getDate()
  const dates = Array.from({ length: count }, (_, i) => `${month}-${String(i + 1).padStart(2, '0')}`)
  const today = localDate()
  const typesSeen = new Map<string, { name: string; color: string }>()
  rows.forEach((r) => r.leaves.forEach((l) => typesSeen.set(l.type_name, { name: l.type_name, color: l.color })))
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full border-separate border-spacing-0 text-[12px]">
          <thead>
            <tr>
              <th scope="col" className="sticky left-0 z-10 min-w-[140px] bg-surface px-3 pb-2 text-left text-[12.5px] font-semibold text-ink-3">Person</th>
              {dates.map((d) => {
                const wd = new Date(`${d}T00:00:00`).getDay()
                return (
                  <th key={d} scope="col" className={cx('min-w-[26px] px-0.5 pb-2 text-center font-semibold', wd === 0 ? 'text-ink-3/60' : 'text-ink-3', d === today && 'text-brand')}>
                    <span className="block text-[10px] uppercase">{'SMTWTFS'[wd]}</span>{Number(d.slice(8))}
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.employee.id}>
                <th scope="row" className="sticky left-0 z-10 bg-surface px-3 py-1 text-left font-normal">
                  <button type="button" onClick={() => onOpen?.(r.employee.id)} disabled={!onOpen} className="flex items-center gap-2 text-left enabled:hover:underline">
                    <span className="truncate text-[13px] font-semibold">{r.employee.full_name}</span>
                  </button>
                </th>
                {dates.map((d) => {
                  const l = r.leaves.find((x) => x.start_date <= d && x.end_date >= d)
                  const wd = new Date(`${d}T00:00:00`).getDay()
                  return (
                    <td key={d} className={cx('h-8 border-t border-line px-0.5 py-1', wd === 0 && 'bg-surface-2/60')}>
                      {l && (
                        <span title={`${l.type_name}${l.half_day ? ' (half day)' : ''}${l.status === 'pending' ? ', waiting for approval' : ''}`}
                          className={cx('flex h-6 items-center justify-center rounded-md text-[10px] font-bold text-white', l.status === 'pending' && 'opacity-45')}
                          style={{ background: l.color, ...(l.half_day ? { width: '60%', margin: l.half_day === 'first' ? '0 auto 0 0' : '0 0 0 auto' } : {}) }}>
                          {l.half_day ? '½' : ''}
                        </span>
                      )}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12.5px] text-ink-2">
        {[...typesSeen.entries()].map(([code, t]) => <span key={code} className="inline-flex items-center gap-1.5"><TypeDot color={t.color} />{t.name}</span>)}
        <span className="inline-flex items-center gap-1.5"><span className="inline-block size-2.5 rounded-full bg-ink-3 opacity-45" />Faded: waiting for approval</span>
      </div>
    </div>
  )
}

/* ---------------------------------------------------------------- ledger */

const KIND: Record<LedgerLine['kind'], string> = {
  credit: 'Credit', carry_forward: 'Brought forward', lapse: 'Lapsed', adjustment: 'HR adjustment', leave: 'Leave booked', refund: 'Returned',
}

export function Ledger({ lines }: { lines: LedgerLine[] }) {
  if (!lines.length) return <p className="text-[14px] text-ink-3">No balance changes yet.</p>
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[560px] text-left text-[13.5px]">
        <thead>
          <tr className="text-[12.5px] text-ink-3">
            <th scope="col" className="pb-2 font-semibold">Date</th><th scope="col" className="pb-2 font-semibold">Type</th>
            <th scope="col" className="pb-2 font-semibold">What</th><th scope="col" className="pb-2 text-right font-semibold">Days</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((l) => (
            <tr key={l.id} className="border-t border-line">
              <td className="py-2 pr-3 whitespace-nowrap text-ink-2">{formatDate(l.created_at.slice(0, 10))}</td>
              <td className="py-2 pr-3">{l.leave_type}</td>
              <td className="py-2 pr-3">
                {l.kind === 'credit' ? (l.note ?? KIND.credit) : <>{KIND[l.kind]}{l.note && <span className="text-ink-3"> · {l.note}</span>}</>}
                {l.by && <span className="text-ink-3"> · {l.by}</span>}
              </td>
              <td className={cx('tabular py-2 text-right font-semibold', Number(l.days) < 0 ? 'text-bad' : 'text-good')}>{Number(l.days) > 0 ? '+' : ''}{num(l.days)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

