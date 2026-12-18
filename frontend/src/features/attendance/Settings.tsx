import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarPlus, MoreHorizontal, Pencil, Plus, Power, PowerOff, Star, Trash2, Wifi } from 'lucide-react'

import * as attApi from '@/api/attendance'
import { ApiError } from '@/api/client'
import type { OfficeNetwork, Shift, ShiftDay } from '@/api/types'
import { Banner, Button, Card, Dialog, Menu, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { cx } from '@/lib/cx'
import { timeAgo } from '@/lib/format'
import { formatDate } from '@/lib/labels'
import { WEEKDAYS, errText } from './shared'

export function AttendanceSettings() {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-2">
      <div className="flex flex-col gap-6"><Networks /><Rules /></div>
      <div className="flex flex-col gap-6"><Shifts /><Holidays /></div>
    </div>
  )
}

function Section({ title, description, action, children }: { title: string; description: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <Card>
      <div className="flex items-start justify-between gap-3 border-b border-line px-6 py-4">
        <div>
          <h2 className="text-[16px] font-bold">{title}</h2>
          <p className="text-[13.5px] text-ink-3">{description}</p>
        </div>
        {action}
      </div>
      {children}
    </Card>
  )
}

/* ---------------------------------------------------------------- office networks */

function Networks() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['attendance', 'networks'], queryFn: attApi.networks })
  const [adding, setAdding] = useState<{ name: string; cidr: string } | null>(null)
  const [removing, setRemoving] = useState<OfficeNetwork | null>(null)
  const refresh = () => qc.invalidateQueries({ queryKey: ['attendance', 'networks'] })
  const toggle = useMutation({
    mutationFn: (n: OfficeNetwork) => attApi.patchNetwork(n.id, { is_active: !n.is_active }),
    onSuccess: refresh, onError: (e) => toast('bad', errText(e)),
  })
  const remove = useMutation({
    mutationFn: (n: OfficeNetwork) => attApi.removeNetwork(n.id),
    onSuccess: async () => { setRemoving(null); await refresh(); toast('good', 'Network removed.') }, onError: (e) => toast('bad', errText(e)),
  })
  const v = q.data
  return (
    <Section title="Office networks" description="Check-in and check-out work only from these public addresses."
      action={<Button size="sm" onClick={() => setAdding({ name: '', cidr: '' })}><Plus aria-hidden className="size-3.5" /> Add</Button>}>
      {q.isPending ? <div className="p-6"><Skeleton className="h-32" /></div> : !v ? null : (
        <>
          <div className={cx('mx-6 mt-5 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl px-4 py-3 text-[13.5px]', v.your_network ? 'bg-good-soft/60' : 'bg-surface-2')}>
            <Wifi aria-hidden className={cx('size-4', v.your_network ? 'text-good' : 'text-ink-3')} />
            <span className="min-w-0 flex-1">
              Your connection: <span className="tabular font-semibold">{v.your_ip ?? 'unknown'}</span>
              {v.your_network ? <> · matches <span className="font-semibold">{v.your_network}</span></> : ' · not an office network'}
            </span>
            {!v.your_network && v.your_ip && (
              <Button size="sm" variant="secondary" onClick={() => setAdding({ name: 'Office', cidr: v.your_ip! })}>Add this network</Button>
            )}
          </div>
          <ul className="divide-y divide-line">
            {v.networks.length === 0 && <li className="px-6 py-5 text-[14px] text-ink-3">No networks yet, so nobody can check in. Add the office’s public IP address.</li>}
            {v.networks.map((n) => (
              <li key={n.id} className={cx('flex items-center gap-3 px-6 py-3.5', !n.is_active && 'opacity-60')}>
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-2 font-semibold">{n.name}{!n.is_active && <Tag>Off</Tag>}{n.is_private && <Tag>Private range</Tag>}</p>
                  <p className="tabular text-[13px] text-ink-2">{n.cidr}</p>
                </div>
                <Menu label={`Options for ${n.name}`} items={[
                  n.is_active ? { label: 'Switch off', icon: PowerOff, onSelect: () => toggle.mutate(n) } : { label: 'Switch on', icon: Power, onSelect: () => toggle.mutate(n) },
                  { label: 'Remove', icon: Trash2, onSelect: () => setRemoving(n) },
                ]} trigger={(p) => <Button {...p} variant="ghost" size="icon"><MoreHorizontal aria-hidden className="size-[18px]" /></Button>} />
              </li>
            ))}
          </ul>
          {v.rejected_recently.length > 0 && (
            <div className="border-t border-line px-6 py-4">
              <h3 className="text-[13.5px] font-bold">Turned away in the last 7 days</h3>
              <p className="mb-2 text-[13px] text-ink-3">If many people are refused from one address during office hours, the office IP has probably changed.</p>
              <ul className="flex flex-col gap-1.5">
                {v.rejected_recently.map((r) => (
                  <li key={r.ip} className="flex flex-wrap items-center gap-x-3 text-[13.5px]">
                    <span className="tabular font-semibold">{r.ip}</span>
                    <span className="text-ink-3">{r.attempts} {r.attempts === 1 ? 'attempt' : 'attempts'}, {r.people} {r.people === 1 ? 'person' : 'people'}, {timeAgo(r.last_at)}</span>
                    <button type="button" className="font-semibold text-brand hover:underline" onClick={() => setAdding({ name: 'Office', cidr: r.ip })}>Add</button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <p className="border-t border-line px-6 py-3 text-[12.5px] text-ink-3">
            Use the office connection’s public IP. A dynamic IP from your internet provider can change without notice; ask them for a static one.
          </p>
        </>
      )}
      {adding && <NetworkDialog initial={adding} onClose={() => setAdding(null)} />}
      <Dialog open={!!removing} onClose={() => setRemoving(null)} title={`Remove ${removing?.name}?`}
        description="Check-ins from this address will stop working. Past days keep their record.">
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setRemoving(null)}>Keep it</Button>
          <Button variant="danger" busy={remove.isPending} onClick={() => removing && remove.mutate(removing)}>Remove</Button>
        </div>
      </Dialog>
    </Section>
  )
}

function NetworkDialog({ initial, onClose }: { initial: { name: string; cidr: string }; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [name, setName] = useState(initial.name)
  const [cidr, setCidr] = useState(initial.cidr)
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => attApi.addNetwork({ name: name.trim(), cidr: cidr.trim() }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['attendance', 'networks'] }); toast('good', 'Network added.'); onClose() },
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title="Add an office network">
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Lakdipul office (IPv4)" autoFocus />
        <TextField label="IP address or range" value={cidr} onChange={(e) => setCidr(e.target.value)} placeholder="183.83.38.235 or 2406:b400:d13:4434::/64"
          hint="One address, or a range in CIDR form. For IPv6, use the office /64 range: devices change the second half of their address." />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>Add</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- rules */

function Rules() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['attendance', 'rules'], queryFn: attApi.rules })
  const m = useMutation({
    mutationFn: (patch: Partial<attApi.AttendanceRules>) => attApi.putRules(patch),
    onMutate: (patch) => qc.setQueryData(['attendance', 'rules'], (old: attApi.AttendanceRules | undefined) => ({
      left_early_enabled: old?.left_early_enabled ?? false,
      allow_wfh_requests: old?.allow_wfh_requests ?? false,
      request_approver: old?.request_approver ?? 'either',
      ...patch,
    })),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['attendance'] }); toast('good', 'Saved.') },
    onError: async (e) => { toast('bad', errText(e)); await q.refetch() },
  })
  return (
    <Section title="Rules" description="Applies to every shift.">
      <div className="flex flex-col gap-4 px-6 py-4">
        {q.isPending ? <Skeleton className="h-12" /> : (
          <>
            <label className="flex cursor-pointer items-start gap-3">
              <input type="checkbox" className="mt-1 size-[18px] accent-[var(--brand)]" checked={q.data?.left_early_enabled ?? false}
                onChange={(e) => m.mutate({ left_early_enabled: e.target.checked })} />
              <span>
                <span className="block font-semibold">Flag “left early”</span>
                <span className="block text-[13.5px] text-ink-3">
                  Marks days where someone checked out more than the shift’s allowance before the end. Check-out times are always recorded, so switching this on also applies to past days.
                </span>
              </span>
            </label>
            <label className="flex cursor-pointer items-start gap-3 border-t border-line pt-4">
              <input type="checkbox" className="mt-1 size-[18px] accent-[var(--brand)]" checked={q.data?.allow_wfh_requests ?? false}
                onChange={(e) => m.mutate({ allow_wfh_requests: e.target.checked })} />
              <span>
                <span className="block font-semibold">Allow work from home requests</span>
                <span className="block text-[13.5px] text-ink-3">
                  When off, employees cannot see or send new work-from-home requests. Requests already approved or waiting stay as they are.
                </span>
              </span>
            </label>
            <div className="border-t border-line pt-4">
              <div className="font-semibold">Who approves attendance requests</div>
              <div className="mt-0.5 text-[13.5px] text-ink-3">
                Applies to new requests; waiting requests keep their approvers. HR’s own requests still go to the chosen person.
              </div>
              <div className="mt-2.5 flex flex-col gap-2">
                {([
                  ['either', 'Manager or HR, whoever acts first'],
                  ['manager_only', 'Manager only (HR for people without a manager)'],
                  ['hr_only', 'HR only'],
                ] as const).map(([val, label]) => (
                  <label key={val} className="flex cursor-pointer items-center gap-2.5 text-[14px]">
                    <input
                      type="radio"
                      name="request_approver"
                      className="size-4 accent-[var(--brand)]"
                      checked={(q.data?.request_approver ?? 'either') === val}
                      onChange={() => m.mutate({ request_approver: val })}
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </div>
            </div>
          </>
        )}
      </div>
    </Section>
  )
}

/* ---------------------------------------------------------------- shifts */

function describe(s: Shift) {
  // Group consecutive weekdays with the same hours: "Mon–Fri 10:00–19:00 · Sat 10:00–14:00"
  const parts: string[] = []
  let i = 0
  while (i < s.days.length) {
    let j = i
    while (j + 1 < s.days.length && s.days[j + 1].weekday === s.days[j].weekday + 1 &&
      s.days[j + 1].start_time === s.days[i].start_time && s.days[j + 1].end_time === s.days[i].end_time) j++
    const d = s.days[i]
    parts.push(`${WEEKDAYS[d.weekday]}${j > i ? `–${WEEKDAYS[s.days[j].weekday]}` : ''} ${d.start_time}–${d.end_time}`)
    i = j + 1
  }
  const off = WEEKDAYS.filter((_, wd) => !s.days.some((d) => d.weekday === wd))
  return { hours: parts.join(' · '), off: off.length ? `${off.join(', ')} off` : 'No weekly off' }
}

function Shifts() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['attendance', 'shifts'], queryFn: attApi.shifts })
  const [editing, setEditing] = useState<Shift | 'new' | null>(null)
  const patch = useMutation({
    mutationFn: ({ s, body }: { s: Shift; body: Parameters<typeof attApi.patchShift>[1] }) => attApi.patchShift(s.id, body),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['attendance'] }); toast('good', 'Saved.') },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <Section title="Shifts" description="Working hours and weekly offs. People without a shift follow the default."
      action={<Button size="sm" onClick={() => setEditing('new')}><Plus aria-hidden className="size-3.5" /> New shift</Button>}>
      {q.isPending ? <div className="p-6"><Skeleton className="h-32" /></div> : (
        <ul className="divide-y divide-line">
          {(q.data ?? []).map((s) => {
            const d = describe(s)
            return (
              <li key={s.id} className={cx('flex items-start gap-3 px-6 py-4', !s.is_active && 'opacity-60')}>
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-2 font-semibold">
                    {s.name}{s.is_default && <StatusPill tone="brand">Default</StatusPill>}{!s.is_active && <Tag>Off</Tag>}
                  </p>
                  <p className="tabular text-[13.5px] text-ink-2">{d.hours}</p>
                  <p className="text-[13px] text-ink-3">{d.off} · late after {s.grace_minutes} min · {s.people} {s.people === 1 ? 'person' : 'people'}</p>
                </div>
                <Menu label={`Options for ${s.name}`} items={[
                  { label: 'Edit', icon: Pencil, onSelect: () => setEditing(s) },
                  ...(!s.is_default && s.is_active ? [{ label: 'Make default', icon: Star, onSelect: () => patch.mutate({ s, body: { is_default: true } }) }] : []),
                  ...(!s.is_default ? [s.is_active
                    ? { label: 'Switch off', icon: PowerOff, onSelect: () => patch.mutate({ s, body: { is_active: false } }) }
                    : { label: 'Switch on', icon: Power, onSelect: () => patch.mutate({ s, body: { is_active: true } }) }] : []),
                ]} trigger={(p) => <Button {...p} variant="ghost" size="icon"><MoreHorizontal aria-hidden className="size-[18px]" /></Button>} />
              </li>
            )
          })}
        </ul>
      )}
      <p className="border-t border-line px-6 py-3 text-[12.5px] text-ink-3">Assign a shift to someone from their profile: Employment, then Edit.</p>
      {editing && <ShiftDialog value={editing} onClose={() => setEditing(null)} />}
    </Section>
  )
}

type DayDraft = { on: boolean; start: string; end: string; full: string; half: string }

/** Hours between two "HH:MM" times as a short string ("9", "8.5"); "" when the end isn't after the start. */
function span(start: string, end: string): string {
  const [sh, sm] = start.split(':').map(Number), [eh, em] = end.split(':').map(Number)
  const mins = eh * 60 + em - (sh * 60 + sm)
  return mins > 0 ? String(Math.round((mins / 60) * 100) / 100) : ''
}
const halfOf = (h: string) => (h ? String(Math.round((Number(h) / 2) * 100) / 100) : '')

/** New times for a day. Full and half day follow the new times unless HR had set them to something else. */
function retime(d: DayDraft, start: string, end: string): DayDraft {
  const was = span(d.start, d.end)
  const now = span(start, end)
  const fullFollows = d.full === was || d.full === ''
  const halfFollows = d.half === halfOf(was) || d.half === ''
  return { ...d, start, end, full: fullFollows && now ? now : d.full, half: halfFollows && now ? halfOf(now) : d.half }
}

function ShiftDialog({ value, onClose }: { value: Shift | 'new'; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const isNew = value === 'new'
  const base: DayDraft[] = WEEKDAYS.map((_, wd) => {
    const d = isNew ? (wd < 5 ? { start_time: '10:00', end_time: '19:00', full_day_minutes: 480, half_day_minutes: 240 } : null)
      : value.days.find((x) => x.weekday === wd)
    return d ? { on: true, start: d.start_time, end: d.end_time, full: String(d.full_day_minutes / 60), half: String(d.half_day_minutes / 60) }
      : { on: false, start: '10:00', end: '14:00', full: '4', half: '2' }
  })
  const [name, setName] = useState(isNew ? '' : value.name)
  const [grace, setGrace] = useState(String(isNew ? 30 : value.grace_minutes))
  const [early, setEarly] = useState(String(isNew ? 15 : value.early_leave_minutes))
  const [days, setDays] = useState(base)
  const [error, setError] = useState<string | null>(null)
  const setDay = (i: number, patch: Partial<DayDraft>) => setDays((all) => all.map((d, j) => (j === i ? { ...d, ...patch } : d)))
  const setTimes = (i: number, start: string, end: string) => setDays((all) => all.map((d, j) => (j === i ? retime(d, start, end) : d)))
  // Quick fill: one set of hours copied to every ticked day, so a shift needs typing once (13 Nov 2026).
  const first = base.find((d) => d.on) ?? base[0]
  const [quick, setQuick] = useState<DayDraft>(first)
  const qSpan = span(quick.start, quick.end)
  const qOk = !!qSpan && Number(quick.full) > 0 && Number(quick.half) > 0 && Number(quick.half) <= Number(quick.full)
  const applyAll = () => setDays((all) => all.map((d) => (d.on ? { ...quick, on: true } : d)))
  const m = useMutation({
    mutationFn: () => {
      const body = {
        name: name.trim(), grace_minutes: Number(grace), early_leave_minutes: Number(early),
        days: days.flatMap((d, wd): ShiftDay[] => d.on ? [{ weekday: wd, start_time: d.start, end_time: d.end,
          full_day_minutes: Math.round(Number(d.full) * 60), half_day_minutes: Math.round(Number(d.half) * 60) }] : []),
      }
      return isNew ? attApi.addShift(body) : attApi.patchShift(value.id, body)
    },
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['attendance'] }); toast('good', isNew ? 'Shift created.' : 'Shift saved.'); onClose() },
    onError: (e) => setError(errText(e, 'Couldn’t save.')),
  })
  const submit = () => {
    if (name.trim().length < 2) return setError('Give the shift a name.')
    if (!days.some((d) => d.on)) return setError('Choose at least one working day.')
    const bad = days.findIndex((d) => d.on && (d.end <= d.start || !(Number(d.full) > 0) || !(Number(d.half) > 0) || Number(d.half) > Number(d.full)))
    if (bad >= 0) return setError(`Check ${WEEKDAYS[bad]}: the end must be after the start, and a half day can’t need more hours than a full day.`)
    setError(null)
    m.mutate()
  }
  const num = 'h-9 w-full rounded-lg border border-line-2 bg-surface px-2 text-[13.5px] tabular outline-none focus:border-brand focus:ring-2 focus:ring-brand/15'
  return (
    <Dialog open onClose={onClose} title={isNew ? 'New shift' : `Edit ${value.name}`} width="max-w-2xl"
      description="Hours are office time. A full day and a half day are measured as time between check-in and check-out, so they include breaks.">
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); submit() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <div className="grid gap-4 sm:grid-cols-3 sm:items-end">
          <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} autoFocus placeholder="e.g. Early" />
          <TextField label="Late after (min)" type="number" min={0} max={240} value={grace} onChange={(e) => setGrace(e.target.value)} />
          <TextField label="Early leave allowed (min)" type="number" min={0} max={240} value={early} onChange={(e) => setEarly(e.target.value)} />
        </div>
        <div className="rounded-xl bg-surface-2 p-3.5">
          <p className="text-[13.5px] font-semibold">Same hours for every working day</p>
          <div className="mt-2 grid grid-cols-2 items-end gap-2.5 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)]">
            {([['Start', 'start', 'time'], ['End', 'end', 'time'], ['Full day (h)', 'full', 'number'], ['Half day (h)', 'half', 'number']] as const).map(([label, key, type]) => (
              <label key={key} className="flex flex-col gap-1 text-[12.5px] font-semibold text-ink-3">{label}
                <input type={type} step={type === 'number' ? '0.25' : undefined} min={type === 'number' ? '0.25' : undefined}
                  aria-label={`${label} for every working day`} className={cx(num, key === 'end' && !qSpan && 'border-bad')} value={quick[key]}
                  onChange={(e) => setQuick((q) => (key === 'start' || key === 'end'
                    ? retime(q, key === 'start' ? e.target.value : q.start, key === 'end' ? e.target.value : q.end)
                    : { ...q, [key]: e.target.value }))} />
              </label>
            ))}
          </div>
          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
            <p className={cx('text-[12.5px]', qSpan ? 'text-ink-3' : 'font-semibold text-bad')}>
              {qSpan ? `Office hours ${qSpan} h. Then change any day that differs below, such as a shorter Saturday.`
                : 'The end must be after the start. Check the afternoon times: 3:30 in the afternoon is 15:30 (3:30 PM).'}
            </p>
            <Button size="sm" disabled={!qOk} onClick={applyAll}>Apply to ticked days</Button>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-[13.5px]">
            <thead>
              <tr className="text-left text-[12.5px] font-semibold text-ink-3">
                <th className="pb-2 font-semibold">Day</th><th className="pb-2 font-semibold">Start</th><th className="pb-2 font-semibold">End</th>
                <th className="pb-2 font-semibold">Full day (h)</th><th className="pb-2 font-semibold">Half day (h)</th>
              </tr>
            </thead>
            <tbody>
              {days.map((d, i) => (
                <tr key={i}>
                  <td className="py-1 pr-2">
                    <label className="flex cursor-pointer items-center gap-2 font-semibold">
                      <input type="checkbox" className="size-4 accent-[var(--brand)]" checked={d.on} onChange={(e) => setDay(i, { on: e.target.checked })} />
                      {WEEKDAYS[i]}
                    </label>
                  </td>
                  {d.on ? (
                    <>
                      <td className="py-1 pr-2"><input aria-label={`${WEEKDAYS[i]} start`} type="time" className={num} value={d.start} onChange={(e) => setTimes(i, e.target.value, d.end)} /></td>
                      <td className="py-1 pr-2"><input aria-label={`${WEEKDAYS[i]} end`} type="time" className={cx(num, d.end <= d.start && 'border-bad')} value={d.end} onChange={(e) => setTimes(i, d.start, e.target.value)} /></td>
                      <td className="py-1 pr-2"><input aria-label={`${WEEKDAYS[i]} full day hours`} type="number" step="0.25" min="0.5" className={num} value={d.full} onChange={(e) => setDay(i, { full: e.target.value })} /></td>
                      <td className="py-1"><input aria-label={`${WEEKDAYS[i]} half day hours`} type="number" step="0.25" min="0.25" className={num} value={d.half} onChange={(e) => setDay(i, { half: e.target.value })} /></td>
                    </>
                  ) : <td colSpan={4} className="py-1 text-ink-3">Weekly off</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>{isNew ? 'Create shift' : 'Save'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- holidays */

function Holidays() {
  const qc = useQueryClient()
  const toast = useToast()
  const [year, setYear] = useState(new Date().getFullYear())
  const q = useQuery({ queryKey: ['attendance', 'holidays', year], queryFn: () => attApi.holidays(year) })
  const [date, setDate] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const done = () => qc.invalidateQueries({ queryKey: ['attendance'] })
  const add = useMutation({
    mutationFn: () => attApi.addHoliday({ date, name: name.trim() }),
    onSuccess: async (h) => { setDate(''); setName(''); setError(null); if (Number(h.date.slice(0, 4)) !== year) setYear(Number(h.date.slice(0, 4))); await done(); toast('good', 'Holiday added.') },
    onError: (e) => {
      setError(errText(e))
      // Show the year of the clash, so the existing holiday is in view below.
      if (e instanceof ApiError && e.code === 'holiday_exists' && date && Number(date.slice(0, 4)) !== year) setYear(Number(date.slice(0, 4)))
    },
  })
  const remove = useMutation({ mutationFn: (id: string) => attApi.removeHoliday(id), onSuccess: done, onError: (e) => toast('bad', errText(e)) })
  return (
    <Section title="Holidays" description="Office holidays. Nobody is marked absent on these days."
      action={
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="sm" aria-label="Previous year" onClick={() => setYear(year - 1)}>‹</Button>
          <span className="tabular w-12 text-center font-bold">{year}</span>
          <Button variant="ghost" size="sm" aria-label="Next year" onClick={() => setYear(year + 1)}>›</Button>
        </div>
      }>
      <form className="flex flex-col gap-3 border-b border-line px-6 py-4 sm:flex-row sm:items-end" onSubmit={(e) => {
        e.preventDefault()
        if (!date) setError('Choose a date.'); else if (name.trim().length < 2) setError('Name the holiday.'); else add.mutate()
      }}>
        <div className="sm:w-44"><TextField label="Date" type="date" value={date} onChange={(e) => setDate(e.target.value)} /></div>
        <div className="flex-1"><TextField label="Holiday" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Diwali" /></div>
        <Button type="submit" busy={add.isPending}><CalendarPlus aria-hidden className="size-4" /> Add</Button>
      </form>
      {error && <div className="px-6 pt-3"><Banner kind="bad">{error}</Banner></div>}
      {q.isPending ? <div className="p-6"><Skeleton className="h-24" /></div> : (q.data ?? []).length === 0 ? (
        <p className="px-6 py-5 text-[14px] text-ink-3">No holidays for {year} yet.</p>
      ) : (
        <ul className="divide-y divide-line">
          {q.data!.map((h) => (
            <li key={h.id} className="flex items-center gap-3 px-6 py-3">
              <span className="tabular w-28 shrink-0 text-[13.5px] font-semibold text-ink-2">{formatDate(h.date)}</span>
              <span className="min-w-0 flex-1 font-medium">{h.name}</span>
              <span className="hidden text-[13px] text-ink-3 sm:inline">{new Date(`${h.date}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'long' })}</span>
              <Button variant="ghost" size="icon" aria-label={`Remove ${h.name}`} onClick={() => remove.mutate(h.id)}><Trash2 aria-hidden className="size-4" /></Button>
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}

