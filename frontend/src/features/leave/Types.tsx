import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarCog, Pencil, Plus } from 'lucide-react'

import * as leaveApi from '@/api/leave'
import type { CarryForward, CreditMethod, LeaveType } from '@/api/types'
import { Banner, Button, Card, Drawer, EmptyState, Skeleton, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { cx } from '@/lib/cx'
import { EMPLOYMENT_TYPES } from '@/lib/labels'
import { TypeDot, errText, num } from './shared'

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
/** Leave-type colours: a set validated for colour blindness (same order as the server's). New types take the next unused one. */
const COLORS: { hex: string; name: string }[] = [
  { hex: '#2a78d6', name: 'Blue' }, { hex: '#eb6834', name: 'Orange' }, { hex: '#1baf7a', name: 'Green' }, { hex: '#eda100', name: 'Yellow' },
  { hex: '#e87ba4', name: 'Pink' }, { hex: '#008300', name: 'Dark green' }, { hex: '#6250d6', name: 'Violet' }, { hex: '#e34948', name: 'Red' },
]

export function describeType(t: LeaveType): string[] {
  const out: string[] = []
  out.push(t.credit_method === 'none' ? 'HR grants days when needed' : `${num(t.annual_days)} days a year, ${t.credit_method === 'monthly' ? 'credited monthly' : t.credit_method === 'quarterly' ? 'credited quarterly' : 'credited at the start of the year'}`)
  if (t.next_credit_method && t.next_credit_from_year) out.push(`switching to ${t.next_credit_method} from ${t.next_credit_from_year}`)
  if (t.credit_method !== 'none') out.push(t.prorate_on_joining ? 'pro-rated for new joiners' : 'full amount for new joiners')
  out.push(t.carry_forward === 'none' ? 'no carry forward' : t.carry_forward === 'all' ? 'all unused days carry forward' : `up to ${num(t.carry_forward_cap)} days carry forward`)
  if (!t.allow_half_day) out.push('full days only')
  if (t.count_non_working_days) out.push('weekly offs and holidays count')
  if (t.allow_negative) out.push('can go below zero')
  if (t.backdate_days) out.push(`can be applied up to ${t.backdate_days} days later`)
  if (t.min_notice_days) out.push(`apply at least ${t.min_notice_days} ${t.min_notice_days === 1 ? 'day' : 'days'} before`)
  if (t.document_after_days !== null) out.push(`document needed over ${num(t.document_after_days)} days`)
  if (t.employment_types?.length) out.push(`only ${t.employment_types.map((e) => EMPLOYMENT_TYPES[e as keyof typeof EMPLOYMENT_TYPES] ?? e).join(', ')}`)
  if (!t.is_paid) out.push('unpaid')
  return out
}

export function LeaveTypesSettings() {
  const q = useQuery({ queryKey: ['leave', 'types'], queryFn: leaveApi.types })
  const [editing, setEditing] = useState<LeaveType | 'new' | null>(null)
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <Card>
        <div className="flex items-start justify-between gap-3 border-b border-line px-6 py-4">
          <div>
            <h2 className="text-[16px] font-bold">Leave types</h2>
            <p className="text-[13.5px] text-ink-3">Your company’s leave policy. Each type has its own rules.</p>
          </div>
          <Button size="sm" onClick={() => setEditing('new')}><Plus aria-hidden className="size-3.5" /> Add leave type</Button>
        </div>
        {q.isPending ? <div className="p-6"><Skeleton className="h-40" /></div> : !q.data?.length ? (
          <EmptyState icon={CalendarCog} title="No leave types yet"
            action={<Button onClick={() => setEditing('new')}><Plus aria-hidden className="size-4" /> Add the first leave type</Button>}>
            Nobody can apply for leave until you add one, for example Casual, Sick or Earned leave.
          </EmptyState>
        ) : (
          <ul className="divide-y divide-line">
            {q.data.map((t) => (
              <li key={t.id} className={cx('flex items-start gap-3 px-6 py-4', !t.is_active && 'opacity-60')}>
                <TypeDot color={t.color} className="mt-1.5" />
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-2 font-semibold">{t.name}{!t.is_active && <Tag>Off</Tag>}</p>
                  <p className="text-[13.5px] text-ink-2">{describeType(t).join(' · ')}</p>
                </div>
                <Button variant="ghost" size="icon" aria-label={`Edit ${t.name}`} onClick={() => setEditing(t)}><Pencil aria-hidden className="size-4" /></Button>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <LeaveYear />
      {editing && <TypeDrawer value={editing} used={(q.data ?? []).map((t) => t.color)} onClose={() => setEditing(null)} />}
    </div>
  )
}

function LeaveYear() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['leave', 'settings'], queryFn: leaveApi.settings })
  const m = useMutation({
    mutationFn: (v: number) => leaveApi.putSettings(v),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['leave'] }); toast('good', 'Leave year saved.') },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <Card className="self-start">
      <div className="border-b border-line px-6 py-4">
        <h2 className="text-[16px] font-bold">Leave year</h2>
        <p className="text-[13.5px] text-ink-3">When balances are credited and carried forward.</p>
      </div>
      <div className="px-6 py-4">
        {q.isPending ? <Skeleton className="h-11" /> : (
          <>
            <label htmlFor="ly-start" className="text-[13.5px] font-semibold">Starts in</label>
            <select id="ly-start" value={q.data?.year_start_month} disabled={!q.data?.can_change_year || m.isPending}
              onChange={(e) => m.mutate(Number(e.target.value))}
              className="mt-1.5 h-11 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15 disabled:cursor-not-allowed disabled:opacity-70">
              {MONTHS.map((name, i) => <option key={name} value={i + 1}>{name} to {MONTHS[(i + 11) % 12]}</option>)}
            </select>
            <p className="mt-2 text-[13px] text-ink-3">{q.data?.can_change_year ? 'Changing it credits balances again for the new year. It’s fixed once anyone takes leave.' : 'Fixed now that leave has been taken or balances adjusted.'}</p>
          </>
        )}
      </div>
    </Card>
  )
}

/* ---------------------------------------------------------------- the form */

type Draft = {
  name: string; color: string; description: string; is_paid: boolean
  credit_method: CreditMethod; credit_from_next_year: boolean; annual_days: string; prorate_on_joining: boolean
  carry_forward: CarryForward; carry_forward_cap: string
  allow_half_day: boolean; count_non_working_days: boolean; allow_negative: boolean
  backdate_days: string; min_notice_days: string; document: boolean; document_after_days: string
  limit_types: boolean; employment_types: string[]; is_active: boolean
}

function toDraft(t: LeaveType | null, used: string[] = []): Draft {
  return {
    name: t?.name ?? '', color: t?.color ?? (COLORS.find((c) => !used.includes(c.hex)) ?? COLORS[used.length % COLORS.length]).hex, description: t?.description ?? '', is_paid: t?.is_paid ?? true,
    credit_method: t?.credit_method ?? 'yearly', credit_from_next_year: false, annual_days: t?.annual_days ? num(t.annual_days) : '', prorate_on_joining: t?.prorate_on_joining ?? true,
    carry_forward: t?.carry_forward ?? 'none', carry_forward_cap: t?.carry_forward_cap ? num(t.carry_forward_cap) : '',
    allow_half_day: t?.allow_half_day ?? true, count_non_working_days: t?.count_non_working_days ?? false, allow_negative: t?.allow_negative ?? false,
    backdate_days: String(t?.backdate_days ?? 0), min_notice_days: String(t?.min_notice_days ?? 0), document: t ? t.document_after_days !== null : false,
    document_after_days: t?.document_after_days ? num(t.document_after_days) : '2',
    limit_types: !!t?.employment_types?.length, employment_types: t?.employment_types ?? [], is_active: t?.is_active ?? true,
  }
}

function Check({ checked, onChange, label, hint }: { checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string }) {
  return (
    <label className="flex cursor-pointer items-start gap-3">
      <input type="checkbox" className="mt-1 size-[18px] shrink-0 accent-[var(--brand)]" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span><span className="block text-[14.5px] font-semibold">{label}</span>{hint && <span className="block text-[13px] text-ink-3">{hint}</span>}</span>
    </label>
  )
}

function Choice<T extends string>({ name, value, onChange, options }: { name: string; value: T; onChange: (v: T) => void; options: [T, string, string?][] }) {
  return (
    <div className="flex flex-col gap-2">
      {options.map(([v, label, hint]) => (
        <label key={v} className={cx('flex cursor-pointer items-start gap-3 rounded-xl border px-3.5 py-2.5', value === v ? 'border-brand bg-brand-soft/50' : 'border-line-2')}>
          <input type="radio" name={name} className="mt-1 accent-[var(--brand)]" checked={value === v} onChange={() => onChange(v)} />
          <span><span className="block text-[14.5px] font-semibold">{label}</span>{hint && <span className="block text-[13px] text-ink-3">{hint}</span>}</span>
        </label>
      ))}
    </div>
  )
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <fieldset className="flex flex-col gap-3 border-t border-line pt-5 first:border-t-0 first:pt-0">
      <legend className="mb-1 text-[13px] font-bold tracking-wide text-ink-3 uppercase">{title}</legend>
      {children}
    </fieldset>
  )
}

function TypeDrawer({ value, used, onClose }: { value: LeaveType | 'new'; used: string[]; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const isNew = value === 'new'
  const [d, setD] = useState<Draft>(toDraft(isNew ? null : value, used))
  const [error, setError] = useState<string | null>(null)
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setD((x) => ({ ...x, [k]: v }))
  const m = useMutation({
    mutationFn: () => {
      const body = {
        name: d.name.trim(), color: d.color, description: d.description.trim() || null, is_paid: d.is_paid,
        credit_method: d.credit_method, annual_days: d.credit_method === 'none' ? null : Number(d.annual_days),
        prorate_on_joining: d.prorate_on_joining, carry_forward: d.carry_forward,
        carry_forward_cap: d.carry_forward === 'capped' ? Number(d.carry_forward_cap) : null,
        allow_half_day: d.allow_half_day, count_non_working_days: d.count_non_working_days, allow_negative: d.allow_negative,
        backdate_days: Number(d.backdate_days) || 0, min_notice_days: Number(d.min_notice_days) || 0, document_after_days: d.document ? Number(d.document_after_days) : null,
        employment_types: d.limit_types && d.employment_types.length ? d.employment_types : null,
      }
      return isNew ? leaveApi.addType(body) : leaveApi.updateType(value.id, { ...body, is_active: d.is_active, credit_method_from_next_year: d.credit_from_next_year })
    },
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['leave'] }); toast('good', isNew ? 'Leave type added. Balances are credited now.' : 'Leave type saved.'); onClose() },
    onError: (e) => setError(errText(e, 'Couldn’t save.')),
  })
  const submit = () => {
    if (d.name.trim().length < 2) return setError('Give the leave type a name.')
    if (d.credit_method !== 'none' && !(Number(d.annual_days) >= 0 && d.annual_days !== '')) return setError('Enter the days per year.')
    if (d.carry_forward === 'capped' && d.carry_forward_cap === '') return setError('Enter the most days that can be carried forward.')
    setError(null)
    m.mutate()
  }
  return (
    <Drawer open onClose={onClose} title={isNew ? 'Add a leave type' : `Edit ${value.name}`}
      description={isNew ? 'Set the rules from your leave policy. You can change them later; credits already given stay as they are.' : 'Changes apply to new credits and new applications. Adjust balances by hand if past credits need correcting.'}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={m.isPending} onClick={submit}>{isNew ? 'Add leave type' : 'Save'}</Button></>}>
      <form className="flex flex-col gap-5" onSubmit={(e) => { e.preventDefault(); submit() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <Group title="Basics">
          <TextField label="Name" value={d.name} onChange={(e) => set('name', e.target.value)} placeholder="e.g. Casual Leave" autoFocus />
          <TextField label="Description (optional)" value={d.description} onChange={(e) => set('description', e.target.value)} placeholder="Shown to employees when they apply" />
          <div>
            <p className="mb-1.5 text-[13.5px] font-semibold">Colour</p>
            <div className="flex flex-wrap gap-2">
              {COLORS.map((c) => (
                <button key={c.hex} type="button" aria-label={c.name} title={c.name} aria-pressed={d.color === c.hex} onClick={() => set('color', c.hex)}
                  className={cx('size-8 rounded-full ring-offset-2 ring-offset-surface', d.color === c.hex && 'ring-2 ring-ink')} style={{ background: c.hex }} />
              ))}
            </div>
          </div>
          <Check checked={d.is_paid} onChange={(v) => set('is_paid', v)} label="Paid leave" hint="Unpaid leave is passed to payroll as loss of pay." />
        </Group>

        <Group title="Balance">
          <Choice name="credit" value={d.credit_method} onChange={(v) => set('credit_method', v)} options={[
            ['yearly', 'A fixed number of days, all at the start of the leave year'],
            ['quarterly', 'A fixed number of days a year, credited quarterly', 'A quarter on 1 Jan, 1 Apr, 1 Jul and 1 Oct.'],
            ['monthly', 'A fixed number of days a year, credited monthly', 'A twelfth on the first of each month.'],
            ['none', 'No fixed balance: HR grants days when needed', 'For maternity, bereavement and similar leave.'],
          ]} />
          {!isNew && d.credit_method !== value.credit_method && (
            <Choice name="credit_when" value={d.credit_from_next_year ? 'next' : 'now'} onChange={(v) => set('credit_from_next_year', v === 'next')} options={[
              ['now', 'Apply now', 'New credits from today use the new method.'],
              ['next', 'Apply from the next leave year', 'This year’s credits stay; the new method starts on the first day of the next leave year.'],
            ]} />
          )}
          {d.credit_method !== 'none' && (
            <>
              <TextField label="Days per year" type="number" min={0} step={0.5} value={d.annual_days} onChange={(e) => set('annual_days', e.target.value)} />
              <Check checked={d.prorate_on_joining} onChange={(v) => set('prorate_on_joining', v)} label="Pro-rate for people who join during the year"
                hint="Someone joining by the 15th earns that month; later, from the next month." />
            </>
          )}
        </Group>

        <Group title="End of the leave year">
          <Choice name="cf" value={d.carry_forward} onChange={(v) => set('carry_forward', v)} options={[
            ['none', 'Unused days lapse'], ['all', 'All unused days carry forward'], ['capped', 'Carry forward up to a limit'],
          ]} />
          {d.carry_forward === 'capped' && <TextField label="Most days carried forward" type="number" min={0} step={0.5} value={d.carry_forward_cap} onChange={(e) => set('carry_forward_cap', e.target.value)} />}
        </Group>

        <Group title="Applying">
          <Check checked={d.allow_half_day} onChange={(v) => set('allow_half_day', v)} label="Allow half days" />
          <Check checked={d.count_non_working_days} onChange={(v) => set('count_non_working_days', v)} label="Count weekly offs and holidays inside a leave"
            hint="Off: Friday plus Monday is 2 days. On: it’s 4." />
          <Check checked={d.allow_negative} onChange={(v) => set('allow_negative', v)} label="Allow going below zero" hint="Otherwise people can’t apply for more than they have." />
          <TextField label="Can apply up to this many days after the date" type="number" min={0} max={365} value={d.backdate_days}
            onChange={(e) => set('backdate_days', e.target.value)} hint="0 means today or later only. Sick leave is often 7." />
          <TextField label="Apply at least this many days before" type="number" min={0} max={365} value={d.min_notice_days}
            onChange={(e) => set('min_notice_days', e.target.value)} hint="0 means same day is allowed (Sick leave is 0; Casual leave is 1)." />
          <Check checked={d.document} onChange={(v) => set('document', v)} label="Require a supporting document for longer leave" />
          {d.document && <TextField label="Needed when the leave is longer than (days)" type="number" min={0} step={0.5} value={d.document_after_days} onChange={(e) => set('document_after_days', e.target.value)} />}
        </Group>

        <Group title="Who it’s for">
          <Check checked={d.limit_types} onChange={(v) => set('limit_types', v)} label="Only some employment types" hint="Otherwise everyone gets it." />
          {d.limit_types && (
            <div className="flex flex-wrap gap-2">
              {Object.entries(EMPLOYMENT_TYPES).map(([k, label]) => {
                const on = d.employment_types.includes(k)
                return (
                  <label key={k} className={cx('cursor-pointer rounded-[10px] border px-3 py-2 text-[14px] font-medium', on ? 'border-brand bg-brand-soft text-brand-ink' : 'border-line-2')}>
                    <input type="checkbox" className="sr-only" checked={on}
                      onChange={() => set('employment_types', on ? d.employment_types.filter((x) => x !== k) : [...d.employment_types, k])} />{label}
                  </label>
                )
              })}
            </div>
          )}
        </Group>

        {!isNew && (
          <Group title="Status">
            <Check checked={d.is_active} onChange={(v) => set('is_active', v)} label="In use"
              hint="Switching it off stops new applications and credits. History and balances already used stay." />
          </Group>
        )}
      </form>
    </Drawer>
  )
}
