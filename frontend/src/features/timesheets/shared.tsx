import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, ChevronRight, Plus, Trash2 } from 'lucide-react'

import * as tsApi from '@/api/timesheets'
import { ApiError } from '@/api/client'
import type { Timesheet, TimesheetStatus, TsDay, TsMonth } from '@/api/types'
import { Avatar, Banner, Button, Dialog, Drawer, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { STATUS as ATT_STATUS } from '@/features/attendance/shared'
import { cx } from '@/lib/cx'
import { timeAgo } from '@/lib/format'

type Tone = 'good' | 'attention' | 'bad' | 'neutral' | 'brand'

export const TS_STATUS: Record<TimesheetStatus, { label: string; tone: Tone }> = {
  draft: { label: 'Draft', tone: 'neutral' },
  submitted: { label: 'Waiting for approval', tone: 'attention' },
  manager_approved: { label: 'Waiting for HR', tone: 'brand' },
  approved: { label: 'Approved', tone: 'good' },
  rejected: { label: 'Sent back', tone: 'bad' },
}

export function hm(min: number | null | undefined): string {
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

export const dayName = (d: string, opts: Intl.DateTimeFormatOptions = { weekday: 'short', day: 'numeric', month: 'short' }) =>
  new Date(`${d}T00:00:00`).toLocaleDateString('en-IN', opts)

function attendanceText(a: TsDay['attendance']) {
  if (a.minutes !== null) return `${hm(a.minutes)} in office`
  if (a.status === 'on_leave') return a.leave ?? 'On leave'
  if (a.remote) return a.remote === 'on_duty' ? 'On duty' : 'Work from home'
  if (a.status === 'holiday' || a.status === 'weekly_off') return ATT_STATUS[a.status].label
  if (a.status === 'working') return 'Checked in'
  if (a.status === 'missing_checkout') return 'No check-out'
  return 'No check-in'
}

/* ---------------------------------------------------------------- the month list */

export function MonthList({ data, onOpen }: { data: TsMonth; onOpen: (d: string) => void }) {
  return (
    <div className="flex flex-col gap-4">
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {([['Hours sent', hm(data.logged_minutes)], ['Approved', hm(data.approved_minutes)], ['Days not sent', data.missing_days], ['Flagged days', data.flagged_days]] as const).map(([l, v]) => (
          <div key={l} className="rounded-xl bg-surface-2 px-4 py-3">
            <dt className="text-[12.5px] font-medium text-ink-2">{l}</dt>
            <dd className={cx('tabular mt-0.5 text-[22px] leading-tight font-bold', typeof v === 'number' && v > 0 && 'text-attention')}>{v}</dd>
          </div>
        ))}
      </dl>
      {!data.days.length ? <p className="text-[14px] text-ink-3">Nothing for this month yet.</p> : (
        <ul className="divide-y divide-line rounded-xl border border-line">
          {data.days.map((d) => {
            const off = d.day_type !== 'working' && !d.status
            return (
              <li key={d.date}>
                <button type="button" onClick={() => onOpen(d.date)} className={cx('flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-2/60', off && 'text-ink-3')}>
                  <span className="w-24 shrink-0 text-[14px] font-semibold">{dayName(d.date)}</span>
                  <span className="hidden w-36 shrink-0 text-[13px] text-ink-2 sm:block">{attendanceText(d.attendance)}</span>
                  <span className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
                    {d.status ? <StatusPill tone={TS_STATUS[d.status].tone}>{TS_STATUS[d.status].label}</StatusPill>
                      : d.missing ? <StatusPill tone="attention">Not filled in</StatusPill> : null}
                    {d.status && d.missing && <Tag>Not sent</Tag>}
                    {d.flag && <span className="inline-flex items-center gap-1 text-[12.5px] font-semibold text-attention" title={d.flag.message}><AlertTriangle aria-hidden className="size-3.5" />Doesn’t match attendance</span>}
                  </span>
                  <span className="tabular w-16 shrink-0 text-right text-[14px] font-semibold">{d.total_minutes ? hm(d.total_minutes) : ''}</span>
                  <ChevronRight aria-hidden className="size-4 shrink-0 text-ink-3" />
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

/* ---------------------------------------------------------------- one day */

type Row = { key: number; project_id: string; category_id: string; hours: string; description: string }
let rowKey = 0
const toHours = (min: number) => String(Number((min / 60).toFixed(2)))

const selectCls = 'h-10 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-2.5 text-[14px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'
const inputCls = 'h-10 w-full rounded-[10px] border border-line-2 bg-surface px-3 text-[14px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'

/** The day editor for the employee, or the read-only view (with review actions) for HR. */
export function DayDrawer({ day, employeeId, onClose }: { day: string | null; employeeId?: string; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const mine = !employeeId
  const q = useQuery({
    queryKey: ['timesheets', 'day', employeeId ?? 'me', day],
    queryFn: () => (mine ? tsApi.myDay(day!) : tsApi.employeeDay(employeeId!, day!)), enabled: !!day,
  })
  const opts = useQuery({ queryKey: ['timesheets', 'options'], queryFn: tsApi.options, enabled: mine && !!day })
  const t = q.data
  const [rows, setRows] = useState<Row[]>([])
  const [error, setError] = useState<string | null>(null)
  const [dirty, setDirty] = useState(false)
  useEffect(() => {
    if (!t) return
    setRows(t.entries.length ? t.entries.map((e) => ({ key: ++rowKey, project_id: e.project?.id ?? '', category_id: e.category.id, hours: toHours(e.minutes), description: e.description }))
      : t.can_edit ? [{ key: ++rowKey, project_id: '', category_id: '', hours: '', description: '' }] : [])
    setDirty(false)
    setError(null)
  }, [t])
  const set = (k: number, patch: Partial<Row>) => { setRows((r) => r.map((x) => (x.key === k ? { ...x, ...patch } : x))); setDirty(true) }
  const total = rows.reduce((s, r) => s + Math.round((Number(r.hours) || 0) * 4) * 15, 0)
  const refresh = async (x: Timesheet) => { qc.setQueryData(['timesheets', 'day', employeeId ?? 'me', day], x); await qc.invalidateQueries({ queryKey: ['timesheets'] }) }
  const body = () => rows.filter((r) => r.category_id || r.hours || r.description).map((r) => ({
    project_id: r.project_id || null, category_id: r.category_id, minutes: Math.round((Number(r.hours) || 0) * 4) * 15, description: r.description.trim(),
  }))
  const check = () => {
    const b = body()
    const bad = b.findIndex((e) => !e.category_id || e.minutes <= 0 || e.description.length < 2)
    if (bad >= 0) { setError(`Row ${bad + 1}: choose a category, enter the hours and say what you did.`); return null }
    if (total > 24 * 60 || b.some((e) => e.minutes > 24 * 60)) {
      setError("A day can't have more than 24 hours.")
      return null
    }
    return b
  }
  const saveM = useMutation({
    mutationFn: async (andSubmit: boolean) => {
      const b = check()
      if (!b) throw new Error('invalid')
      let x = await tsApi.save(day!, b)
      if (andSubmit) x = await tsApi.submit(day!)
      return { x, andSubmit }
    },
    onSuccess: async ({ x, andSubmit }) => { await refresh(x); toast('good', andSubmit ? 'Sent for approval.' : 'Saved as a draft.'); if (andSubmit) onClose() },
    onError: (e) => { if ((e as Error).message !== 'invalid') setError(errText(e)) },
  })
  const recallM = useMutation({ mutationFn: () => tsApi.recall(day!), onSuccess: async (x) => { await refresh(x); toast('good', 'Recalled. You can edit it now.') }, onError: (e) => setError(errText(e)) })
  const [deciding, setDeciding] = useState<'approve' | 'reject' | 'reopen' | null>(null)
  const diff = t && t.attendance.minutes !== null ? total - t.attendance.minutes : null

  return (
    <Drawer open={!!day} onClose={onClose} title={day ? dayName(day, { weekday: 'long', day: 'numeric', month: 'long' }) : ''}
      description={t && (
        <span className="flex flex-wrap items-center gap-2">
          {!mine && <span className="font-semibold text-ink">{t.employee.full_name}</span>}
          {t.status ? <StatusPill tone={TS_STATUS[t.status].tone}>{TS_STATUS[t.status].label}</StatusPill> : <span>Not started</span>}
          <span>{attendanceText(t.attendance)}</span>
        </span>
      )}
      footer={t && (
        <>
          {t.can_recall && <Button variant="secondary" busy={recallM.isPending} onClick={() => recallM.mutate()}>Recall to edit</Button>}
          {t.can_edit && <Button variant="secondary" busy={saveM.isPending && saveM.variables === false} onClick={() => saveM.mutate(false)}>Save draft</Button>}
          {t.can_edit && <Button busy={saveM.isPending && saveM.variables === true} disabled={!rows.some((r) => r.category_id)} onClick={() => saveM.mutate(true)}>{t.times_submitted ? 'Send again' : 'Send for approval'}</Button>}
          {t.can_reopen && <Button variant="secondary" onClick={() => setDeciding('reopen')}>Reopen</Button>}
          {t.can_review && <><Button variant="secondary" onClick={() => setDeciding('reject')}>Send back</Button><Button onClick={() => setDeciding('approve')}>Approve</Button></>}
        </>
      )}>
      {q.isPending ? <Skeleton className="h-60" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner> : t && (
        <div className="flex flex-col gap-4">
          {error && <Banner kind="bad">{error}</Banner>}
          {t.review_note && t.status !== 'approved' && <Banner kind={t.status === 'rejected' ? 'attention' : 'info'} title={t.status === 'rejected' ? `Sent back by ${t.reviewed_by}` : undefined}>{t.review_note}</Banner>}
          {mine && !t.can_edit && !t.status && <Banner kind="info">This day can’t be filled in: it’s in the future, more than 30 days ago, or outside your employment dates.</Banner>}
          {mine && t.can_edit && opts.data && !opts.data.categories.length && <Banner kind="attention">HR hasn’t set up any task categories yet, so timesheets can’t be filled in.</Banner>}

          {t.can_edit ? (
            <div className="flex flex-col gap-3">
              {rows.map((r, i) => (
                <div key={r.key} className="rounded-xl border border-line p-3">
                  <div className="grid grid-cols-[minmax(0,1fr)_78px_36px] gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_78px_36px]">
                    <label className="sr-only" htmlFor={`p-${r.key}`}>Project, row {i + 1}</label>
                    <select id={`p-${r.key}`} value={r.project_id} onChange={(e) => set(r.key, { project_id: e.target.value })} className={cx(selectCls, 'col-span-3 sm:col-span-1')}>
                      <option value="">No project</option>
                      {opts.data?.projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                    </select>
                    <label className="sr-only" htmlFor={`c-${r.key}`}>Category, row {i + 1}</label>
                    <select id={`c-${r.key}`} value={r.category_id} onChange={(e) => set(r.key, { category_id: e.target.value })} className={selectCls}>
                      <option value="">Category</option>
                      {opts.data?.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                    <label className="sr-only" htmlFor={`h-${r.key}`}>Hours, row {i + 1}</label>
                    <input id={`h-${r.key}`} type="number" min={0.25} step={0.25} max={24} placeholder="Hours" value={r.hours}
                      onChange={(e) => set(r.key, { hours: e.target.value })} className={cx(inputCls, 'tabular px-2')} />
                    <Button variant="ghost" size="icon" aria-label={`Remove row ${i + 1}`} onClick={() => { setRows((x) => x.filter((y) => y.key !== r.key)); setDirty(true) }}>
                      <Trash2 aria-hidden className="size-4" />
                    </Button>
                  </div>
                  <label className="sr-only" htmlFor={`d-${r.key}`}>What you did, row {i + 1}</label>
                  <input id={`d-${r.key}`} value={r.description} maxLength={1000} placeholder="What did you work on?"
                    onChange={(e) => set(r.key, { description: e.target.value })} className={cx(inputCls, 'mt-2')} />
                </div>
              ))}
              <Button variant="ghost" className="self-start" onClick={() => { setRows((x) => [...x, { key: ++rowKey, project_id: '', category_id: '', hours: '', description: '' }]); setDirty(true) }}>
                <Plus aria-hidden className="size-4" /> Add a row
              </Button>
            </div>
          ) : t.entries.length ? (
            <ul className="flex flex-col gap-2">
              {t.entries.map((e) => (
                <li key={e.id} className="flex items-start gap-3 rounded-xl border border-line px-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold">{e.project?.name ?? 'No project'} <span className="font-normal text-ink-3">· {e.category.name}</span></p>
                    <p className="text-[14px] text-ink-2">{e.description}</p>
                  </div>
                  <span className="tabular font-semibold">{hm(e.minutes)}</span>
                </li>
              ))}
            </ul>
          ) : <p className="text-[14px] text-ink-3">Nothing logged.</p>}

          <div className={cx('rounded-xl px-4 py-3 text-[14px]', t.flag && !dirty ? 'bg-attention-soft/70' : 'bg-surface-2')} aria-live="polite">
            <p><span className="font-bold">{hm(t.can_edit ? total : t.total_minutes)}</span> logged
              {t.attendance.minutes !== null && <> · {hm(t.attendance.minutes)} in the office</>}
              {t.can_edit && diff !== null && diff !== 0 && <span className="text-ink-3"> ({diff > 0 ? '+' : '−'}{hm(Math.abs(diff))})</span>}
            </p>
            {t.flag && !dirty && <p className="mt-0.5 flex items-center gap-1.5 text-[13.5px] font-semibold text-attention"><AlertTriangle aria-hidden className="size-4" />{t.flag.message}</p>}
            {t.can_edit && <p className="mt-0.5 text-[12.5px] text-ink-3">The hours don’t have to match attendance exactly; big differences are flagged for HR.</p>}
          </div>

          {!!t.history.length && (
            <div>
              <h3 className="mb-1.5 text-[13.5px] font-bold">History</h3>
              <ul className="flex flex-col gap-1 text-[13px] text-ink-2">
                {t.history.map((h, i) => <li key={i}>{h.action}{h.by && ` by ${h.by}`}, {timeAgo(h.at)}{h.note && <span className="text-ink-3">: {h.note}</span>}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}
      {deciding && t?.id && <DecideDialog t={t} mode={deciding} onClose={() => setDeciding(null)} onDone={async (x, msg) => { setDeciding(null); await refresh(x); toast('good', msg) }} />}
    </Drawer>
  )
}

function DecideDialog({ t, mode, onClose, onDone }: { t: Timesheet; mode: 'approve' | 'reject' | 'reopen'; onClose: () => void; onDone: (x: Timesheet, msg: string) => void }) {
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const needs = mode !== 'approve'
  const m = useMutation({
    mutationFn: () => mode === 'approve' ? tsApi.approve(t.id!, note.trim() || null) : mode === 'reject' ? tsApi.reject(t.id!, note.trim()) : tsApi.reopen(t.id!, note.trim()),
    onSuccess: (x) => onDone(x, mode === 'approve' ? 'Approved.' : mode === 'reject' ? 'Sent back.' : 'Reopened. They can edit it again.'),
    onError: (e) => setError(errText(e)),
  })
  const title = { approve: 'Approve this day?', reject: 'Send this day back?', reopen: 'Reopen this approved day?' }[mode]
  return (
    <Dialog open onClose={onClose} title={title} description={`${t.employee.full_name}, ${dayName(t.work_date, { weekday: 'long', day: 'numeric', month: 'long' })}: ${hm(t.total_minutes)}.`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (needs && note.trim().length < 3) setError('Add a short comment.'); else m.mutate() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <TextField label={needs ? (mode === 'reject' ? 'What needs fixing' : 'Reason') : 'Comment (optional)'} value={note} onChange={(e) => setNote(e.target.value)} autoFocus />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant={mode === 'approve' ? 'primary' : 'danger'} busy={m.isPending}>{mode === 'approve' ? 'Approve' : mode === 'reject' ? 'Send back' : 'Reopen'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- review queue, grouped by person */

export function ReviewQueue({ items, onOpen }: { items: Timesheet[]; onOpen: (t: Timesheet) => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const bulk = useMutation({
    mutationFn: (ids: string[]) => tsApi.approveMany(ids),
    onSuccess: async (r) => { setPicked(new Set()); await qc.invalidateQueries({ queryKey: ['timesheets'] }); toast('good', `${r.approved} ${r.approved === 1 ? 'day' : 'days'} approved.${r.skipped ? ` ${r.skipped} skipped.` : ''}`) },
    onError: (e) => toast('bad', errText(e)),
  })
  const groups = new Map<string, Timesheet[]>()
  items.forEach((t) => groups.set(t.employee.id, [...(groups.get(t.employee.id) ?? []), t]))
  const reviewable = items.filter((t) => t.can_review)
  const toggle = (id: string) => setPicked((p) => { const n = new Set(p); if (n.has(id)) n.delete(id); else n.add(id); return n })
  if (!items.length) return <p className="py-6 text-center text-[14px] text-ink-3">Nothing here.</p>
  return (
    <div className="flex flex-col gap-4">
      {reviewable.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl bg-surface-2 px-4 py-2.5">
          <label className="flex cursor-pointer items-center gap-2 text-[14px] font-semibold">
            <input type="checkbox" className="size-[18px] accent-[var(--brand)]" checked={picked.size === reviewable.length}
              onChange={(e) => setPicked(e.target.checked ? new Set(reviewable.map((t) => t.id!)) : new Set())} />
            Select all
          </label>
          <span className="text-[13.5px] text-ink-3">{picked.size} selected</span>
          <Button size="sm" className="ml-auto" disabled={!picked.size} busy={bulk.isPending} onClick={() => bulk.mutate([...picked])}>Approve selected</Button>
        </div>
      )}
      {[...groups.values()].map((list) => {
        const e = list[0].employee
        return (
          <div key={e.id} className="rounded-xl border border-line">
            <div className="flex items-center gap-3 border-b border-line px-4 py-3">
              <Avatar name={e.full_name} seed={e.employee_id} />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{e.full_name}</p>
                <p className="tabular text-[12.5px] text-ink-3">{e.employee_id} · {list.length} {list.length === 1 ? 'day' : 'days'} · {hm(list.reduce((s, t) => s + t.total_minutes, 0))}</p>
              </div>
            </div>
            <ul className="divide-y divide-line">
              {list.map((t) => (
                <li key={t.id} className="flex items-center gap-3 px-4 py-2.5">
                  {t.can_review && <input type="checkbox" aria-label={`Select ${dayName(t.work_date)}`} className="size-[18px] accent-[var(--brand)]" checked={picked.has(t.id!)} onChange={() => toggle(t.id!)} />}
                  <button type="button" onClick={() => onOpen(t)} className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1 text-left hover:underline">
                    <span className="w-24 text-[14px] font-semibold">{dayName(t.work_date)}</span>
                    <span className="tabular w-14 text-[14px] font-semibold">{hm(t.total_minutes)}</span>
                    <span className="min-w-0 flex-1 truncate text-[13.5px] text-ink-2">{t.entries.map((x) => x.project?.name ?? x.category.name).filter((v, i, a) => a.indexOf(v) === i).join(', ')}</span>
                  </button>
                  {t.status !== 'submitted' && t.status && <StatusPill tone={TS_STATUS[t.status].tone}>{TS_STATUS[t.status].label}</StatusPill>}
                  {t.flag && <span title={t.flag.message} className="inline-flex items-center gap-1 text-[12.5px] font-semibold text-attention"><AlertTriangle aria-hidden className="size-3.5" /><span className="hidden sm:inline">{t.flag.message}</span></span>}
                </li>
              ))}
            </ul>
          </div>
        )
      })}
    </div>
  )
}
