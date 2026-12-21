import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Search, Trash2, Wallet } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'

import * as payApi from '@/api/payroll'
import type { Override, SalaryComponent, SalaryRow } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, Drawer, EmptyState, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { cx } from '@/lib/cx'
import { formatDate } from '@/lib/labels'
import { Breakdown, Issues, errText, money } from './shared'

export function Salaries() {
  const q = useQuery({ queryKey: ['payroll', 'salaries'], queryFn: payApi.salaries })
  const [open, setOpen] = useState<SalaryRow | null>(null)
  const [params, setParams] = useSearchParams()
  const wanted = params.get('employee')
  // Arriving from onboarding ("Revise salary"): open that person's salary straight away.
  useEffect(() => {
    if (!wanted || !q.data) return
    const row = q.data.find((r) => r.employee.id === wanted)
    if (row) setOpen(row)
    const n = new URLSearchParams(params)
    n.delete('employee')
    setParams(n, { replace: true })
  }, [wanted, q.data]) // eslint-disable-line react-hooks/exhaustive-deps
  const [term, setTerm] = useState('')
  const rows = (q.data ?? []).filter((r) => {
    const t = term.trim().toLowerCase()
    return !t || r.employee.full_name.toLowerCase().includes(t) || r.employee.employee_id.toLowerCase().includes(t)
  })
  const missing = (q.data ?? []).filter((r) => !r.current).length
  return (
    <Card>
      <div className="flex flex-col gap-3 border-b border-line p-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-[14px] text-ink-2">{missing ? <span className="font-semibold text-attention">{missing} without a salary</span> : 'Everyone has a salary.'} Annual CTC; monthly figures are a full month.</p>
        <div className="relative sm:w-60">
          <label htmlFor="sal-q" className="sr-only">Search</label>
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
          <input id="sal-q" value={term} onChange={(e) => setTerm(e.target.value)} placeholder="Name or Employee ID"
            className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
        </div>
      </div>
      {q.isPending ? <div className="p-5"><Skeleton className="h-40" /></div> : !rows.length ? <EmptyState icon={Wallet} title="No one to show" /> : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-[14px] md:min-w-[760px]">
            <thead>
              <tr className="text-[12.5px] font-semibold text-ink-3">
                <th scope="col" className="px-5 pt-4 pb-2 font-semibold">Person</th>
                <th scope="col" className="px-3 pt-4 pb-2 text-right font-semibold">Annual CTC</th>
                <th scope="col" className="hidden px-3 pt-4 pb-2 text-right font-semibold md:table-cell">Gross / month</th>
                <th scope="col" className="hidden px-3 pt-4 pb-2 text-right font-semibold md:table-cell">Net / month</th>
                <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold lg:table-cell">Since</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.employee.id} onClick={() => setOpen(r)} className="cursor-pointer border-t border-line hover:bg-surface-2/60">
                  <td className="px-5 py-3">
                    <span className="flex items-center gap-3">
                      <Avatar name={r.employee.full_name} seed={r.employee.employee_id} />
                      <span className="min-w-0"><span className="block truncate font-semibold">{r.employee.full_name}</span>
                        <span className="tabular block text-[12.5px] text-ink-3">{r.employee.employee_id}{r.employee.designation && `, ${r.employee.designation.name}`}</span></span>
                    </span>
                  </td>
                  <td className="tabular px-3 py-3 text-right font-semibold">
                    {r.not_paid_through_payroll ? <Tag>Not paid through payroll</Tag> : r.current ? money(r.current.annual_ctc) : <Tag>Not set</Tag>}
                    {r.waiting_approval && <span className="block text-[12px] font-medium text-attention">Waiting for approval</span>}
                    {r.upcoming && <span className="block text-[12px] font-normal text-ink-3">{money(r.upcoming.annual_ctc)} from {formatDate(r.upcoming.effective_from)}</span>}
                  </td>
                  <td className="tabular hidden px-3 py-3 text-right md:table-cell">{money(r.monthly_gross)}</td>
                  <td className="tabular hidden px-3 py-3 text-right md:table-cell">{money(r.monthly_net)}</td>
                  <td className="hidden px-3 py-3 text-[13px] text-ink-2 lg:table-cell">{r.current ? formatDate(r.current.effective_from) : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {open && <SalaryDrawer row={open} onClose={() => setOpen(null)} />}
    </Card>
  )
}

const today = () => new Date().toISOString().slice(0, 10)

function SalaryDrawer({ row, onClose }: { row: SalaryRow; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const { can } = useAuth()
  const q = useQuery({ queryKey: ['payroll', 'salary', row.employee.id], queryFn: () => payApi.salary(row.employee.id) })
  const comps = useQuery({ queryKey: ['payroll', 'components'], queryFn: payApi.components })
  const d = q.data
  const [editing, setEditing] = useState(false)
  const [retId, setRetId] = useState<string | null>(null)
  const [retNote, setRetNote] = useState('')
  const remove = useMutation({
    mutationFn: (id: string) => payApi.deleteSalary(row.employee.id, id),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['payroll'] }); toast('good', 'Revision removed.') },
    onError: (e) => toast('bad', errText(e)),
  })
  const approveSal = useMutation({
    mutationFn: (id: string) => payApi.approveSalary(row.employee.id, id),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['payroll'] }); toast('good', 'Salary approved.') },
    onError: (e) => toast('bad', errText(e)),
  })
  const returnSal = useMutation({
    mutationFn: () => payApi.returnSalary(row.employee.id, retId!, retNote.trim()),
    onSuccess: async () => { setRetId(null); setRetNote(''); await qc.invalidateQueries({ queryKey: ['payroll'] }); toast('good', 'Salary returned to HR.') },
    onError: (e) => toast('bad', errText(e)),
  })
  const toggleNotPaid = useMutation({
    mutationFn: (val: boolean) => payApi.setNotPaid(row.employee.id, val),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['payroll'] }); toast('good', 'Updated payroll setting.') },
    onError: (e) => toast('bad', errText(e)),
  })
  const mayEdit = !!d?.can_edit && can('payroll.manage')
  return (
    <Drawer open onClose={onClose} title={row.employee.full_name} description={`${row.employee.employee_id}${row.employee.designation ? `, ${row.employee.designation.name}` : ''}`}
      footer={mayEdit && !editing && !d?.not_paid_through_payroll ? <Button onClick={() => setEditing(true)}>{d?.history.length ? 'Revise salary' : 'Set salary'}</Button> : undefined}>
      {q.isPending || comps.isPending ? <Skeleton className="h-80" /> : !d ? null : editing ? (
        <SalaryForm employeeId={row.employee.id} components={comps.data ?? []} current={d.history[0] ?? null} onDone={() => setEditing(false)} />
      ) : (
        <div className="flex flex-col gap-5">
          {!d.can_edit && <Banner kind="info">This is your own salary. Another person has to review or change it.</Banner>}
          {mayEdit && (
            <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-line px-4 py-3">
              <input type="checkbox" className="mt-1 size-[18px] accent-[var(--brand)]" checked={!!d.not_paid_through_payroll}
                disabled={toggleNotPaid.isPending} onChange={(e) => toggleNotPaid.mutate(e.target.checked)} />
              <span>
                <span className="block text-[13.5px] font-semibold">Not paid through payroll</span>
                <span className="block text-[12.5px] text-ink-3">Payroll skips this person (no salary record, no line, and no payslip).</span>
              </span>
            </label>
          )}
          {d.not_paid_through_payroll && !mayEdit && <Banner kind="info">Marked as not paid through payroll.</Banner>}
          {d.preview ? (
            <>
              <Issues items={d.preview.exceptions} />
              <Breakdown monthlyCtc={d.preview.monthly_ctc} lines={d.preview.lines} gross={d.preview.gross} employerCosts={d.preview.employer_costs}
                deductions={d.preview.deductions} net={d.preview.net} showFull={false} />
              <p className="-mt-2 text-[12.5px] text-ink-3">A full month with no unpaid days. Manual items show their usual monthly amount.</p>
            </>
          ) : <EmptyState icon={Wallet} title="No salary yet">Set their CTC to include them in payroll.</EmptyState>}
          {d.history.length > 0 && (
            <div>
              <h3 className="mb-2 text-[13.5px] font-bold">History</h3>
              <ul className="divide-y divide-line rounded-xl border border-line">
                {d.history.map((h) => (
                  <li key={h.id} className="flex flex-wrap items-center gap-3 px-4 py-2.5">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-semibold">{money(h.annual_ctc)} a year <span className="font-normal text-ink-3">· from {formatDate(h.effective_from)}</span></p>
                        {h.approval_status && (
                          <StatusPill tone={h.approval_status === 'approved' ? 'good' : h.approval_status === 'returned' ? 'bad' : 'attention'}>
                            {h.approval_status === 'approved' ? 'Approved' : h.approval_status === 'returned' ? 'Returned' : 'Waiting for approval'}
                          </StatusPill>
                        )}
                      </div>
                      <p className="text-[12.5px] text-ink-3">{[h.note, h.created_by && `by ${h.created_by}`, h.reviewed_by && `reviewed by ${h.reviewed_by}`, h.review_note && `Note: ${h.review_note}`, Object.keys(h.overrides).length && `${Object.keys(h.overrides).length} personal setting(s)`].filter(Boolean).join(' · ')}</p>
                    </div>
                    {h.can_approve && (
                      <div className="flex gap-2">
                        <Button size="sm" busy={approveSal.isPending} onClick={() => approveSal.mutate(h.id)}>Approve</Button>
                        <Button size="sm" variant="secondary" onClick={() => setRetId(h.id)}>Return</Button>
                      </div>
                    )}
                    {mayEdit && h.can_delete && <Button variant="ghost" size="icon" aria-label={`Remove the salary from ${formatDate(h.effective_from)}`} onClick={() => remove.mutate(h.id)}><Trash2 aria-hidden className="size-4" /></Button>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <Dialog open={retId !== null} onClose={() => setRetId(null)} title="Return salary change?" description="HR will need to revise it.">
            <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (retNote.trim().length >= 3) returnSal.mutate() }}>
              <TextField label="Note" value={retNote} onChange={(e) => setRetNote(e.target.value)} autoFocus placeholder="e.g. Confirm the effective date" />
              <div className="flex justify-end gap-2">
                <Button variant="secondary" onClick={() => setRetId(null)}>Cancel</Button>
                <Button type="submit" variant="danger" busy={returnSal.isPending} disabled={retNote.trim().length < 3}>Return</Button>
              </div>
            </form>
          </Dialog>
        </div>
      )}
    </Drawer>
  )
}

type Choice = 'default' | 'on' | 'off'

function SalaryForm({ employeeId, components, current, onDone }: {
  employeeId: string; components: SalaryComponent[]; current: { annual_ctc: string; overrides: Record<string, Override> } | null; onDone: () => void
}) {
  const qc = useQueryClient()
  const toast = useToast()
  const [ctc, setCtc] = useState(current ? String(Number(current.annual_ctc)) : '')
  const [from, setFrom] = useState(today())
  const [note, setNote] = useState('')
  const [ov, setOv] = useState<Record<string, { choice: Choice; value: string }>>(() => Object.fromEntries(components.map((c) => {
    const o = current?.overrides[c.id]
    return [c.id, { choice: o?.enabled === true ? 'on' : o?.enabled === false ? 'off' : 'default', value: o?.value != null ? String(Number(o.value)) : '' }]
  })))
  const [error, setError] = useState<string | null>(null)
  const overrides = Object.fromEntries(Object.entries(ov).filter(([, v]) => v.choice !== 'default' || v.value !== '').map(([k, v]) => [k, {
    enabled: v.choice === 'default' ? null : v.choice === 'on', value: v.value === '' ? null : Number(v.value),
  }]))
  const [debounced, setDebounced] = useState({ ctc, overrides })
  useEffect(() => { const t = setTimeout(() => setDebounced({ ctc, overrides }), 300); return () => clearTimeout(t) }, [ctc, JSON.stringify(overrides)]) // eslint-disable-line react-hooks/exhaustive-deps
  const pv = useQuery({ queryKey: ['payroll', 'preview', debounced], queryFn: () => payApi.preview(Number(debounced.ctc), debounced.overrides), enabled: Number(debounced.ctc) > 0 })
  const m = useMutation({
    mutationFn: () => payApi.addSalary(employeeId, { annual_ctc: Number(ctc), effective_from: from, overrides, note: note.trim() || null }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['payroll'] }); toast('good', 'Salary saved.'); onDone() },
    onError: (e) => setError(errText(e)),
  })
  const active = components.filter((c) => c.is_active)
  return (
    <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (!(Number(ctc) > 0)) setError('Enter the yearly CTC.'); else m.mutate() }}>
      <div className="grid grid-cols-2 gap-3">
        <TextField label="Yearly CTC (₹)" type="number" min={1} value={ctc} onChange={(e) => setCtc(e.target.value)} autoFocus
          hint={Number(ctc) > 0 ? `${money(Number(ctc) / 12)} a month` : undefined} />
        <TextField label="From" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
      </div>
      <TextField label="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Annual revision 2026" />
      <div>
        <h3 className="mb-1 text-[13.5px] font-bold">For this person</h3>
        <p className="mb-2 text-[12.5px] text-ink-3">Switch items on or off just for them, or give them a different amount or %. For items entered each month, set their usual amount.</p>
        <ul className="divide-y divide-line rounded-xl border border-line">
          {active.map((c) => {
            const o = ov[c.id] ?? { choice: 'default', value: '' }
            const on = o.choice === 'default' ? c.applies_by_default : o.choice === 'on'
            const takesValue = !['remainder', 'slab'].includes(c.method)
            return (
              <li key={c.id} className={cx('flex flex-wrap items-center gap-2 px-3 py-2', !on && 'opacity-60')}>
                <span className="min-w-0 flex-1 text-[14px]"><span className="font-semibold">{c.name}</span> <span className="text-[12px] text-ink-3">{c.basis}</span></span>
                {takesValue && on && (
                  <input aria-label={`${c.name}: their own ${c.method === 'fixed' || c.method === 'manual' ? 'amount' : 'percentage'}`} type="number" min={0}
                    placeholder={c.method === 'manual' ? 'Usual ₹' : c.method === 'fixed' ? '₹' : '%'} value={o.value}
                    onChange={(e) => setOv((x) => ({ ...x, [c.id]: { ...o, value: e.target.value } }))}
                    className="h-9 w-24 rounded-lg border border-line-2 bg-surface px-2 text-[13.5px] tabular outline-none focus:border-brand focus:ring-2 focus:ring-brand/15" />
                )}
                <select aria-label={`${c.name}: applies`} value={o.choice} onChange={(e) => setOv((x) => ({ ...x, [c.id]: { ...o, choice: e.target.value as Choice } }))}
                  className="h-9 cursor-pointer rounded-lg border border-line-2 bg-surface px-2 text-[13.5px] outline-none focus:border-brand">
                  <option value="default">{c.applies_by_default ? 'Default (on)' : 'Default (off)'}</option>
                  <option value="on">On</option>
                  <option value="off">Off</option>
                </select>
              </li>
            )
          })}
        </ul>
      </div>
      {pv.data && (
        <div className="rounded-2xl border border-line p-4">
          <h3 className="mb-3 text-[13.5px] font-bold">Preview, a full month</h3>
          <Issues items={pv.data.exceptions} />
          <div className="mt-2"><Breakdown monthlyCtc={pv.data.monthly_ctc} lines={pv.data.lines} gross={pv.data.gross} employerCosts={pv.data.employer_costs}
            deductions={pv.data.deductions} net={pv.data.net} showFull={false} /></div>
        </div>
      )}
      {error && <Banner kind="bad">{error}</Banner>}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone}>Cancel</Button>
        <Button type="submit" busy={m.isPending}>Save salary</Button>
      </div>
    </form>
  )
}
