import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, ArrowLeft, Banknote, CheckCircle2, Download, FileText, Lock, PlayCircle, RefreshCw, RotateCcw, Trash2 } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import * as payApi from '@/api/payroll'
import { ApiError, downloadFile } from '@/api/client'
import type { PayLine, RunDetail } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, Drawer, EmptyState, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { formatDateTime, timeAgo } from '@/lib/format'
import { Breakdown, Issues, errText, money, monthKey, monthName, num } from './shared'

const lastMonth = () => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}` }
const thisMonth = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}` }

export function Runs() {
  const { can } = useAuth()
  const q = useQuery({ queryKey: ['payroll', 'runs'], queryFn: payApi.runs })
  const navigate = useNavigate()
  const toast = useToast()
  const [month, setMonth] = useState(lastMonth())
  const start = useMutation({
    mutationFn: () => payApi.startRun(month),
    onSuccess: (r) => navigate(`/hr/payroll/${monthKey(r.month)}`),
    onError: (e) => { if (e instanceof ApiError && e.code === 'run_exists') navigate(`/hr/payroll/${month}`); else toast('bad', errText(e)) },
  })
  return (
    <div className="flex flex-col gap-6">
      {can('payroll.manage') && (
        <Card className="p-5">
          <form className="flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={(e) => { e.preventDefault(); start.mutate() }}>
            <div className="sm:w-56"><TextField label="Month" type="month" max={thisMonth()} value={month} onChange={(e) => setMonth(e.target.value)} /></div>
            <Button type="submit" busy={start.isPending}><PlayCircle aria-hidden className="size-[18px]" /> Start payroll</Button>
            <p className="text-[13px] text-ink-3 sm:ml-2">Works out everyone’s pay from their salary, unpaid leave and joining or leaving dates. Nothing is final until you finalise it.</p>
          </form>
        </Card>
      )}
      <Card>
        {q.isPending ? <div className="p-5"><Skeleton className="h-32" /></div> : !q.data?.length ? (
          <EmptyState icon={Banknote} title="No payroll yet">Start with last month once salaries and components are set up.</EmptyState>
        ) : (
          <ul className="divide-y divide-line">
            {q.data.map((r) => (
              <li key={r.id}>
                <Link to={`/hr/payroll/${monthKey(r.month)}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-4 hover:bg-surface-2/60">
                  <span className="w-40 font-semibold">{monthName(r.month)}</span>
                  <StatusPill tone={r.status === 'finalized' ? 'good' : 'attention'}>{r.status === 'finalized' ? (r.version > 1 ? `Finalised (v${r.version})` : 'Finalised') : (r.version ? 'Reopened' : 'Being prepared')}</StatusPill>
                  <span className="text-[13.5px] text-ink-2">{r.totals.people} {r.totals.people === 1 ? 'person' : 'people'}</span>
                  {r.totals.blocking > 0 && <span className="inline-flex items-center gap-1 text-[13px] font-semibold text-bad"><AlertTriangle aria-hidden className="size-3.5" />{r.totals.blocking} to fix</span>}
                  <span className="tabular ml-auto text-[15px] font-bold">{money(r.totals.net)} <span className="text-[12.5px] font-normal text-ink-3">net</span></span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}

/* ---------------------------------------------------------------- one month */

export function RunPage() {
  const { month = '' } = useParams()
  const { can } = useAuth()
  const manage = can('payroll.manage')
  const qc = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const q = useQuery({ queryKey: ['payroll', 'run', month], queryFn: () => payApi.run(month) })
  const [line, setLine] = useState<PayLine | null>(null)
  const [dialog, setDialog] = useState<'finalize' | 'reopen' | 'delete' | null>(null)
  const set = (r: RunDetail) => { qc.setQueryData(['payroll', 'run', month], r); qc.invalidateQueries({ queryKey: ['payroll', 'runs'] }) }
  const recalc = useMutation({ mutationFn: () => payApi.recalculate(month), onSuccess: (r) => { set(r); toast('good', 'Recalculated with the latest salaries and leave.') }, onError: (e) => toast('bad', errText(e)) })
  const [dl, setDl] = useState<string | null>(null)
  const download = async (path: string, name: string) => {
    setDl(name)
    try { await downloadFile(path, name) } catch { toast('bad', 'Couldn’t download.') } finally { setDl(null) }
  }
  if (q.isError && q.error instanceof ApiError && q.error.status === 404) return <NotFound />
  const r = q.data
  const t = r?.totals
  return (
    <div className="flex flex-col gap-6">
      <Link to="/hr/payroll" className="-mb-2 inline-flex items-center gap-1.5 self-start text-[14px] font-semibold text-ink-2 hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> Payroll
      </Link>
      {!r ? <Skeleton className="h-80 rounded-2xl" /> : (
        <>
          <Card className="p-6">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-center">
              <div className="flex-1">
                <div className="flex flex-wrap items-center gap-2.5">
                  <h1 className="text-[26px] leading-tight font-bold tracking-[-0.02em]">{monthName(r.month)}</h1>
                  <StatusPill tone={r.status === 'finalized' ? 'good' : 'attention'}>{r.status === 'finalized' ? 'Finalised' : r.version ? 'Reopened' : 'Being prepared'}</StatusPill>
                  {r.version > 1 && <Tag>Version {r.version}</Tag>}
                </div>
                <p className="mt-1 text-[13.5px] text-ink-3">
                  {r.status === 'finalized' ? <>Finalised by {r.finalized_by}, {r.finalized_at && formatDateTime(r.finalized_at)}. Payslips are released.</>
                    : <>Unpaid days on a {r.settings.lop_basis === 'working' ? 'working-day' : 'calendar-day'} basis{r.settings.absent_as_unpaid ? ', absences counted' : ''}.</>}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" busy={dl === `payroll-${month}.csv`} onClick={() => download(payApi.registerPath(month), `payroll-${month}.csv`)}><Download aria-hidden className="size-4" /> Register</Button>
                {r.status === 'finalized' && manage && <Button variant="secondary" busy={dl === `bank-transfer-${month}.csv`} onClick={() => download(payApi.bankPath(month), `bank-transfer-${month}.csv`)}><Banknote aria-hidden className="size-4" /> Bank file</Button>}
                {manage && r.can_edit && <Button variant="secondary" busy={recalc.isPending} onClick={() => recalc.mutate()}><RefreshCw aria-hidden className="size-4" /> Recalculate</Button>}
                {manage && r.can_edit && r.version === 0 && <Button variant="ghost" size="icon" aria-label="Delete this draft" onClick={() => setDialog('delete')}><Trash2 aria-hidden className="size-4" /></Button>}
                {manage && r.can_edit && <Button disabled={!r.can_finalize} onClick={() => setDialog('finalize')}><Lock aria-hidden className="size-4" /> Finalise</Button>}
                {manage && r.can_reopen && <Button variant="secondary" onClick={() => setDialog('reopen')}><RotateCcw aria-hidden className="size-4" /> Reopen</Button>}
              </div>
            </div>
            <dl className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
              {([['People paid', String(t!.people) + (t!.on_hold ? ` (+${t!.on_hold} on hold)` : '')], ['Total CTC', money(t!.ctc)],
                ['Employer contributions', money(t!.employer_costs)], ['Gross', money(t!.gross)], ['Deductions', money(t!.deductions)], ['Net pay', money(t!.net)]] as const).map(([l, v]) => (
                <div key={l} className={cx('rounded-xl px-4 py-3', l === 'Net pay' ? 'bg-brand-soft' : 'bg-surface-2')}>
                  <dt className="text-[12.5px] font-medium text-ink-2">{l}</dt>
                  <dd className="tabular mt-0.5 text-[18px] leading-tight font-bold">{v}</dd>
                </div>
              ))}
            </dl>
            {t!.blocking > 0 && <div className="mt-4"><Banner kind="bad" title={`${t!.blocking} ${t!.blocking === 1 ? 'person needs' : 'people need'} fixing before you can finalise`}>Open the lines marked in red, or put them on hold for this month.</Banner></div>}
            {r.not_included.length > 0 && (
              <div className="mt-3"><Banner kind="attention" title="Not included: no salary set">{r.not_included.map((p) => p.full_name).join(', ')}. Set their salary, then recalculate.</Banner></div>
            )}
          </Card>

          <Card>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[14px] md:min-w-[820px]">
                <thead>
                  <tr className="text-[12.5px] font-semibold text-ink-3">
                    <th scope="col" className="px-5 pt-4 pb-2 font-semibold">Person</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 text-right font-semibold md:table-cell">Paid days</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 text-right font-semibold md:table-cell">Gross</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 text-right font-semibold md:table-cell">Deductions</th>
                    <th scope="col" className="px-3 pt-4 pb-2 text-right font-semibold">Net pay</th>
                  </tr>
                </thead>
                <tbody>
                  {r.lines.map((x) => {
                    const block = x.exceptions.some((e) => e.level === 'block')
                    const warn = x.exceptions.some((e) => e.level === 'warn')
                    return (
                      <tr key={x.id} onClick={() => setLine(x)} className={cx('cursor-pointer border-t border-line hover:bg-surface-2/60', x.on_hold && 'opacity-60')}>
                        <td className="px-5 py-3">
                          <span className="flex items-center gap-3">
                            <Avatar name={x.employee.full_name} seed={x.employee.employee_id} />
                            <span className="min-w-0">
                              <span className="flex flex-wrap items-center gap-1.5 font-semibold">{x.employee.full_name}
                                {x.on_hold && <Tag>On hold</Tag>}
                                {!x.on_hold && block && <span className="inline-flex items-center gap-1 text-[12.5px] text-bad"><AlertTriangle aria-hidden className="size-3.5" />Fix</span>}
                                {!x.on_hold && !block && warn && <span className="inline-flex items-center gap-1 text-[12.5px] text-attention"><AlertTriangle aria-hidden className="size-3.5" />Check</span>}
                              </span>
                              <span className="tabular block text-[12.5px] text-ink-3">
                                {x.employee.employee_id} · {money(x.annual_ctc)} CTC
                                {x.late_count > 0 && ` · ${x.late_count} late (${num(x.late_penalty_days)}d penalty)`}
                              </span>
                            </span>
                          </span>
                        </td>
                        <td className="tabular hidden px-3 py-3 text-right md:table-cell">{num(x.paid_days)}<span className="text-ink-3">/{num(x.period_days)}</span></td>
                        <td className="tabular hidden px-3 py-3 text-right md:table-cell">{money(x.gross)}</td>
                        <td className="tabular hidden px-3 py-3 text-right md:table-cell">{money(x.deductions)}</td>
                        <td className="tabular px-3 py-3 text-right font-bold">{money(x.net)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          {r.events.length > 0 && (
            <Card className="p-5">
              <h2 className="mb-2 text-[15px] font-bold">History</h2>
              <ul className="flex flex-col gap-1 text-[13.5px] text-ink-2">
                {r.events.map((e, i) => <li key={i}><span className="capitalize">{e.action}</span>{e.by && ` by ${e.by}`}, {timeAgo(e.at)}{e.note && <span className="text-ink-3">: {e.note}</span>}</li>)}
              </ul>
            </Card>
          )}

          {line && <LineDrawer run={r} line={r.lines.find((x) => x.id === line.id) ?? line} onClose={() => setLine(null)} onSaved={set} />}
          {dialog === 'finalize' && <FinalizeDialog run={r} onClose={() => setDialog(null)} onDone={(x) => { set(x); setDialog(null); toast('good', 'Finalised. Payslips are released and everyone’s been emailed.') }} />}
          {dialog === 'reopen' && <ReopenDialog month={month} onClose={() => setDialog(null)} onDone={(x) => { set(x); setDialog(null); toast('good', 'Reopened. Payslips already released stay until you finalise again.') }} />}
          <Dialog open={dialog === 'delete'} onClose={() => setDialog(null)} title={`Delete the ${monthName(r.month)} draft?`} description="Nothing has been released. You can start the month again.">
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setDialog(null)}>Keep it</Button>
              <Button variant="danger" onClick={async () => { try { await payApi.deleteRun(month); await qc.invalidateQueries({ queryKey: ['payroll'] }); navigate('/hr/payroll') } catch (e) { toast('bad', errText(e)) } }}>Delete</Button>
            </div>
          </Dialog>
        </>
      )}
    </div>
  )
}

function LineDrawer({ run, line, onClose, onSaved }: { run: RunDetail; line: PayLine; onClose: () => void; onSaved: (r: RunDetail) => void }) {
  const toast = useToast()
  const { can } = useAuth()
  const editable = line.can_edit && can('payroll.manage')
  const [manual, setManual] = useState<Record<string, string>>(() => Object.fromEntries(run.manual_components.map((c) => [c.id, line.manual[c.id] ? String(Number(line.manual[c.id])) : ''])))
  const [extra, setExtra] = useState(String(Number(line.extra_unpaid_days)))
  const [hold, setHold] = useState(line.on_hold)
  const [note, setNote] = useState(line.note ?? '')
  const [rmReason, setRmReason] = useState('')
  const m = useMutation({
    mutationFn: () => payApi.updateLine(month(run), line.id, {
      manual: Object.fromEntries(Object.entries(manual).filter(([, v]) => Number(v) > 0).map(([k, v]) => [k, Number(v)])),
      extra_unpaid_days: Number(extra) || 0, on_hold: hold, note: note.trim() || null,
    }),
    onSuccess: (r) => { onSaved(r); toast('good', 'Saved and recalculated.') },
    onError: (e) => toast('bad', errText(e)),
  })
  const rmAuto = useMutation({
    mutationFn: () => payApi.removeAutoUnpaid(month(run), line.id, { reason: rmReason.trim() }),
    onSuccess: (r) => { setRmReason(''); onSaved(r); toast('good', 'Auto-counted unpaid days removed and recalculated.') },
    onError: (e) => toast('bad', errText(e)),
  })
  const unpaid = Number(line.leave_unpaid_days) + Number(line.extra_unpaid_days)
  return (
    <Drawer open onClose={onClose} title={line.employee.full_name}
      description={`${line.employee.employee_id} · ${monthName(run.month)} · paid ${num(line.paid_days)} of ${num(line.period_days)} days${unpaid ? ` (${num(unpaid)} unpaid)` : ''}`}
      footer={<>
        {run.status === 'finalized' && <Button variant="secondary" onClick={async () => { try { await downloadFile(payApi.employeePdfPath(line.employee.id, monthKey(run.month)), `payslip-${line.employee.employee_id}-${monthKey(run.month)}.pdf`) } catch { toast('bad', 'No payslip was released for this person.') } }}><FileText aria-hidden className="size-4" /> Payslip PDF</Button>}
        {editable && <Button busy={m.isPending} onClick={() => m.mutate()}>Save and recalculate</Button>}
      </>}>
      <div className="flex flex-col gap-5">
        {!line.can_edit && run.status === 'draft' && <Banner kind="info">This is your own pay. Another HR admin has to change it.</Banner>}
        <Issues items={line.exceptions} />
        {editable && (
          <div className="flex flex-col gap-3 rounded-2xl border border-line p-4">
            <h3 className="text-[13.5px] font-bold">This month</h3>
            {run.manual_components.map((c) => (
              <TextField key={c.id} label={`${c.name} (₹)`} type="number" min={0} value={manual[c.id] ?? ''} onChange={(e) => setManual((x) => ({ ...x, [c.id]: e.target.value }))}
                hint={c.kind === 'deduction' ? 'A deduction' : 'An earning'} />
            ))}
            <TextField label="Extra unpaid days" type="number" min={0} step={0.5} value={extra} onChange={(e) => setExtra(e.target.value)}
              hint={`Unpaid days counted: ${num(line.leave_unpaid_days)}${line.late_count > 0 ? ` (includes ${num(line.late_penalty_days)}d from ${line.late_count} late marks)` : ''}.`} />
            {Number(line.auto_unpaid_days) > Number(line.auto_unpaid_removed_days) && (
              <div className="flex flex-col gap-2 rounded-xl bg-surface-2 p-3">
                <p className="text-[12.5px] font-medium text-ink-2">
                  Auto-counted unpaid days (absent / late penalty): <strong className="text-ink">{num(Number(line.auto_unpaid_days) - Number(line.auto_unpaid_removed_days))}</strong>
                </p>
                <TextField label="Reason to remove auto-counted unpaid days" value={rmReason} onChange={(e) => setRmReason(e.target.value)} placeholder="e.g. Approved exception" />
                <Button variant="secondary" size="sm" disabled={rmReason.trim().length < 3} busy={rmAuto.isPending} onClick={() => rmAuto.mutate()}>
                  Remove auto-counted unpaid days
                </Button>
              </div>
            )}
            {Number(line.auto_unpaid_removed_days) > 0 && (
              <p className="text-[12.5px] text-ink-3">
                Removed {num(line.auto_unpaid_removed_days)} auto-counted unpaid day(s){line.auto_unpaid_remove_reason ? `: ${line.auto_unpaid_remove_reason}` : ''}.
              </p>
            )}
            <TextField label="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
            <label className="flex cursor-pointer items-start gap-3">
              <input type="checkbox" className="mt-1 size-[18px] accent-[var(--brand)]" checked={hold} onChange={(e) => setHold(e.target.checked)} />
              <span><span className="block font-semibold">Hold this month</span><span className="block text-[13px] text-ink-3">Not paid and no payslip released in this run.</span></span>
            </label>
          </div>
        )}
        <Breakdown monthlyCtc={line.monthly_ctc} lines={line.breakdown} gross={line.gross} employerCosts={line.employer_costs} deductions={line.deductions} net={line.net} />
      </div>
    </Drawer>
  )
}

const month = (r: RunDetail) => monthKey(r.month)

function FinalizeDialog({ run, onClose, onDone }: { run: RunDetail; onClose: () => void; onDone: (r: RunDetail) => void }) {
  const toast = useToast()
  const m = useMutation({ mutationFn: () => payApi.finalize(month(run)), onSuccess: onDone, onError: (e) => toast('bad', errText(e)) })
  return (
    <Dialog open onClose={onClose} title={`Finalise ${monthName(run.month)}?`}
      description="The month is locked and payslips are released to everyone being paid, with an email to each.">
      <div className="flex flex-col gap-4">
        <dl className="grid grid-cols-2 gap-3 text-[14px]">
          <div className="rounded-xl bg-surface-2 px-4 py-3"><dt className="text-ink-2">People paid</dt><dd className="text-[18px] font-bold">{run.totals.people}</dd></div>
          <div className="rounded-xl bg-brand-soft px-4 py-3"><dt className="text-ink-2">Net pay</dt><dd className="tabular text-[18px] font-bold">{money(run.totals.net)}</dd></div>
        </dl>
        {run.totals.warnings > 0 && <Banner kind="attention">{run.totals.warnings} {run.totals.warnings === 1 ? 'person has' : 'people have'} something to check (for example no bank account). You can still finalise.</Banner>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Not yet</Button>
          <Button busy={m.isPending} onClick={() => m.mutate()}><CheckCircle2 aria-hidden className="size-4" /> Finalise and release</Button>
        </div>
      </div>
    </Dialog>
  )
}

function ReopenDialog({ month: m0, onClose, onDone }: { month: string; onClose: () => void; onDone: (r: RunDetail) => void }) {
  const toast = useToast()
  const [reason, setReason] = useState('')
  const m = useMutation({ mutationFn: () => payApi.reopen(m0, reason.trim()), onSuccess: onDone, onError: (e) => toast('bad', errText(e)) })
  return (
    <Dialog open onClose={onClose} title="Reopen this month?" description="For a correction. The original numbers are kept, and finalising again releases corrected payslips.">
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (reason.trim().length >= 3) m.mutate() }}>
        <TextField label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} autoFocus placeholder="e.g. Bonus for Esha was entered wrongly" />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="danger" busy={m.isPending} disabled={reason.trim().length < 3}>Reopen</Button>
        </div>
      </form>
    </Dialog>
  )
}
