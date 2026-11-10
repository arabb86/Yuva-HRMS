import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, CalendarDays, Download, Plus, Search, SlidersHorizontal } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import * as leaveApi from '@/api/leave'
import { ApiError, downloadFile } from '@/api/client'
import type { LeaveStatus } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, EmptyState, PageHeader, Segmented, Skeleton, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { MonthNav, thisMonth } from '@/features/attendance/shared'
import { NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { formatDate } from '@/lib/labels'
import { LeaveTypesSettings } from './Types'
import { ApplyDrawer, BalanceCards, LeaveCalendar, Ledger, RequestList, TypeDot, errText, num } from './shared'

function useParam(name: string, fallback: string): [string, (v: string) => void] {
  const [params, setParams] = useSearchParams()
  const value = params.get(name) || fallback
  return [value, (v) => { const n = new URLSearchParams(params); if (v && v !== fallback) n.set(name, v); else n.delete(name); setParams(n, { replace: true }) }]
}

/* ---------------------------------------------------------------- My leave */

export function MyLeavePage() {
  const q = useQuery({ queryKey: ['leave', 'mine'], queryFn: leaveApi.mine })
  const reqs = useQuery({ queryKey: ['leave', 'my-requests'], queryFn: leaveApi.myRequests })
  const ledger = useQuery({ queryKey: ['leave', 'my-ledger'], queryFn: leaveApi.myLedger })
  const [applying, setApplying] = useState(false)
  const [tab, setTab] = useState<'requests' | 'history'>('requests')
  const d = q.data
  return (
    <>
      <PageHeader title="My leave"
        description={d ? `Leave year ${formatDate(d.year_start)} – ${formatDate(d.year_end)}.` : 'Your balances and leave requests.'}
        actions={d?.can_apply && <Button onClick={() => setApplying(true)}><Plus aria-hidden className="size-[18px]" /> Apply for leave</Button>} />
      {q.isPending ? <Skeleton className="h-36 rounded-2xl" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner> : !d!.can_apply && !d!.balances.length ? (
        <Card><EmptyState icon={CalendarDays} title="Leave isn’t set up yet">HR hasn’t added any leave types. Once they do, your balances appear here.</EmptyState></Card>
      ) : (
        <div className="flex flex-col gap-6">
          <BalanceCards balances={d!.balances} />
          <Card className="p-6">
            <div className="mb-4">
              <Segmented label="Show" value={tab} onChange={setTab} options={[{ value: 'requests', label: 'My requests' }, { value: 'history', label: 'Balance history' }]} />
            </div>
            {tab === 'requests'
              ? reqs.isPending ? <Skeleton className="h-24" /> : <RequestList items={reqs.data ?? []} mine emptyText="No leave requests yet." />
              : ledger.isPending ? <Skeleton className="h-24" /> : <Ledger lines={ledger.data ?? []} />}
          </Card>
        </div>
      )}
      {d && <ApplyDrawer open={applying} onClose={() => setApplying(false)} balances={d.balances} />}
    </>
  )
}

/* ---------------------------------------------------------------- requests, calendar, balances (shared by team and HR) */

function Requests({ scope }: { scope: leaveApi.Scope }) {
  const [status, setStatus] = useParam('status', 'pending')
  const [q, setQ] = useState('')
  const r = useQuery({ queryKey: ['leave', 'requests', scope, status, q], queryFn: () => leaveApi.requests(status as LeaveStatus, scope, q) })
  return (
    <Card className="p-5">
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <Segmented label="Status" value={status} onChange={setStatus} options={[
          { value: 'pending', label: 'Waiting' }, { value: 'approved', label: 'Approved' }, { value: 'rejected', label: 'Rejected' }, { value: 'cancelled', label: 'Cancelled' },
        ]} />
        <div className="relative sm:w-60">
          <label htmlFor="lv-q" className="sr-only">Search</label>
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
          <input id="lv-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or Employee ID"
            className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
        </div>
      </div>
      {r.isPending ? <Skeleton className="h-32" /> : r.isError ? <Banner kind="bad">{errText(r.error, 'Couldn’t load.')}</Banner>
        : <RequestList items={r.data} showPerson emptyText={status === 'pending' ? 'Nothing waiting for you.' : 'Nothing here.'} />}
    </Card>
  )
}

function Calendar({ scope, base }: { scope: leaveApi.Scope; base: string }) {
  const [month, setMonth] = useParam('month', thisMonth())
  const navigate = useNavigate()
  const q = useQuery({ queryKey: ['leave', 'calendar', scope, month], queryFn: () => leaveApi.calendar(month, scope) })
  return (
    <Card className="p-5">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-[16px] font-bold">Who’s away</h2>
        <MonthNav month={month} onChange={setMonth} allowFuture />
      </div>
      {q.isPending ? <Skeleton className="h-48" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner>
        : !q.data.length ? <p className="text-[14px] text-ink-3">No one to show.</p>
          : <LeaveCalendar month={month} rows={q.data} onOpen={(id) => navigate(`${base}/${id}`)} />}
    </Card>
  )
}

function Balances({ scope, base }: { scope: leaveApi.Scope; base: string }) {
  const q = useQuery({ queryKey: ['leave', 'report', scope], queryFn: () => leaveApi.report(scope) })
  const navigate = useNavigate()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const types = new Map<string, { name: string; code: string; color: string }>()
  q.data?.forEach((r) => r.balances.forEach((b) => types.set(b.leave_type.id, b.leave_type)))
  const cols = [...types.entries()]
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4">
        <h2 className="text-[16px] font-bold">Balances this leave year</h2>
        <Button variant="secondary" busy={busy} onClick={async () => {
          setBusy(true)
          try { await downloadFile(leaveApi.reportCsvPath(scope), 'leave-balances.csv') } catch { toast('bad', 'Couldn’t download.') } finally { setBusy(false) }
        }}><Download aria-hidden className="size-4" /> Download CSV</Button>
      </div>
      {q.isPending ? <div className="p-5"><Skeleton className="h-40" /></div> : !q.data?.length ? <EmptyState icon={CalendarDays} title="No one to show" /> : !cols.length ? (
        <p className="p-5 text-[14px] text-ink-3">No leave types yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-left text-[14px]">
            <thead>
              <tr className="text-[12.5px] font-semibold text-ink-3">
                <th scope="col" className="px-5 pt-4 pb-2 font-semibold">Person</th>
                {cols.map(([id, t]) => <th key={id} scope="col" className="px-3 pt-4 pb-2 text-right font-semibold"><span className="inline-flex items-center gap-1.5"><TypeDot color={t.color} />{t.code}</span></th>)}
              </tr>
            </thead>
            <tbody>
              {q.data.map((r) => (
                <tr key={r.employee.id} onClick={() => navigate(`${base}/${r.employee.id}`)} className="cursor-pointer border-t border-line hover:bg-surface-2/60">
                  <td className="px-5 py-3"><span className="block font-semibold">{r.employee.full_name}</span><span className="tabular block text-[12.5px] text-ink-3">{r.employee.employee_id}</span></td>
                  {cols.map(([id]) => {
                    const b = r.balances.find((x) => x.leave_type.id === id)
                    return (
                      <td key={id} className="tabular px-3 py-3 text-right">
                        {b ? <><span className={cx('font-semibold', Number(b.available) < 0 && 'text-bad')}>{num(b.available)}</span>
                          <span className="block text-[12px] text-ink-3">{num(b.used)} used{Number(b.booked) ? `, ${num(b.booked)} waiting` : ''}</span></> : <span className="text-ink-3">—</span>}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

/* ---------------------------------------------------------------- Team leave (managers) */

export function TeamLeavePage() {
  const [tab, setTab] = useParam('view', 'requests')
  const s = useQuery({ queryKey: ['leave', 'summary', 'team'], queryFn: () => leaveApi.summary('team') })
  return (
    <>
      <PageHeader title="Team leave" description="Approve your team’s leave and see who’s away." />
      <div className="mb-5">
        <Segmented label="View" value={tab} onChange={setTab} options={[
          { value: 'requests', label: 'Requests', count: s.data?.pending }, { value: 'calendar', label: 'Calendar' }, { value: 'balances', label: 'Balances' },
        ]} />
      </div>
      {tab === 'calendar' ? <Calendar scope="team" base="/team/leave" /> : tab === 'balances' ? <Balances scope="team" base="/team/leave" /> : <Requests scope="team" />}
    </>
  )
}

/* ---------------------------------------------------------------- HR leave */

export function HrLeavePage() {
  const [tab, setTab] = useParam('view', 'requests')
  const s = useQuery({ queryKey: ['leave', 'summary', 'all'], queryFn: () => leaveApi.summary('all') })
  return (
    <>
      <PageHeader title="Leave" description="Requests from everyone, who’s away, balances, and your leave policy."
        actions={tab !== 'types' && <Button variant="secondary" onClick={() => setTab('types')}><SlidersHorizontal aria-hidden className="size-[18px]" /> Leave policy</Button>} />
      {tab !== 'types' && (
        <div className="mb-5 grid grid-cols-2 gap-3 sm:max-w-md">
          {([['Waiting for a decision', s.data?.pending], ['On leave today', s.data?.on_leave_today]] as const).map(([l, v]) => (
            <div key={l} className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
              <p className="text-[13px] font-medium text-ink-2">{l}</p>
              {s.isPending ? <Skeleton className="mt-2 h-7 w-12" /> : <p className={cx('tabular mt-1 text-[24px] leading-tight font-bold', l.startsWith('Waiting') && v ? 'text-attention' : '')}>{v ?? 0}</p>}
            </div>
          ))}
        </div>
      )}
      <div className="mb-5">
        <Segmented label="View" value={tab} onChange={setTab} options={[
          { value: 'requests', label: 'Requests', count: s.data?.pending }, { value: 'calendar', label: 'Calendar' },
          { value: 'balances', label: 'Balances' }, { value: 'types', label: 'Leave policy' },
        ]} />
      </div>
      {tab === 'calendar' ? <Calendar scope="all" base="/hr/leave" /> : tab === 'balances' ? <Balances scope="all" base="/hr/leave" />
        : tab === 'types' ? <LeaveTypesSettings /> : <Requests scope="all" />}
    </>
  )
}

/* ---------------------------------------------------------------- one person */

export function EmployeeLeavePage({ back }: { back: { to: string; label: string } }) {
  const { id = '' } = useParams()
  const q = useQuery({ queryKey: ['leave', 'employee', id], queryFn: () => leaveApi.employee(id) })
  const [adjusting, setAdjusting] = useState(false)
  const { can } = useAuth()
  if (q.isError && q.error instanceof ApiError && q.error.status === 404) return <NotFound />
  const d = q.data
  return (
    <div className="flex flex-col gap-6">
      <Link to={back.to} className="-mb-2 inline-flex items-center gap-1.5 self-start text-[14px] font-semibold text-ink-2 hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> {back.label}
      </Link>
      <Card className="p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
          {d ? <Avatar name={d.employee.full_name} seed={d.employee.employee_id} size={56} /> : <Skeleton className="size-14 rounded-full" />}
          <div className="flex-1">
            <h1 className="text-[24px] leading-tight font-bold tracking-[-0.02em]">{d?.employee.full_name ?? '…'}</h1>
            <p className="text-ink-2"><span className="tabular font-semibold">{d?.employee.employee_id}</span>{d?.employee.designation && `, ${d.employee.designation.name}`}</p>
          </div>
          {d?.can_adjust && can('leave.manage') && <Button variant="secondary" onClick={() => setAdjusting(true)}>Adjust balance</Button>}
        </div>
      </Card>
      {q.isPending ? <Skeleton className="h-64 rounded-2xl" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner> : (
        <>
          <BalanceCards balances={d!.balances} />
          <Card className="p-6">
            <h2 className="mb-4 text-[17px] font-bold">Leave this year</h2>
            <RequestList items={d!.requests} emptyText="No leave this leave year." />
          </Card>
          <Card className="p-6">
            <h2 className="mb-4 text-[17px] font-bold">Balance history</h2>
            <Ledger lines={d!.ledger} />
          </Card>
        </>
      )}
      {adjusting && d && <AdjustDialog employeeId={id} name={d.employee.full_name} balances={d.balances} onClose={() => setAdjusting(false)} />}
    </div>
  )
}

function AdjustDialog({ employeeId, name, balances, onClose }: { employeeId: string; name: string; balances: leaveApi.LeaveBalance[]; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [typeId, setTypeId] = useState(balances[0]?.leave_type.id ?? '')
  const [dir, setDir] = useState<'add' | 'remove'>('add')
  const [amount, setAmount] = useState('1')
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => leaveApi.adjust(employeeId, { leave_type_id: typeId, days: (dir === 'add' ? 1 : -1) * Number(amount), note: note.trim() }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['leave'] }); toast('good', 'Balance adjusted.'); onClose() },
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title={`Adjust ${name.split(' ')[0]}’s balance`} description="Recorded in their balance history with your name and reason.">
      <form className="flex flex-col gap-4" onSubmit={(e) => {
        e.preventDefault()
        if (!(Number(amount) > 0)) setError('Enter the number of days.'); else if (note.trim().length < 3) setError('Add a reason.'); else m.mutate()
      }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <div className="flex flex-col gap-1.5">
          <label htmlFor="adj-type" className="text-[13.5px] font-semibold">Leave type</label>
          <select id="adj-type" value={typeId} onChange={(e) => setTypeId(e.target.value)}
            className="h-11 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
            {balances.map((b) => <option key={b.leave_type.id} value={b.leave_type.id}>{b.leave_type.name} (now {num(b.balance)})</option>)}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-4">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="adj-dir" className="text-[13.5px] font-semibold">Change</label>
            <select id="adj-dir" value={dir} onChange={(e) => setDir(e.target.value as 'add' | 'remove')}
              className="h-11 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
              <option value="add">Add days</option><option value="remove">Remove days</option>
            </select>
          </div>
          <TextField label="Days" type="number" min={0.5} step={0.5} value={amount} onChange={(e) => setAmount(e.target.value)} />
        </div>
        <TextField label="Reason" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Comp-off for working on Sunday 8 Nov" />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>Save</Button>
        </div>
      </form>
    </Dialog>
  )
}
