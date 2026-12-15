import { useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft, CalendarClock, CheckCircle2, CircleCheck, CircleDashed, ClipboardList, DoorOpen, Eye, FileBadge, Mail, MoreHorizontal, Pencil, Plus, Power, PowerOff,
  RefreshCw, Search, Send, Undo2, UserMinus, XCircle,
} from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import * as empApi from '@/api/employees'
import * as offApi from '@/api/offboarding'
import { ApiError } from '@/api/client'
import type { EmployeeDetail, ExitCase, ExitChecklistItem, ExitListItem, ExitTemplateItem, ExitType, OwnerRole } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, Drawer, EmptyState, Menu, PageHeader, Segmented, Skeleton, StatusPill, Tag, TextField, type MenuItem } from '@/components/ui'
import { useToast } from '@/components/toast'
import { FileViewer, type ViewedFile } from '@/components/FileViewer'
import { useAuth } from '@/features/auth/AuthProvider'
import { NoAccess, NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { formatDateTime, timeAgo } from '@/lib/format'
import { EXIT_STATUS, EXIT_TYPES, daysLeftLabel, formatDate } from '@/lib/labels'

const addDays = (iso: string, days: number) => {
  const d = new Date(`${iso}T00:00:00`)
  d.setDate(d.getDate() + days)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const today = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const errText = (e: unknown, fallback = 'That didn’t work.') =>
  e instanceof ApiError ? (e.code === 'validation_error' ? e.message : Object.values(e.details ?? {})[0] ?? e.message) : fallback

const selectCls = 'h-11 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'
const areaCls = 'min-h-24 w-full rounded-[10px] border border-line-2 bg-surface px-3.5 py-2.5 text-[14.5px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'

function useExitCache() {
  const qc = useQueryClient()
  return async (c: ExitCase) => {
    qc.setQueryData(['exit', c.id], c)
    qc.setQueryData(['exit', 'employee', c.employee.id], c)
    await Promise.all([
      qc.invalidateQueries({ queryKey: ['exits'] }),
      qc.invalidateQueries({ queryKey: ['employee', c.employee.id] }),
      qc.invalidateQueries({ queryKey: ['employees'] }),
      qc.invalidateQueries({ queryKey: ['team'] }),
      qc.invalidateQueries({ queryKey: ['my-exit'] }),
    ])
  }
}

function Progress({ done, total }: { done: number; total: number }) {
  if (!total) return <span className="text-[13px] text-ink-3">Not started</span>
  const pct = Math.round((done / total) * 100)
  return (
    <div className="flex items-center gap-2.5" title={`${done} of ${total} tasks done`}>
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-surface-3">
        <div className={cx('h-full rounded-full', done === total ? 'bg-good' : 'bg-brand')} style={{ width: `${pct}%` }} />
      </div>
      <span className="tabular text-[13px] text-ink-3">{done}/{total}</span>
    </div>
  )
}

/* ---------------------------------------------------------------- list */

type Tab = 'requested' | 'scheduled' | 'letters' | 'completed' | 'cancelled'

export function OffboardingListPage() {
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'settings' ? 'settings' : 'people'
  const tab = (params.get('status') || 'requested') as Tab
  const [q, setQ] = useState('')
  const [starting, setStarting] = useState(false)
  const navigate = useNavigate()
  const summary = useQuery({ queryKey: ['exits', 'summary'], queryFn: offApi.summary })
  const list = useQuery({ queryKey: ['exits', 'list', tab], queryFn: () => offApi.list(tab), enabled: view === 'people' })
  const set = (k: string, v: string) => { const n = new URLSearchParams(params); if (v) n.set(k, v); else n.delete(k); setParams(n, { replace: true }) }
  const s = summary.data
  const rows = (list.data ?? []).filter((e) => {
    const t = q.trim().toLowerCase()
    return !t || e.employee.full_name.toLowerCase().includes(t) || e.employee.employee_id.toLowerCase().includes(t)
  })
  const empty: Record<Tab, [string, string]> = {
    requested: ['No resignations to review', 'When someone submits their resignation, it appears here for you to accept.'],
    scheduled: ['No one is leaving', 'People with an agreed last working day appear here until they leave.'],
    letters: ['No letters to send', 'From their last working day, people whose relieving and experience letter hasn’t been released appear here.'],
    completed: ['No one has left yet', 'People appear here after their last working day.'],
    cancelled: ['Nothing cancelled', 'Withdrawn resignations and cancelled exits appear here.'],
  }

  return (
    <>
      <PageHeader
        title="Offboarding"
        description="Resignations and exits, the leaving checklist, and switching off access after the last day."
        actions={<Button onClick={() => setStarting(true)}><UserMinus aria-hidden className="size-[18px]" /> Start an exit</Button>}
      />
      <div className="mb-5">
        <Segmented label="View" value={view} onChange={(v) => set('view', v === 'people' ? '' : v)}
          options={[{ value: 'people', label: 'People leaving' }, { value: 'settings', label: 'Exit checklist' }]} />
      </div>

      {view === 'settings' ? <TemplateSettings /> : (
        <Card>
          <div className="flex flex-col gap-3 border-b border-line p-4 xl:flex-row xl:items-center xl:justify-between">
            <Segmented<Tab>
              label="Filter by status"
              value={tab}
              onChange={(v) => set('status', v === 'requested' ? '' : v)}
              options={[
                { value: 'requested', label: 'To review', count: s?.requested },
                { value: 'scheduled', label: 'Leaving', count: s?.scheduled },
                { value: 'letters', label: 'Letter to send', count: s?.letters_to_release },
                { value: 'completed', label: 'Left' },
                { value: 'cancelled', label: 'Cancelled' },
              ]}
            />
            <div className="relative xl:w-64">
              <label htmlFor="off-search" className="sr-only">Search</label>
              <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
              <input id="off-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or Employee ID"
                className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
            </div>
          </div>
          {list.isPending ? (
            <div className="flex flex-col gap-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
          ) : list.isError ? (
            <div className="p-5"><Banner kind="bad">{errText(list.error, 'Couldn’t load.')}</Banner></div>
          ) : rows.length === 0 ? (
            <EmptyState icon={DoorOpen} title={q ? 'No one matches' : empty[tab][0]}>{q ? 'Try another name.' : empty[tab][1]}</EmptyState>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[14.5px] md:min-w-[820px]">
                <thead>
                  <tr className="text-[12.5px] font-semibold text-ink-3">
                    <th scope="col" className="px-5 pt-4 pb-2 font-semibold">Person</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">Type</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">{tab === 'requested' ? 'Asked for' : 'Last working day'}</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold lg:table-cell">{tab === 'requested' ? 'Submitted' : 'Checklist'}</th>
                  </tr>
                </thead>
                <tbody>{rows.map((e) => <Row key={e.id} e={e} onOpen={() => navigate(`/hr/offboarding/${e.id}`)} />)}</tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      <StartExitDrawer open={starting} onClose={() => setStarting(false)} onStarted={(c) => { setStarting(false); navigate(`/hr/offboarding/${c.id}`) }} />
    </>
  )
}

function Row({ e, onOpen }: { e: ExitListItem; onOpen: () => void }) {
  const st = EXIT_STATUS[e.status]
  const day = e.status === 'requested' ? e.requested_last_day : e.last_working_day
  const soon = e.status === 'scheduled' && e.days_left !== null && e.days_left <= 7
  return (
    <tr onClick={onOpen} className="cursor-pointer border-t border-line transition-colors hover:bg-surface-2/60">
      <td className="px-5 py-3.5">
        <Link to={`/hr/offboarding/${e.id}`} onClick={(ev) => ev.stopPropagation()} className="flex items-center gap-3">
          <Avatar name={e.employee.full_name} seed={e.employee.employee_id} />
          <span className="min-w-0">
            <span className="block truncate font-semibold">{e.employee.full_name}</span>
            <span className="block truncate text-[13px] text-ink-3"><span className="tabular">{e.employee.employee_id}</span>{e.employee.designation && `, ${e.employee.designation.name}`}</span>
          </span>
        </Link>
        <p className="mt-1 ml-12 text-[13px] text-ink-2 md:hidden">{EXIT_TYPES[e.exit_type]}, {formatDate(day)}</p>
      </td>
      <td className="hidden px-3 py-3.5 md:table-cell">
        <div className="flex flex-col items-start gap-1">
          <span className="font-medium">{EXIT_TYPES[e.exit_type]}</span>
          {e.status !== 'requested' && <StatusPill tone={st.tone}>{st.label}</StatusPill>}
        </div>
      </td>
      <td className="hidden px-3 py-3.5 text-[13.5px] whitespace-nowrap md:table-cell">
        <span className={cx('font-medium', soon && 'text-attention')}>{formatDate(day)}</span>
        {e.status === 'scheduled' && <span className={cx('block text-[12.5px]', soon ? 'font-semibold text-attention' : 'text-ink-3')}>{daysLeftLabel(e.days_left)}</span>}
      </td>
      <td className="hidden px-3 py-3.5 text-[13.5px] text-ink-2 lg:table-cell">
        {e.status === 'requested' ? timeAgo(e.created_at) : <Progress done={e.progress_done} total={e.progress_total} />}
      </td>
    </tr>
  )
}

/* ---------------------------------------------------------------- start an exit */

export function StartExitDrawer({ open, onClose, onStarted, employee }: {
  open: boolean; onClose: () => void; onStarted: (c: ExitCase) => void; employee?: EmployeeDetail
}) {
  const people = useQuery({
    queryKey: ['employees', 'all-active'], queryFn: () => empApi.listEmployees({ status: 'active', sort: 'name', page_size: 100 }),
    staleTime: 30_000, enabled: open && !employee,
  })
  const cache = useExitCache()
  const toast = useToast()
  const blank = { employee_id: employee?.id ?? '', exit_type: 'resignation' as ExitType, last_working_day: '', notice_given_on: today(), reason: '' }
  const [v, setV] = useState(blank)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const close = () => { setV(blank); setErrors({}); setFormError(null); onClose() }
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => { setV({ ...v, [k]: e.target.value }); setErrors({ ...errors, [k]: '' }) }
  const save = useMutation({
    mutationFn: () => offApi.start({ employee_id: v.employee_id, exit_type: v.exit_type, last_working_day: v.last_working_day,
      notice_given_on: v.notice_given_on || null, reason: v.reason.trim() || null }),
    onSuccess: async (c) => {
      await cache(c)
      toast('good', `Exit started for ${c.employee.full_name}. Their last working day is ${formatDate(c.last_working_day)}.`)
      setV(blank)
      onStarted(c)
    },
    onError: (e) => {
      if (e instanceof ApiError && Object.keys(e.details ?? {}).length) setErrors(e.details as Record<string, string>)
      else setFormError(errText(e))
    },
  })
  const submit = () => {
    const errs: Record<string, string> = {}
    if (!v.employee_id) errs.employee_id = 'Choose who is leaving.'
    if (!v.last_working_day) errs.last_working_day = 'Choose their last working day.'
    setErrors(errs)
    if (!Object.keys(errs).length) save.mutate()
  }
  return (
    <Drawer open={open} onClose={close} title={employee ? `Start an exit for ${employee.full_name}` : 'Start an exit'}
      description="Use this when HR is recording the exit. Employees can also submit their own resignation from their profile."
      footer={<><Button variant="secondary" onClick={close}>Cancel</Button><Button busy={save.isPending} onClick={submit}>Start exit</Button></>}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); submit() }}>
        {formError && <Banner kind="bad">{formError}</Banner>}
        {!employee && (
          <div className="flex flex-col gap-1.5">
            <label htmlFor="exit-person" className="text-[13.5px] font-semibold">Who is leaving</label>
            <select id="exit-person" value={v.employee_id} onChange={set('employee_id')} aria-invalid={!!errors.employee_id || undefined}
              className={cx(selectCls, errors.employee_id && 'border-bad')}>
              <option value="">Choose a person</option>
              {people.data?.items.map((p) => (
                <option key={p.id} value={p.id} disabled={!!p.date_of_exit}>
                  {p.full_name} ({p.employee_id}){p.date_of_exit ? `, already leaving ${formatDate(p.date_of_exit)}` : ''}
                </option>
              ))}
            </select>
            {errors.employee_id && <p className="text-[13px] font-medium text-bad">{errors.employee_id}</p>}
          </div>
        )}
        <div className="flex flex-col gap-1.5">
          <label htmlFor="exit-type" className="text-[13.5px] font-semibold">Type of exit</label>
          <select id="exit-type" value={v.exit_type} onChange={set('exit_type')} className={selectCls}>
            {(Object.keys(EXIT_TYPES) as ExitType[]).map((t) => <option key={t} value={t}>{EXIT_TYPES[t]}</option>)}
          </select>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Last working day" type="date" value={v.last_working_day} onChange={set('last_working_day')} error={errors.last_working_day || undefined} />
          <TextField label="Notice given on (optional)" type="date" value={v.notice_given_on} onChange={set('notice_given_on')} error={errors.notice_given_on || undefined} />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="exit-reason" className="text-[13.5px] font-semibold">Internal note (optional)</label>
          <textarea id="exit-reason" value={v.reason} onChange={set('reason')} maxLength={2000} className={areaCls}
            placeholder="Only HR and the employee can see this." />
        </div>
        <Banner kind="info">A checklist is created from your standard exit tasks. The day after the last working day, their sign-in is switched off automatically.</Banner>
      </form>
    </Drawer>
  )
}

/* ---------------------------------------------------------------- one exit (HR) */

export function ExitDetailPage() {
  const { id = '' } = useParams()
  const q = useQuery({ queryKey: ['exit', id], queryFn: () => offApi.get(id) })
  if (q.isPending) return <div className="flex flex-col gap-6"><Skeleton className="h-36 rounded-2xl" /><Skeleton className="h-96 rounded-2xl" /></div>
  if (q.isError) {
    if (q.error instanceof ApiError && q.error.status === 404) return <NotFound />
    if (q.error instanceof ApiError && q.error.status === 403) return <NoAccess />
    return <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner>
  }
  return <ExitDetail c={q.data} />
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-[13px] font-medium text-ink-3">{label}</dt>
      <dd className="mt-0.5 font-medium break-words">{children ?? <span className="text-ink-3">Not given</span>}</dd>
    </div>
  )
}

function ExitDetail({ c }: { c: ExitCase }) {
  const e = c.employee
  const v = c.viewer
  const cache = useExitCache()
  const toast = useToast()
  const [dialog, setDialog] = useState<'accept' | 'edit' | 'cancel' | 'complete' | null>(null)
  const st = EXIT_STATUS[c.status]
  const day = c.last_working_day ?? c.requested_last_day
  const actions = [
    v.can_edit && { label: 'Change details', icon: Pencil, onSelect: () => setDialog('edit') },
    v.can_cancel && { label: c.status === 'requested' ? 'Decline resignation' : 'Cancel exit', icon: XCircle, onSelect: () => setDialog('cancel') },
  ].filter(Boolean) as { label: string; icon: typeof Pencil; onSelect: () => void }[]

  return (
    <div className="flex flex-col gap-6">
      <Link to={v.relation === 'manager' ? '/team' : '/hr/offboarding'} className="-mb-2 inline-flex items-center gap-1.5 self-start text-[14px] font-semibold text-ink-2 hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> {v.relation === 'manager' ? 'My team' : 'Offboarding'}
      </Link>

      <Card className="p-6 sm:p-7">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center">
          <Avatar name={e.full_name} seed={e.employee_id} size={68} />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-[26px] leading-tight font-bold tracking-[-0.02em]">{e.full_name}</h1>
              <StatusPill tone={st.tone}>{st.label}</StatusPill>
            </div>
            <p className="mt-1 text-ink-2">
              <span className="tabular font-semibold">{e.employee_id}</span>
              {e.designation && <>, {e.designation.name}</>}
            </p>
            {c.status === 'scheduled' && <p className="mt-1.5 text-[13.5px] font-semibold text-brand-ink">{daysLeftLabel(c.days_left)}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            {v.relation === 'hr' && <Link to={`/hr/employees/${e.id}`}><Button variant="secondary">Open profile</Button></Link>}
            {v.can_decide_buyout && (
              <>
                <BuyoutButtons caseId={c.id} />
              </>
            )}
            {v.can_accept && <Button onClick={() => setDialog('accept')}><CheckCircle2 aria-hidden className="size-4" /> Accept resignation</Button>}
            {v.relation === 'hr' && c.status === 'scheduled' && (
              <Button disabled={!v.can_complete} onClick={() => setDialog('complete')}
                title={v.can_complete ? undefined : 'You can complete an exit from the last working day onwards.'}>
                <DoorOpen aria-hidden className="size-4" /> Complete exit
              </Button>
            )}
            {actions.length > 0 && (
              <Menu label="More actions" items={actions}
                trigger={(p) => <Button {...p} variant="secondary" size="icon"><MoreHorizontal aria-hidden className="size-[18px]" /></Button>} />
            )}
          </div>
        </div>
        {c.status === 'requested' && (
          <div className="mt-5"><Banner kind="attention" title={c.buyout_status === 'requested' ? 'Buy-out requested' : 'Resignation waiting for you'}>
            {c.buyout_status === 'requested'
              ? `${e.full_name.split(' ')[0]} asked for an early last day (${formatDate(c.requested_last_day)}). ${v.can_decide_buyout ? 'Approve or reject the buy-out first.' : 'Waiting for buy-out decision before it can be accepted.'}`
              : `${e.full_name.split(' ')[0]} asked to leave on ${formatDate(c.requested_last_day)}. ${v.relation === 'manager' ? 'Accept it with the agreed last working day.' : 'Accept it with the agreed last working day, or decline it.'}`}
          </Banner></div>
        )}
        {c.status === 'completed' && (
          <div className="mt-5"><Banner kind="good" title="Exit complete">
            Left on {formatDate(c.last_working_day)}. Sign-in switched off {c.completed_at ? formatDateTime(c.completed_at) : ''}. Final settlement is handed to payroll.
          </Banner></div>
        )}
        {c.status === 'cancelled' && (
          <div className="mt-5"><Banner kind="info" title="Cancelled">{c.cancel_reason}{c.cancelled_at && ` (${formatDateTime(c.cancelled_at)})`}</Banner></div>
        )}
        {v.can_decide_withdraw && <WithdrawDecisionBanner c={c} />}
      </Card>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <Card className="p-6">
          <h2 className="mb-4 text-[17px] font-bold">Details</h2>
          <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
            <Fact label="Type">{EXIT_TYPES[c.exit_type]}</Fact>
            <Fact label="Last working day">{c.last_working_day ? formatDate(c.last_working_day) : <span className="text-ink-3">Not agreed yet</span>}</Fact>
            {c.requested_last_day && <Fact label="They asked for">{formatDate(c.requested_last_day)}</Fact>}
            {c.buyout_status !== 'none' && (
              <Fact label="Notice buy-out">
                {c.buyout_status === 'requested' ? 'Buy-out requested' : c.buyout_status === 'approved' ? 'Approved' : 'Rejected'}
              </Fact>
            )}
            <Fact label="Notice given on">{c.notice_given_on && formatDate(c.notice_given_on)}</Fact>
            <Fact label="Joined">{e.date_of_joining && formatDate(e.date_of_joining)}</Fact>
            <Fact label="Started by">{c.initiated_by && <>{c.initiated_by}, {timeAgo(c.created_at)}</>}</Fact>
            {v.relation !== 'manager' && (
              <div className="sm:col-span-2"><Fact label={c.exit_type === 'resignation' && c.initiated_by === e.full_name ? 'Their reason' : 'Internal note'}>{c.reason}</Fact></div>
            )}
            <Fact label="Final settlement">{c.settlement_status === 'pending_payroll' ? 'Handled by payroll (coming in a later phase)' : c.settlement_status}</Fact>
            {c.settlement_due_date && <Fact label="Final settlement due">{formatDate(c.settlement_due_date)}</Fact>}
          </dl>
          {day && c.status !== 'completed' && c.status !== 'cancelled' && (
            <p className="mt-5 rounded-xl bg-surface-2 px-4 py-3 text-[13.5px] text-ink-2">
              <CalendarClock aria-hidden className="mr-1.5 inline size-4 align-[-3px] text-ink-3" />
              Their sign-in stops working the day after the last working day. Payslips stay with HR to send on.
            </p>
          )}
        </Card>

        <Card className="p-6">
          <div className="mb-1 flex items-center justify-between gap-3">
            <h2 className="text-[17px] font-bold">Exit checklist</h2>
            <Progress done={c.progress_done} total={c.progress_total} />
          </div>
          <p className="mb-4 text-[13.5px] text-ink-3">
            {c.status === 'requested' ? 'The checklist is created when you accept the resignation.' : 'Tick each task off as it’s done.'}
          </p>
          {c.items.length > 0 && <Checklist c={c} />}
        </Card>
      </div>

      {v.relation === 'hr' && (c.status === 'scheduled' || c.status === 'completed') && <LetterCard c={c} />}

      {dialog === 'accept' && <AcceptDialog c={c} onClose={() => setDialog(null)} />}
      {dialog === 'edit' && <EditDialog c={c} onClose={() => setDialog(null)} />}
      {dialog === 'cancel' && <CancelDialog c={c} onClose={() => setDialog(null)} />}
      <Dialog open={dialog === 'complete'} onClose={() => setDialog(null)} title={`Complete ${e.full_name.split(' ')[0]}’s exit now?`}
        description="Their sign-in is switched off at once and they are marked as having left. This can’t be undone; a rehire gets a new Employee ID.">
        <CompleteForm c={c} onDone={async (x) => { await cache(x); setDialog(null); toast('good', `${e.full_name} has left. Their sign-in is switched off.`) }} onClose={() => setDialog(null)} />
      </Dialog>
    </div>
  )
}

function CompleteForm({ c, onDone, onClose }: { c: ExitCase; onDone: (c: ExitCase) => void; onClose: () => void }) {
  const toast = useToast()
  const open = c.items.filter((i) => !i.done).length
  const m = useMutation({ mutationFn: () => offApi.complete(c.id), onSuccess: onDone, onError: (e) => toast('bad', errText(e)) })
  return (
    <div className="flex flex-col gap-4">
      {open > 0 && <Banner kind="attention">{open} checklist task{open === 1 ? ' is' : 's are'} still open. You can finish {open === 1 ? 'it' : 'them'} afterwards.</Banner>}
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>Not yet</Button>
        <Button variant="danger" busy={m.isPending} onClick={() => m.mutate()}>Complete exit</Button>
      </div>
    </div>
  )
}

function AcceptDialog({ c, onClose }: { c: ExitCase; onClose: () => void }) {
  const cache = useExitCache()
  const toast = useToast()
  const [day, setDay] = useState(c.requested_last_day ?? '')
  const [notice, setNotice] = useState(c.notice_given_on ?? '')
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => offApi.accept(c.id, day, notice || null),
    onSuccess: async (x) => { await cache(x); onClose(); toast('good', `Resignation accepted. Last working day: ${formatDate(x.last_working_day)}.`) },
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title="Accept resignation"
      description={`${c.employee.full_name} asked for ${formatDate(c.requested_last_day)}. Set the last working day you’ve agreed.`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (day) m.mutate(); else setError('Choose the last working day.') }}>
        <TextField label="Agreed last working day" type="date" value={day} onChange={(e) => { setDay(e.target.value); setError(null) }} error={error ?? undefined} autoFocus />
        <TextField label="Notice given on" type="date" value={notice} onChange={(e) => setNotice(e.target.value)} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>Accept</Button>
        </div>
      </form>
    </Dialog>
  )
}

function EditDialog({ c, onClose }: { c: ExitCase; onClose: () => void }) {
  const cache = useExitCache()
  const toast = useToast()
  const [type, setType] = useState<ExitType>(c.exit_type)
  const [day, setDay] = useState(c.last_working_day ?? '')
  const [notice, setNotice] = useState(c.notice_given_on ?? '')
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => offApi.update(c.id, { exit_type: type, last_working_day: day, notice_given_on: notice || null }),
    onSuccess: async (x) => { await cache(x); onClose(); toast('good', 'Exit details saved.') },
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title="Change exit details">
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (day) m.mutate(); else setError('Choose the last working day.') }}>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="edit-type" className="text-[13.5px] font-semibold">Type of exit</label>
          <select id="edit-type" value={type} onChange={(e) => setType(e.target.value as ExitType)} className={selectCls}>
            {(Object.keys(EXIT_TYPES) as ExitType[]).map((t) => <option key={t} value={t}>{EXIT_TYPES[t]}</option>)}
          </select>
        </div>
        <TextField label="Last working day" type="date" value={day} onChange={(e) => { setDay(e.target.value); setError(null) }} error={error ?? undefined} />
        <TextField label="Notice given on" type="date" value={notice} onChange={(e) => setNotice(e.target.value)} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>Save</Button>
        </div>
      </form>
    </Dialog>
  )
}

function CancelDialog({ c, onClose }: { c: ExitCase; onClose: () => void }) {
  const cache = useExitCache()
  const toast = useToast()
  const [reason, setReason] = useState('')
  const declining = c.status === 'requested'
  const m = useMutation({
    mutationFn: () => offApi.cancel(c.id, reason.trim()),
    onSuccess: async (x) => { await cache(x); onClose(); toast('good', declining ? 'Resignation declined.' : 'Exit cancelled. They stay on as normal.') },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title={declining ? 'Decline this resignation?' : 'Cancel this exit?'}
      description={`${c.employee.full_name} stays on as an active employee.`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (reason.trim().length >= 3) m.mutate() }}>
        <TextField label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} autoFocus
          placeholder={declining ? 'e.g. Discussed and agreed to stay' : 'e.g. Contract extended'} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Keep it</Button>
          <Button type="submit" variant="danger" busy={m.isPending} disabled={reason.trim().length < 3}>{declining ? 'Decline' : 'Cancel exit'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- the checklist */

const OWNER_LABELS: Record<OwnerRole, string> = {
  manager: 'Manager',
  hr: 'HR',
  hr_finance: 'HR (Finance confirms)',
}

export function Checklist({ c }: { c: ExitCase }) {
  const qc = useQueryClient()
  const cache = useExitCache()
  const toast = useToast()
  const [viewed, setViewed] = useState<ViewedFile | null>(null)
  const m = useMutation({
    mutationFn: ({ item, done }: { item: ExitChecklistItem; done: boolean }) => offApi.tick(c.id, item.id, done),
    onMutate: ({ item, done }) => {
      const patch = (x?: ExitCase) => x && { ...x, items: x.items.map((i) => (i.id === item.id ? { ...i, done } : i)) }
      qc.setQueryData<ExitCase>(['exit', c.id], patch)
      qc.setQueryData<ExitCase>(['exit', 'employee', c.employee.id], patch)
    },
    onSuccess: (x) => cache(x),
    onError: async (e) => { toast('bad', errText(e)); await qc.invalidateQueries({ queryKey: ['exit'] }) },
  })
  const up = useMutation({
    mutationFn: ({ item, file }: { item: ExitChecklistItem; file: File }) => offApi.uploadItemFile(c.id, item.id, file),
    onSuccess: async (x) => { await cache(x); toast('good', 'File uploaded.') },
    onError: (e) => toast('bad', errText(e, 'Upload failed.')),
  })
  const items = c.items
  return (
    <>
      <ul className="flex flex-col gap-2">
        {items.map((i) => (
          <li key={i.id}>
            <div className={cx('flex items-start gap-3 rounded-xl border border-line px-4 py-3',
              i.done && 'bg-surface-2/70')}>
              {i.can_tick ? (
                <input type="checkbox" className="mt-0.5 size-[18px] shrink-0 cursor-pointer accent-[var(--brand)]" checked={i.done}
                  onChange={(e) => m.mutate({ item: i, done: e.target.checked })} aria-describedby={`exit-item-${i.id}`} />
              ) : i.done ? <CircleCheck aria-hidden className="mt-0.5 size-[18px] shrink-0 text-good" /> : <CircleDashed aria-hidden className="mt-0.5 size-[18px] shrink-0 text-ink-3" />}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className={cx('font-semibold', i.done && 'text-ink-2 line-through decoration-ink-3/60')}>{i.title}</span>
                  <Tag>{OWNER_LABELS[i.owner_role] ?? i.owner_role}</Tag>
                  {i.file_required_label && !i.has_file && <StatusPill tone="attention">File needed: {i.file_required_label}</StatusPill>}
                </div>
                <span id={`exit-item-${i.id}`} className="block text-[13px] text-ink-3">
                  {i.done && i.done_by ? `Done by ${i.done_by}${i.done_at ? `, ${timeAgo(i.done_at)}` : ''}${i.note ? `: ${i.note}` : ''}` : i.description}
                </span>
                <div className="mt-1.5 flex flex-wrap items-center gap-2">
                  {i.has_file && !i.can_view_file && <span className="text-[12.5px] text-ink-3">File attached</span>}
                  {i.can_view_file && (
                    <button type="button" className="inline-flex items-center gap-1 text-[12.5px] font-semibold text-brand hover:underline"
                      onClick={() => setViewed({ title: i.title, filename: i.file_name ?? 'attachment', path: offApi.itemFilePath(c.id, i.id) })}>
                      <Eye aria-hidden className="size-3.5" /> {i.file_name ?? 'View file'}
                    </button>
                  )}
                  {i.can_upload_file && (
                    <label className="inline-flex cursor-pointer items-center gap-1 text-[12.5px] font-semibold text-ink-2 hover:text-ink">
                      <input type="file" accept=".pdf,.jpg,.jpeg,.png" className="sr-only"
                        onChange={(e) => { const f = e.target.files?.[0]; if (f) up.mutate({ item: i, file: f }); e.target.value = '' }} />
                      {i.has_file ? 'Replace file' : 'Upload file (PDF/JPG/PNG)'}
                    </label>
                  )}
                </div>
              </div>
            </div>
          </li>
        ))}
      </ul>
      <FileViewer file={viewed} onClose={() => setViewed(null)} />
    </>
  )
}

/* ---------------------------------------------------------------- on a profile */

/** Exit actions for a profile's Actions menu: the employee resigns, HR starts an exit. */
export function useExitActions(emp: EmployeeDetail): { items: MenuItem[]; dialogs: ReactNode } {
  const rel = emp.viewer.relation
  const { can } = useAuth()
  const q = useQuery({ queryKey: ['exit', 'employee', emp.id], queryFn: () => offApi.forEmployee(emp.id) })
  const [starting, setStarting] = useState(false)
  const [resigning, setResigning] = useState(false)
  const navigate = useNavigate()
  const c = q.data
  const ready = !q.isPending && !q.isError
  const items: MenuItem[] = []
  if (ready && (!c || c.status === 'completed') && emp.employment_status === 'active' && rel === 'self') items.push({ label: 'Submit resignation', icon: DoorOpen, onSelect: () => setResigning(true) })
  if (ready && !c && emp.employment_status === 'active' && rel === 'hr' && can('offboarding.manage')) items.push({ label: 'Start an exit', icon: UserMinus, onSelect: () => setStarting(true) })
  const dialogs = (
    <>
      {resigning && <ResignDialog onClose={() => setResigning(false)} />}
      {rel === 'hr' && <StartExitDrawer open={starting} employee={emp} onClose={() => setStarting(false)} onStarted={(x) => { setStarting(false); navigate(`/hr/offboarding/${x.id}`) }} />}
    </>
  )
  return { items, dialogs }
}

/** The exit card on a profile: HR sees status and a link, the employee follows their own exit. */
export function ExitPanel({ emp }: { emp: EmployeeDetail }) {
  const rel = emp.viewer.relation
  const q = useQuery({ queryKey: ['exit', 'employee', emp.id], queryFn: () => offApi.forEmployee(emp.id) })
  if (q.isPending || q.isError) return null
  const c = q.data

  if (rel === 'self') {
    // Resigning is offered in the profile's Actions menu (useExitActions).
    if (!c || c.status === 'completed') return null
    return <MyExitCard c={c} />
  }

  if (!c) return null // starting an exit is in the profile's Actions menu

  const first = emp.full_name.split(' ')[0]
  if (rel === 'hr') {
    const text = c.status === 'requested' ? `${first} has resigned and asked to leave on ${formatDate(c.requested_last_day)}.`
      : c.status === 'scheduled' ? `Leaving on ${formatDate(c.last_working_day)}. ${daysLeftLabel(c.days_left)}.`
        : `Left on ${formatDate(c.last_working_day)}.`
    return (
      <div className={cx('flex flex-wrap items-center gap-3 rounded-2xl px-5 py-3.5', c.status === 'completed' ? 'bg-surface-2' : 'bg-attention-soft')}>
        <DoorOpen aria-hidden className="size-5 text-attention" />
        <p className="flex-1 font-medium">{text}</p>
        {c.status === 'scheduled' && <Progress done={c.progress_done} total={c.progress_total} />}
        <Link to={`/hr/offboarding/${c.id}`}><Button size="sm" variant="secondary">Open exit</Button></Link>
      </div>
    )
  }

  return null
}

function WithdrawDecisionBanner({ c }: { c: ExitCase }) {
  const cache = useExitCache()
  const toast = useToast()
  const [declining, setDeclining] = useState(false)
  const [reason, setReason] = useState('')
  const m = useMutation({
    mutationFn: ({ approved, why }: { approved: boolean; why?: string }) => offApi.decideWithdraw(c.id, approved, why),
    onSuccess: async (updated, vars) => {
      await cache(updated)
      setDeclining(false)
      setReason('')
      toast('good', vars.approved ? 'Withdrawal accepted; exit cancelled.' : 'Withdrawal request declined.')
    },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <div className="mt-5">
      <Banner kind="attention" title="Withdrawal requested">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p>{c.employee.full_name} asked to withdraw their accepted exit: “{c.withdraw_request_reason}”</p>
          <div className="flex shrink-0 gap-2">
            <Button size="sm" variant="secondary" onClick={() => setDeclining(true)}>Decline</Button>
            <Button size="sm" busy={m.isPending} onClick={() => m.mutate({ approved: true })}>Accept withdrawal</Button>
          </div>
        </div>
      </Banner>
      <Dialog open={declining} onClose={() => setDeclining(false)} title="Decline withdrawal request"
        description="Tell the employee why their withdrawal request is declined.">
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (reason.trim().length >= 3) m.mutate({ approved: false, why: reason.trim() }) }}>
          <TextField label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} autoFocus required />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setDeclining(false)}>Cancel</Button>
            <Button type="submit" variant="danger" busy={m.isPending} disabled={reason.trim().length < 3}>Decline</Button>
          </div>
        </form>
      </Dialog>
    </div>
  )
}

function BuyoutButtons({ caseId }: { caseId: string }) {
  const cache = useExitCache()
  const toast = useToast()
  const m = useMutation({
    mutationFn: (approved: boolean) => offApi.decideBuyout(caseId, approved),
    onSuccess: async (c, approved) => {
      await cache(c)
      toast('good', approved ? 'Buy-out approved.' : 'Buy-out rejected; last day reset to full notice period.')
    },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <>
      <Button variant="secondary" busy={m.isPending} onClick={() => m.mutate(false)}>Reject buy-out</Button>
      <Button busy={m.isPending} onClick={() => m.mutate(true)}>Approve buy-out</Button>
    </>
  )
}

function ResignDialog({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const settingsQ = useQuery({ queryKey: ['offboarding-settings'], queryFn: offApi.getSettings })
  const noticeDays = settingsQ.data?.notice_period_days ?? 60
  const defaultDay = addDays(today(), noticeDays)
  const [day, setDay] = useState('')
  const effectiveDay = day || defaultDay
  const isBuyout = effectiveDay < defaultDay
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => offApi.resign(effectiveDay, reason.trim() || null),
    onSuccess: async (c) => {
      qc.setQueryData(['exit', 'employee', c.employee.id], c)
      await qc.invalidateQueries({ queryKey: ['my-exit'] })
      onClose()
      toast('good', 'Your resignation has been sent.')
    },
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title="Submit your resignation"
      description={`Standard notice period is ${noticeDays} days (${formatDate(defaultDay)}). Choosing an earlier date submits a buy-out request.`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (effectiveDay) m.mutate(); else setError('Choose the last day you’d like to work.') }}>
        <TextField label="Last day you’d like to work" type="date" min={today()} value={effectiveDay} onChange={(e) => { setDay(e.target.value); setError(null) }} error={error ?? undefined} autoFocus />
        {isBuyout && <Banner kind="attention">Earlier than {noticeDays}-day notice — this will be marked as a buy-out request for your manager.</Banner>}
        <div className="flex flex-col gap-1.5">
          <label htmlFor="resign-reason" className="text-[13.5px] font-semibold">Reason (optional)</label>
          <textarea id="resign-reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={2000} className={areaCls}
            placeholder="Only HR sees this." />
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>Submit resignation</Button>
        </div>
      </form>
    </Dialog>
  )
}

function MyExitCard({ c }: { c: ExitCase }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [confirming, setConfirming] = useState(false)
  const [reqOpen, setReqOpen] = useState(false)
  const [reqReason, setReqReason] = useState('')
  const w = useMutation({
    mutationFn: offApi.withdraw,
    onSuccess: async () => {
      qc.setQueryData(['exit', 'employee', c.employee.id], null)
      setConfirming(false)
      toast('good', 'Your resignation has been withdrawn.')
    },
    onError: (e) => toast('bad', errText(e)),
  })
  const rw = useMutation({
    mutationFn: () => offApi.requestWithdraw(reqReason.trim()),
    onSuccess: async (updated) => {
      qc.setQueryData(['exit', 'employee', c.employee.id], updated)
      await qc.invalidateQueries({ queryKey: ['my-exit'] })
      setReqOpen(false)
      setReqReason('')
      toast('good', 'Your withdrawal request has been sent to HR.')
    },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <Card className="p-6">
      <div className="flex flex-wrap items-start gap-3">
        <span className="flex size-9 items-center justify-center rounded-lg bg-attention-soft text-attention"><DoorOpen aria-hidden className="size-[18px]" /></span>
        <div className="min-w-0 flex-1">
          {c.status === 'requested' ? (
            <>
              <h2 className="text-[16px] font-bold">Your resignation is with HR</h2>
              <p className="text-[14px] text-ink-2">You asked to leave on {formatDate(c.requested_last_day)}. HR will confirm your last working day.</p>
            </>
          ) : (
            <>
              <h2 className="text-[16px] font-bold">Your last working day is {formatDate(c.last_working_day)}</h2>
              <p className="text-[14px] text-ink-2">{daysLeftLabel(c.days_left)}. After that day you won’t be able to sign in; HR will send on your payslips and documents.</p>
            </>
          )}
        </div>
        {c.viewer.can_withdraw && <Button variant="secondary" size="sm" onClick={() => setConfirming(true)}><Undo2 aria-hidden className="size-4" /> Withdraw</Button>}
        {c.viewer.can_request_withdraw && <Button variant="secondary" size="sm" onClick={() => setReqOpen(true)}><Undo2 aria-hidden className="size-4" /> Request to withdraw</Button>}
      </div>
      {c.withdraw_request_status === 'requested' && (
        <div className="mt-4"><Banner kind="attention" title="Withdrawal requested">Waiting for HR to decide on your request: “{c.withdraw_request_reason}”</Banner></div>
      )}
      {c.withdraw_request_status === 'declined' && (
        <div className="mt-4"><Banner kind="bad" title="Withdrawal request declined">{c.withdraw_decline_reason}</Banner></div>
      )}
      {c.status === 'scheduled' && c.items.length > 0 && (
        <div className="mt-5">
          <h3 className="mb-2 text-[13.5px] font-bold">Before you leave</h3>
          <Checklist c={c} />
        </div>
      )}
      <Dialog open={confirming} onClose={() => setConfirming(false)} title="Withdraw your resignation?" description="HR is told, and you carry on as normal.">
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setConfirming(false)}>Keep it</Button>
          <Button busy={w.isPending} onClick={() => w.mutate()}>Withdraw</Button>
        </div>
      </Dialog>
      <Dialog open={reqOpen} onClose={() => setReqOpen(false)} title="Request to withdraw your resignation"
        description="Your resignation has already been accepted. HR will review your request.">
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (reqReason.trim().length >= 3) rw.mutate() }}>
          <TextField label="Reason" value={reqReason} onChange={(e) => setReqReason(e.target.value)} autoFocus required placeholder="Why do you want to withdraw?" />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setReqOpen(false)}>Cancel</Button>
            <Button type="submit" busy={rw.isPending} disabled={reqReason.trim().length < 3}>Send request</Button>
          </div>
        </form>
      </Dialog>
    </Card>
  )
}

/* ---------------------------------------------------------------- settings: the standard checklist */

function TemplateSettings() {
  const qc = useQueryClient()
  const toast = useToast()
  const settingsQ = useQuery({ queryKey: ['offboarding-settings'], queryFn: offApi.getSettings })
  const [noticeDays, setNoticeDays] = useState<string>('')
  const saveNotice = useMutation({
    mutationFn: () => offApi.updateSettings({ notice_period_days: Number(noticeDays || (settingsQ.data?.notice_period_days ?? 60)) }),
    onSuccess: async (d) => {
      qc.setQueryData(['offboarding-settings'], d)
      setNoticeDays('')
      toast('good', `Notice period updated to ${d.notice_period_days} days.`)
    },
    onError: (e) => toast('bad', errText(e)),
  })
  const [countFrom, setCountFrom] = useState<string>('')
  const saveCountFrom = useMutation({
    mutationFn: () => offApi.updateSettings({ absconding_count_from: countFrom }),
    onSuccess: async (d) => {
      qc.setQueryData(['offboarding-settings'], d)
      setCountFrom('')
      toast('good', `Absences now count from ${formatDate(d.absconding_count_from)}.`)
    },
    onError: (e) => toast('bad', errText(e)),
  })
  const q = useQuery({ queryKey: ['exit-checklist'], queryFn: offApi.listTemplate })
  const [editing, setEditing] = useState<ExitTemplateItem | 'new' | null>(null)
  const toggle = useMutation({
    mutationFn: (t: ExitTemplateItem) => offApi.updateTemplate(t.id, { is_active: !t.is_active }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['exit-checklist'] }) },
    onError: (e) => toast('bad', errText(e)),
  })
  const shownNotice = noticeDays || String(settingsQ.data?.notice_period_days ?? 60)
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <Card className="p-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-[16px] font-bold">Notice period</h2>
            <p className="text-[13.5px] text-ink-3">Default notice period in calendar days when submitting a resignation.</p>
          </div>
          <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); saveNotice.mutate() }}>
            <TextField label="Days" type="number" min={0} max={365} value={shownNotice} onChange={(e) => setNoticeDays(e.target.value)} className="w-28" />
            <Button type="submit" busy={saveNotice.isPending}>Save</Button>
          </form>
        </div>
      </Card>
      <Card className="p-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-md">
            <h2 className="text-[16px] font-bold">Absconding flag</h2>
            <p className="text-[13.5px] text-ink-3">
              Someone is flagged after 7 working days in a row with no check-in, leave, work from home or on duty.
              Days before this date don’t count (attendance go-live), nor days before someone joined.
            </p>
          </div>
          <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (countFrom) saveCountFrom.mutate() }}>
            <TextField label="Count absences from" type="date" value={countFrom || settingsQ.data?.absconding_count_from || ''}
              onChange={(e) => setCountFrom(e.target.value)} className="w-44" />
            <Button type="submit" busy={saveCountFrom.isPending} disabled={!countFrom}>Save</Button>
          </form>
        </div>
      </Card>
      <Card>
      <div className="flex items-start justify-between gap-3 border-b border-line px-6 py-4">
        <div>
          <h2 className="text-[16px] font-bold">Standard exit checklist</h2>
          <p className="text-[13.5px] text-ink-3">Copied onto every new exit. Changes don’t affect exits already under way.</p>
        </div>
        <Button size="sm" onClick={() => setEditing('new')}><Plus aria-hidden className="size-3.5" /> Add</Button>
      </div>
      {q.isPending ? <div className="p-6"><Skeleton className="h-40" /></div> : (q.data ?? []).length === 0 ? (
        <EmptyState icon={ClipboardList} title="No tasks yet" action={<Button variant="secondary" onClick={() => setEditing('new')}>Add the first task</Button>} />
      ) : (
        <ul className="divide-y divide-line">
          {(q.data ?? []).map((t) => (
            <li key={t.id} className={cx('flex items-center gap-3 px-6 py-3.5', !t.is_active && 'opacity-60')}>
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 font-semibold">
                  {t.title}
                  <Tag>{OWNER_LABELS[t.owner_role] ?? t.owner_role}</Tag>
                  {t.file_required_label && <StatusPill tone="attention">File: {t.file_required_label}</StatusPill>}
                  {!t.is_active && <Tag>Off</Tag>}
                </p>
                {t.description && <p className="truncate text-[13px] text-ink-3">{t.description}</p>}
              </div>
              <Menu label={`Options for ${t.title}`}
                items={[
                  { label: 'Edit', icon: Pencil, onSelect: () => setEditing(t) },
                  t.is_active
                    ? { label: 'Stop using', icon: PowerOff, onSelect: () => toggle.mutate(t) }
                    : { label: 'Use again', icon: Power, onSelect: () => toggle.mutate(t) },
                ]}
                trigger={(p) => <Button {...p} variant="ghost" size="icon"><MoreHorizontal aria-hidden className="size-[18px]" /></Button>} />
            </li>
          ))}
        </ul>
      )}
      {editing && <TemplateDialog value={editing} onClose={() => setEditing(null)} />}
      </Card>
    </div>
  )
}

function TemplateDialog({ value, onClose }: { value: ExitTemplateItem | 'new'; onClose: () => void }) {
  const qc = useQueryClient()
  const isNew = value === 'new'
  const [title, setTitle] = useState(isNew ? '' : value.title)
  const [description, setDescription] = useState(isNew ? '' : value.description ?? '')
  const [ownerRole, setOwnerRole] = useState<OwnerRole>(isNew ? 'hr' : value.owner_role)
  const [fileLabel, setFileLabel] = useState(isNew ? '' : value.file_required_label ?? '')
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => {
      const body = { title: title.trim(), description: description.trim() || null, owner_role: ownerRole, file_required_label: fileLabel.trim() || null }
      return isNew ? offApi.addTemplate(body) : offApi.updateTemplate(value.id, body)
    },
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['exit-checklist'] }); onClose() },
    onError: (e) => setError(errText(e, 'Couldn’t save.')),
  })
  return (
    <Dialog open onClose={onClose} title={isNew ? 'Add an exit task' : `Edit ${value.title}`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (title.trim().length >= 2) save.mutate(); else setError('Enter a task name.') }}>
        <TextField label="Task" value={title} onChange={(e) => { setTitle(e.target.value); setError(null) }} error={error ?? undefined} autoFocus placeholder="e.g. Return parking pass" />
        <TextField label="Details (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="tpl-owner" className="text-[13.5px] font-semibold">Owner</label>
          <select id="tpl-owner" value={ownerRole} onChange={(e) => setOwnerRole(e.target.value as OwnerRole)} className={selectCls}>
            <option value="manager">Manager</option>
            <option value="hr">HR</option>
            <option value="hr_finance">HR, after the Finance head confirms</option>
          </select>
        </div>
        <TextField label="File needed (optional)" value={fileLabel} onChange={(e) => setFileLabel(e.target.value)} placeholder="e.g. Handover note" />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={save.isPending}>{isNew ? 'Add' : 'Save'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- the relieving and experience letter (19 Nov 2026) */

/** HR releases two separate letters (Relieving and Experience), from the last working day once all checklist items are done. */
function LetterCard({ c }: { c: ExitCase }) {
  const e = c.employee
  const v = c.viewer
  const R = c.relieving_letter
  const X = c.experience_letter
  const L = c.letter
  const first = e.full_name.split(' ')[0]
  const cache = useExitCache()
  const toast = useToast()
  const [viewing, setViewing] = useState<ViewedFile | null>(null)
  const [confirmKind, setConfirmKind] = useState<{ mode: 'release' | 'reissue'; kind?: offApi.LetterKind } | null>(null)
  const preview = (kind: offApi.LetterKind) => {
    const label = kind === 'relieving' ? 'Relieving letter' : 'Experience letter'
    setViewing({ title: `${label} (preview)`, filename: `${label} - ${e.full_name}.pdf`, path: offApi.letterPreviewPath(c.id, kind) })
  }
  const release = useMutation({
    mutationFn: (kind?: offApi.LetterKind) => offApi.releaseLetter(c.id, kind),
    onSuccess: async (x) => { await cache(x); setConfirmKind(null); toast('good', `Emailed to ${e.personal_email}.`) },
    onError: (err) => toast('bad', errText(err)),
  })
  const again = useMutation({
    mutationFn: (kind?: offApi.LetterKind) => offApi.emailLetter(c.id, kind),
    onSuccess: async (x) => { await cache(x); toast('good', `Emailed again to ${e.personal_email}.`) },
    onError: (err) => toast('bad', errText(err)),
  })

  const bothReleased = !!(R && X)
  const legacyOnly = !!(L && !R && !X)

  const renderRow = (title: string, kind: offApi.LetterKind, doc: typeof R) => (
    <div key={kind} className="flex flex-col gap-3 rounded-xl border border-line p-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="font-semibold">{title}</h3>
          {doc ? <StatusPill tone="good">Released</StatusPill> : <StatusPill tone="neutral">Not released</StatusPill>}
        </div>
        {doc && (
          <p className="mt-0.5 text-[13px] text-ink-2">
            Released {formatDateTime(doc.released_at)}{doc.released_by && ` by ${doc.released_by}`}.
            {doc.emailed_at && ` Last emailed ${timeAgo(doc.emailed_at)}.`}
          </p>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={() => preview(kind)}><Eye aria-hidden className="size-3.5" /> Preview</Button>
        {doc ? (
          <>
            {doc.doc_id && (
              <Button size="sm" variant="secondary" onClick={() => setViewing({ title, filename: doc.filename ?? `${title} - ${e.full_name}.pdf`,
                path: `/employees/${e.id}/documents/${doc.doc_id}/view`, canDownload: false })}><Eye aria-hidden className="size-3.5" /> View</Button>
            )}
            <Button size="sm" variant="secondary" busy={again.isPending} onClick={() => again.mutate(kind)}><Mail aria-hidden className="size-3.5" /> Email again</Button>
            <Button size="sm" variant="secondary" disabled={!v.can_release_letter} onClick={() => setConfirmKind({ mode: 'reissue', kind })}><RefreshCw aria-hidden className="size-3.5" /> Reissue</Button>
          </>
        ) : (
          <Button size="sm" disabled={!v.can_release_letter} onClick={() => setConfirmKind({ mode: 'release', kind })}><Send aria-hidden className="size-3.5" /> Release</Button>
        )}
      </div>
    </div>
  )

  return (
    <Card className="p-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
        <span className="flex size-10 flex-none items-center justify-center rounded-xl bg-accent-soft text-accent-ink"><FileBadge aria-hidden className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-[17px] font-bold">Relieving &amp; Experience letters</h2>
              {bothReleased || legacyOnly ? <StatusPill tone="good">Released</StatusPill> : <StatusPill tone="neutral">Not released</StatusPill>}
            </div>
            {!bothReleased && !legacyOnly && (
              <Button disabled={!v.can_release_letter} onClick={() => setConfirmKind({ mode: 'release' })}><Send aria-hidden className="size-4" /> Release both letters</Button>
            )}
          </div>
          {!bothReleased && v.letter_blockers.length > 0 && <div className="mt-3"><Banner kind="info">{v.letter_blockers.join(' ')}</Banner></div>}
          {legacyOnly && L ? (
            <p className="mt-2 text-[14px] text-ink-2">
              Combined letter released {formatDateTime(L.released_at)}{L.released_by && ` by ${L.released_by}`}.
            </p>
          ) : (
            <div className="mt-4 flex flex-col gap-3">
              {renderRow('Relieving letter', 'relieving', R)}
              {renderRow('Experience letter', 'experience', X)}
            </div>
          )}
        </div>
      </div>

      <FileViewer file={viewing} onClose={() => setViewing(null)} />
      <Dialog open={!!confirmKind} onClose={() => setConfirmKind(null)} width="max-w-lg"
        title={confirmKind?.mode === 'reissue' ? 'Reissue letter?' : `Release ${first}’s letter(s)?`}
        description={confirmKind?.mode === 'reissue'
          ? `A new PDF with today’s date and current details is emailed to ${e.personal_email}.`
          : `The PDF(s) will be emailed to ${e.personal_email} and saved in their documents.`}>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setConfirmKind(null)}>Cancel</Button>
          <Button busy={release.isPending} onClick={() => release.mutate(confirmKind?.kind)}><Send aria-hidden className="size-4" /> {confirmKind?.mode === 'reissue' ? 'Reissue and email' : 'Release and email'}</Button>
        </div>
      </Dialog>
    </Card>
  )
}
