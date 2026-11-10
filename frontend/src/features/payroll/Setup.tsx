import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Calculator, Pencil, Plus, Trash2 } from 'lucide-react'

import * as payApi from '@/api/payroll'
import type { ComponentKind, ComponentMethod, SalaryComponent } from '@/api/types'
import { Banner, Button, Card, Drawer, EmptyState, Skeleton, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { cx } from '@/lib/cx'
import { errText, money } from './shared'

const KINDS: Record<ComponentKind, { title: string; help: string }> = {
  earning: { title: 'Earnings', help: 'Parts of gross salary.' },
  employer: { title: 'Employer contributions', help: 'The company’s costs inside CTC, like employer PF. Not paid to the employee.' },
  deduction: { title: 'Deductions', help: 'Taken from gross salary to reach net pay.' },
}

const METHODS: Record<ComponentMethod, { label: string; kinds: ComponentKind[] }> = {
  percent_ctc: { label: 'A percentage of CTC', kinds: ['earning', 'employer', 'deduction'] },
  percent_of: { label: 'A percentage of another earning', kinds: ['earning', 'employer', 'deduction'] },
  remainder: { label: 'Whatever is left of the CTC', kinds: ['earning'] },
  fixed: { label: 'A fixed amount each month', kinds: ['earning', 'employer', 'deduction'] },
  percent_gross: { label: 'A percentage of gross salary', kinds: ['employer', 'deduction'] },
  slab: { label: 'An amount by gross salary range', kinds: ['deduction'] },
  manual: { label: 'Entered by HR each month', kinds: ['earning', 'deduction'] },
}

export function Components() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['payroll', 'components'], queryFn: payApi.components })
  const [editing, setEditing] = useState<SalaryComponent | { kind: ComponentKind } | null>(null)
  const tpl = useMutation({
    mutationFn: payApi.applyTemplate,
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['payroll'] }); toast('good', 'Example structure added. Check every item before your first payroll.') },
    onError: (e) => toast('bad', errText(e)),
  })
  if (q.isPending) return <Skeleton className="h-64 rounded-2xl" />
  const items = q.data ?? []
  if (!items.length) {
    return (
      <Card>
        <EmptyState icon={Calculator} title="No salary components yet"
          action={<div className="flex flex-wrap justify-center gap-2">
            <Button busy={tpl.isPending} onClick={() => tpl.mutate()}>Start from an example</Button>
            <Button variant="secondary" onClick={() => setEditing({ kind: 'earning' })}>Add your own</Button>
          </div>}>
          Components say how CTC splits into earnings, employer contributions and deductions. The example is a common Indian structure
          (Basic, HRA, Special allowance, and PF, ESI, Professional Tax and TDS switched off) that you then change to match your policy.
        </EmptyState>
        {editing && <ComponentDrawer value={editing} all={items} onClose={() => setEditing(null)} />}
      </Card>
    )
  }
  return (
    <div className="flex flex-col gap-6">
      <Banner kind="info">Statutory rates (PF, ESI, Professional Tax) aren’t built in. Confirm them with your accountant, then switch each one on, for everyone or per employee on their salary.</Banner>
      {(Object.keys(KINDS) as ComponentKind[]).map((kind) => (
        <Card key={kind}>
          <div className="flex items-start justify-between gap-3 border-b border-line px-6 py-4">
            <div><h2 className="text-[16px] font-bold">{KINDS[kind].title}</h2><p className="text-[13.5px] text-ink-3">{KINDS[kind].help}</p></div>
            <Button size="sm" variant="secondary" onClick={() => setEditing({ kind })}><Plus aria-hidden className="size-3.5" /> Add</Button>
          </div>
          <ul className="divide-y divide-line">
            {items.filter((c) => c.kind === kind).length === 0 && <li className="px-6 py-4 text-[14px] text-ink-3">None.</li>}
            {items.filter((c) => c.kind === kind).map((c) => (
              <li key={c.id} className={cx('flex items-center gap-3 px-6 py-3.5', !c.is_active && 'opacity-60')}>
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-2 font-semibold">
                    {c.name} <Tag>{c.code}</Tag>
                    {!c.is_active ? <Tag>Off</Tag> : !c.applies_by_default && <Tag>Off unless switched on per employee</Tag>}
                  </p>
                  <p className="text-[13.5px] text-ink-2">{c.basis}{c.method !== 'manual' && !c.prorate && ' · not reduced for unpaid days'}</p>
                  {c.description && <p className="text-[12.5px] text-ink-3">{c.description}</p>}
                </div>
                <Button variant="ghost" size="icon" aria-label={`Edit ${c.name}`} onClick={() => setEditing(c)}><Pencil aria-hidden className="size-4" /></Button>
              </li>
            ))}
          </ul>
        </Card>
      ))}
      {editing && <ComponentDrawer value={editing} all={items} onClose={() => setEditing(null)} />}
    </div>
  )
}

type SlabDraft = { up_to: string; amount: string }

function ComponentDrawer({ value, all, onClose }: { value: SalaryComponent | { kind: ComponentKind }; all: SalaryComponent[]; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const existing = 'id' in value ? value : null
  const [kind, setKind] = useState<ComponentKind>(value.kind)
  const [method, setMethod] = useState<ComponentMethod>(existing?.method ?? (value.kind === 'earning' ? 'percent_ctc' : 'percent_of'))
  const [name, setName] = useState(existing?.name ?? '')
  const [code, setCode] = useState(existing?.code ?? '')
  const [val, setVal] = useState(existing?.value ? String(Number(existing.value)) : '')
  const [base, setBase] = useState(existing?.base_code ?? '')
  const [cap, setCap] = useState(existing?.base_cap ? String(Number(existing.base_cap)) : '')
  const [limit, setLimit] = useState(existing?.gross_limit ? String(Number(existing.gross_limit)) : '')
  const [slabs, setSlabs] = useState<SlabDraft[]>(existing?.slabs?.map((s) => ({ up_to: s.up_to === null ? '' : String(Number(s.up_to)), amount: String(Number(s.amount)) }))
    ?? [{ up_to: '', amount: '' }])
  const [prorate, setProrate] = useState(existing?.prorate ?? true)
  const [byDefault, setByDefault] = useState(existing?.applies_by_default ?? true)
  const [active, setActive] = useState(existing?.is_active ?? true)
  const [description, setDescription] = useState(existing?.description ?? '')
  const [error, setError] = useState<string | null>(null)
  const earnings = all.filter((c) => c.kind === 'earning' && c.id !== existing?.id && (kind !== 'employer' || c.method !== 'remainder'))
  const methods = (Object.keys(METHODS) as ComponentMethod[]).filter((m) => METHODS[m].kinds.includes(kind))
  const m = useMutation({
    mutationFn: () => {
      const body = {
        name: name.trim(), code: code.trim(), kind, method, value: val === '' ? null : Number(val), base_code: base || null,
        base_cap: cap === '' ? null : Number(cap), gross_limit: limit === '' ? null : Number(limit),
        slabs: method === 'slab' ? slabs.filter((s) => s.amount !== '').map((s) => ({ up_to: s.up_to === '' ? null : Number(s.up_to), amount: Number(s.amount) })) : null,
        prorate, applies_by_default: byDefault, description: description.trim() || null,
      }
      return existing ? payApi.editComponent(existing.id, { ...body, is_active: active }) : payApi.addComponent(body)
    },
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['payroll'] }); toast('good', existing ? 'Component saved.' : 'Component added.'); onClose() },
    onError: (e) => setError(errText(e, 'Couldn’t save.')),
  })
  const needsValue = ['fixed', 'percent_ctc', 'percent_of', 'percent_gross'].includes(method)
  const pct = method !== 'fixed'
  return (
    <Drawer open onClose={onClose} title={existing ? `Edit ${existing.name}` : `Add to ${KINDS[kind].title.toLowerCase()}`}
      description="Changes apply the next time a month is calculated. Finalised months keep their numbers."
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button busy={m.isPending} onClick={() => { if (name.trim().length < 2 || !code.trim()) setError('Give it a name and a code.'); else if (needsValue && val === '') setError('Enter the amount or percentage.'); else { setError(null); m.mutate() } }}>Save</Button></>}>
      <form className="flex flex-col gap-4" onSubmit={(e) => e.preventDefault()}>
        {error && <Banner kind="bad">{error}</Banner>}
        <div className="grid grid-cols-[minmax(0,1fr)_130px] gap-3">
          <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. House Rent Allowance" autoFocus />
          <TextField label="Code" value={code} maxLength={20} onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, ''))} placeholder="HRA" />
        </div>
        {!existing && (
          <div className="flex flex-col gap-1.5">
            <label htmlFor="c-kind" className="text-[13.5px] font-semibold">Type</label>
            <select id="c-kind" value={kind} onChange={(e) => { const k = e.target.value as ComponentKind; setKind(k); if (!METHODS[method].kinds.includes(k)) setMethod('fixed') }}
              className="h-11 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
              {(Object.keys(KINDS) as ComponentKind[]).map((k) => <option key={k} value={k}>{KINDS[k].title}</option>)}
            </select>
          </div>
        )}
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1.5 text-[13.5px] font-semibold">How it’s worked out</legend>
          {methods.map((mm) => (
            <label key={mm} className={cx('flex cursor-pointer items-center gap-3 rounded-xl border px-3.5 py-2.5 text-[14.5px]', method === mm ? 'border-brand bg-brand-soft/50 font-semibold' : 'border-line-2')}>
              <input type="radio" name="method" className="accent-[var(--brand)]" checked={method === mm} onChange={() => setMethod(mm)} />{METHODS[mm].label}
            </label>
          ))}
        </fieldset>
        {needsValue && <TextField label={pct ? 'Percentage' : 'Amount a month (₹)'} type="number" min={0} step={pct ? 0.01 : 1} value={val} onChange={(e) => setVal(e.target.value)} />}
        {method === 'percent_of' && (
          <>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="c-base" className="text-[13.5px] font-semibold">Of which earning</label>
              <select id="c-base" value={base} onChange={(e) => setBase(e.target.value)}
                className="h-11 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
                <option value="">Choose</option>
                {earnings.map((c) => <option key={c.id} value={c.code}>{c.name} ({c.code})</option>)}
              </select>
            </div>
            <TextField label="Work it out on at most (₹, optional)" type="number" min={0} value={cap} onChange={(e) => setCap(e.target.value)} hint="For a wage ceiling, e.g. PF on Basic up to 15,000." />
          </>
        )}
        {method === 'percent_gross' && <TextField label="Only while monthly gross is at most (₹, optional)" type="number" min={0} value={limit} onChange={(e) => setLimit(e.target.value)} hint="E.g. ESI applies up to a gross limit." />}
        {method === 'slab' && (
          <div className="flex flex-col gap-2">
            <p className="text-[13.5px] font-semibold">Ranges of monthly gross</p>
            {slabs.map((s, i) => (
              <div key={i} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_36px] items-end gap-2">
                <TextField label={i === 0 ? 'Gross up to (₹; empty = and above)' : ' '} type="number" min={0} value={s.up_to} onChange={(e) => setSlabs((x) => x.map((y, j) => (j === i ? { ...y, up_to: e.target.value } : y)))} />
                <TextField label={i === 0 ? 'Amount (₹)' : ' '} type="number" min={0} value={s.amount} onChange={(e) => setSlabs((x) => x.map((y, j) => (j === i ? { ...y, amount: e.target.value } : y)))} />
                <Button variant="ghost" size="icon" aria-label={`Remove range ${i + 1}`} onClick={() => setSlabs((x) => x.filter((_, j) => j !== i))}><Trash2 aria-hidden className="size-4" /></Button>
              </div>
            ))}
            <Button variant="ghost" className="self-start" onClick={() => setSlabs((x) => [...x, { up_to: '', amount: '' }])}><Plus aria-hidden className="size-4" /> Add a range</Button>
          </div>
        )}
        {!['manual', 'slab', 'percent_gross'].includes(method) && (
          <label className="flex cursor-pointer items-start gap-3">
            <input type="checkbox" className="mt-1 size-[18px] accent-[var(--brand)]" checked={prorate} onChange={(e) => setProrate(e.target.checked)} />
            <span><span className="block font-semibold">Reduce for unpaid days</span><span className="block text-[13px] text-ink-3">Usually on. Off for things paid in full regardless.</span></span>
          </label>
        )}
        <label className="flex cursor-pointer items-start gap-3">
          <input type="checkbox" className="mt-1 size-[18px] accent-[var(--brand)]" checked={byDefault} onChange={(e) => setByDefault(e.target.checked)} />
          <span><span className="block font-semibold">Applies to everyone</span><span className="block text-[13px] text-ink-3">Off: it only applies to people you switch it on for on their salary.</span></span>
        </label>
        <TextField label="Note (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
        {existing && (
          <label className="flex cursor-pointer items-center gap-3 font-semibold">
            <input type="checkbox" className="size-[18px] accent-[var(--brand)]" checked={active} onChange={(e) => setActive(e.target.checked)} /> In use
          </label>
        )}
      </form>
    </Drawer>
  )
}

export function PayrollSettings() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['payroll', 'settings'], queryFn: payApi.settings })
  const m = useMutation({
    mutationFn: payApi.putSettings,
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['payroll'] }); toast('good', 'Saved. It applies the next time a month is calculated.') },
    onError: (e) => toast('bad', errText(e)),
  })
  const s = q.data
  return (
    <Card className="max-w-2xl">
      <div className="border-b border-line px-6 py-4">
        <h2 className="text-[16px] font-bold">Unpaid days</h2>
        <p className="text-[13.5px] text-ink-3">How pay is reduced for unpaid leave, and for joining or leaving part-way through a month.</p>
      </div>
      {!s ? <div className="p-6"><Skeleton className="h-24" /></div> : (
        <div className="flex flex-col gap-4 px-6 py-5">
          {([['calendar', 'Calendar days', `Monthly pay ÷ days in the month. E.g. ${money(30000)} in a 30-day month is ${money(1000)} a day.`],
            ['working', 'Working days', 'Monthly pay ÷ the person’s working days that month (their shift, less holidays).']] as const).map(([v, l, h]) => (
            <label key={v} className={cx('flex cursor-pointer items-start gap-3 rounded-xl border px-4 py-3', s.lop_basis === v ? 'border-brand bg-brand-soft/50' : 'border-line-2')}>
              <input type="radio" name="lop" className="mt-1 accent-[var(--brand)]" checked={s.lop_basis === v} onChange={() => m.mutate({ ...s, lop_basis: v })} />
              <span><span className="block font-semibold">{l}</span><span className="block text-[13px] text-ink-3">{h}</span></span>
            </label>
          ))}
          <label className="flex cursor-pointer items-start gap-3">
            <input type="checkbox" className="mt-1 size-[18px] accent-[var(--brand)]" checked={s.absent_as_unpaid} onChange={(e) => m.mutate({ ...s, absent_as_unpaid: e.target.checked })} />
            <span><span className="block font-semibold">Count absences in attendance as unpaid</span>
              <span className="block text-[13px] text-ink-3">Off: only unpaid leave reduces pay. HR can always add unpaid days to someone’s line in a month.</span></span>
          </label>
        </div>
      )}
    </Card>
  )
}
