import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowLeft, Ban, BellRing, CalendarClock, Check, CheckCircle2, ClipboardCheck, Eye, FileSignature, FileText, Mail, MoreHorizontal, Pencil, Plus, Power, PowerOff, RotateCcw, Search,
  Send, ShieldCheck, Upload, UserPlus, X,
} from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import * as empApi from '@/api/employees'
import * as onbApi from '@/api/onboarding'
import { ApiError } from '@/api/client'
import type { DocumentType, EmployeeDocument, OnboardingListItem, OnboardingView } from '@/api/types'
import { FileViewer, type ViewedFile } from '@/components/FileViewer'
import { Avatar, Banner, Button, Card, Dialog, EmptyState, Menu, PageHeader, Segmented, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { AddEmployeeDrawer } from '@/features/employees/EmployeesPage'
import { NoAccess, NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { formatDateTime, timeAgo } from '@/lib/format'
import { GENDERS, ONBOARDING_STATUS, formatDate } from '@/lib/labels'
import { DocumentRow } from './NewHirePage'
import { RolePicker, useAssignableRoles } from './RolePicker'

/* ---------------------------------------------------------------- list */

function Progress({ done, total }: { done: number; total: number }) {
  const pct = Math.round((done / total) * 100)
  return (
    <div className="flex items-center gap-2.5" title={`${done} of ${total} steps done`}>
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-surface-3">
        <div className={cx('h-full rounded-full', done === total ? 'bg-good' : 'bg-brand')} style={{ width: `${pct}%` }} />
      </div>
      <span className="tabular text-[13px] text-ink-3">{done}/{total}</span>
    </div>
  )
}

export function OnboardingListPage() {
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'settings' ? 'settings' : 'people'
  const [q, setQ] = useState('')
  const [adding, setAdding] = useState(false)
  const navigate = useNavigate()
  const toast = useToast()
  const summary = useQuery({ queryKey: ['onboarding', 'summary'], queryFn: onbApi.summary })
  // Opens on "Ready for review", or on "Signed offer" when signed offer letters are the only thing waiting (19 Nov 2026).
  const fallback = summary.data && !summary.data.submitted && summary.data.offer_signed ? 'offer_signed' : 'submitted'
  const filter = (params.get('status') ?? fallback) as onbApi.OnboardingFilter
  const list = useQuery({ queryKey: ['onboarding', 'list', filter], queryFn: () => onbApi.list(filter), enabled: view === 'people' })
  const s = summary.data
  const set = (k: string, v: string) => { const n = new URLSearchParams(params); if (v) n.set(k, v); else n.delete(k); setParams(n, { replace: true }) }
  const rows = (list.data ?? []).filter((e) => {
    const t = q.trim().toLowerCase()
    return !t || e.full_name.toLowerCase().includes(t) || e.employee_id.toLowerCase().includes(t)
  })

  return (
    <>
      <PageHeader
        title="Onboarding"
        description="New hires fill in their details and documents; you check them and switch on full access."
        actions={<Button onClick={() => setAdding(true)}><UserPlus aria-hidden className="size-[18px]" /> Add new hire</Button>}
      />
      <div className="mb-5">
        <Segmented label="View" value={view} onChange={(v) => set('view', v === 'people' ? '' : v)}
          options={[{ value: 'people', label: 'New joiners' }, { value: 'settings', label: 'Settings' }]} />
      </div>

      {view === 'settings' ? <OnboardingSettings /> : (
        <Card>
          <div className="flex flex-col gap-3 border-b border-line p-4 xl:flex-row xl:items-center xl:justify-between">
            <Segmented<onbApi.OnboardingFilter>
              label="Filter by status"
              value={filter}
              onChange={(v) => set('status', v === 'submitted' ? '' : v || 'all')}
              options={[
                { value: 'submitted', label: 'Ready for review', count: s?.submitted },
                { value: 'offer_signed', label: 'Signed offer', count: s?.offer_signed },
                { value: 'offer_released', label: 'Offer sent', count: s?.offer_released },
                { value: 'invited', label: 'Invited', count: s?.invited },
                { value: 'returned', label: 'Sent back', count: s?.returned },
                { value: 'overdue', label: 'Past joining date', count: s?.overdue },
                { value: 'cancelled', label: 'Cancelled', count: s?.cancelled },
                { value: '', label: 'All' },
              ]}
            />
            <div className="relative xl:w-64">
              <label htmlFor="onb-search" className="sr-only">Search</label>
              <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
              <input id="onb-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or Employee ID"
                className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
            </div>
          </div>
          {list.isPending ? (
            <div className="flex flex-col gap-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
          ) : list.isError ? (
            <div className="p-5"><Banner kind="bad">{list.error instanceof ApiError ? list.error.message : 'Couldn’t load.'}</Banner></div>
          ) : rows.length === 0 ? (
            <EmptyState icon={ClipboardCheck} title={filter === 'submitted' ? 'Nothing waiting for review' : 'No one here'}
              action={<Button variant="secondary" onClick={() => setAdding(true)}>Add a new hire</Button>}>
              {filter === 'submitted' ? 'When a new hire submits their onboarding, it appears here.' : 'Try another tab.'}
            </EmptyState>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-[14.5px] md:min-w-[860px]">
                <thead>
                  <tr className="text-[12.5px] font-semibold text-ink-3">
                    <th scope="col" className="px-5 pt-4 pb-2 font-semibold">Person</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">Status</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">Progress</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold lg:table-cell">Joining</th>
                    <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold lg:table-cell">Reminder</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((e) => <Row key={e.id} e={e} onOpen={() => navigate(`/hr/onboarding/${e.id}`)} />)}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      <AddEmployeeDrawer
        open={adding}
        newHire
        onClose={() => setAdding(false)}
        onCreated={(e) => {
          setAdding(false)
          toast('good', `${e.full_name} added as ${e.employee_id}. Their invite is on its way to ${e.personal_email}.`)
          navigate(e.onboarding_status === 'active' ? `/hr/employees/${e.id}` : `/hr/onboarding/${e.id}`)
        }}
      />
    </>
  )
}

function Row({ e, onOpen }: { e: OnboardingListItem; onOpen: () => void }) {
  const st = ONBOARDING_STATUS[e.onboarding_status]
  return (
    <tr onClick={onOpen} className="cursor-pointer border-t border-line transition-colors hover:bg-surface-2/60">
      <td className="px-5 py-3.5">
        <Link to={`/hr/onboarding/${e.id}`} onClick={(ev) => ev.stopPropagation()} className="flex items-center gap-3">
          <Avatar name={e.full_name} seed={e.employee_id} />
          <span className="min-w-0">
            <span className="block truncate font-semibold">{e.full_name}</span>
            <span className="block truncate text-[13px] text-ink-3"><span className="tabular">{e.employee_id}</span>{e.designation && `, ${e.designation.name}`}</span>
          </span>
        </Link>
        <div className="mt-1.5 ml-12 md:hidden"><StatusPill tone={st.tone}>{st.label}</StatusPill></div>
      </td>
      <td className="hidden px-3 py-3.5 md:table-cell">
        <div className="flex flex-col items-start gap-1">
          <StatusPill tone={st.tone}>{st.label}</StatusPill>
          {e.pending_documents > 0 && <span className="text-[12.5px] text-ink-3">{e.pending_documents} document{e.pending_documents === 1 ? '' : 's'} to check</span>}
        </div>
      </td>
      <td className="hidden px-3 py-3.5 md:table-cell"><Progress done={e.progress_done} total={e.progress_total} /></td>
      <td className="hidden px-3 py-3.5 text-[13.5px] whitespace-nowrap lg:table-cell">
        <span className={cx(e.overdue && 'font-semibold text-bad')}>{formatDate(e.date_of_joining)}</span>
        {e.overdue && <span className="block text-[12.5px] text-bad">Joined, not finished</span>}
      </td>
      <td className="hidden px-3 py-3.5 text-[13.5px] text-ink-2 lg:table-cell">
        {e.reminder_sent_at ? <>Sent {timeAgo(e.reminder_sent_at)}</> : <span className="text-ink-3">Not yet</span>}
      </td>
    </tr>
  )
}

/* ---------------------------------------------------------------- review one person */

export function OnboardingReviewPage() {
  const { id = '' } = useParams()
  const q = useQuery({ queryKey: ['onboarding', 'one', id], queryFn: () => onbApi.get(id) })
  if (q.isPending) return <div className="flex flex-col gap-6"><Skeleton className="h-36 rounded-2xl" /><Skeleton className="h-96 rounded-2xl" /></div>
  if (q.isError) {
    if (q.error instanceof ApiError && q.error.status === 404) return <NotFound />
    if (q.error instanceof ApiError && q.error.status === 403) return <NoAccess />
    return <Banner kind="bad">{q.error instanceof ApiError ? q.error.message : 'Couldn’t load.'}</Banner>
  }
  return <Review view={q.data} />
}

function Fact({ label, value, wide }: { label: string; value: React.ReactNode; wide?: boolean }) {
  return (
    <div className={cx('min-w-0', wide && 'sm:col-span-2')}>
      <dt className="text-[13px] font-medium text-ink-3">{label}</dt>
      <dd className={cx('mt-0.5 font-medium', wide ? 'break-words' : 'truncate')}>{value || <span className="text-bad">Missing</span>}</dd>
    </div>
  )
}

function Review({ view }: { view: OnboardingView }) {
  const e = view.employee
  const qc = useQueryClient()
  const toast = useToast()
  const [sendingBack, setSendingBack] = useState(false)
  const [rejecting, setRejecting] = useState<EmployeeDocument | null>(null)
  const [note, setNote] = useState('')
  const st = ONBOARDING_STATUS[view.status]
  const apply = async (v: OnboardingView) => {
    qc.setQueryData(['onboarding', 'one', e.id], v)
    qc.setQueryData(['employee', e.id], v.employee)
    await qc.invalidateQueries({ queryKey: ['onboarding', 'list'] })
    await qc.invalidateQueries({ queryKey: ['onboarding', 'summary'] })
  }
  const fail = (err: unknown) => toast('bad', err instanceof ApiError ? (Object.values(err.details)[0] ?? err.message) : 'That didn’t work.')
  const review = useMutation({
    mutationFn: ({ doc, status, note }: { doc: EmployeeDocument; status: 'verified' | 'rejected'; note?: string }) => onbApi.review(e.id, doc.id, status, note),
    onSuccess: async (v, a) => { await apply(v); setRejecting(null); setNote(''); toast('good', a.status === 'verified' ? 'Marked as verified.' : 'Marked as rejected.') },
    onError: fail,
  })
  const sendBack = useMutation({
    mutationFn: () => onbApi.sendBack(e.id, note.trim()),
    onSuccess: async (v) => { await apply(v); setSendingBack(false); setNote(''); toast('good', `Sent back to ${e.full_name.split(' ')[0]} with your note.`) },
    onError: fail,
  })
  const activate = useMutation({
    mutationFn: () => onbApi.activate(e.id),
    onSuccess: async (v) => { await apply(v); toast('good', `${e.full_name} is now fully active. They’ve been emailed.`) },
    onError: fail,
  })
  const [releasing, setReleasing] = useState(false)
  const [returningOffer, setReturningOffer] = useState(false)
  const release = useMutation({
    mutationFn: () => onbApi.releaseOffer(e.id),
    onSuccess: async (v) => { await apply(v); setReleasing(false); toast('good', `Offer letter emailed to ${e.full_name.split(' ')[0]}.`) },
    onError: fail,
  })
  const returnOffer = useMutation({
    mutationFn: () => onbApi.returnSignedOffer(e.id, note.trim()),
    onSuccess: async (v) => { await apply(v); setReturningOffer(false); setNote(''); toast('good', `Asked ${e.full_name.split(' ')[0]} to upload it again.`) },
    onError: fail,
  })
  const letterName = `Offer letter - ${e.full_name}.pdf`
  const [viewing, setViewing] = useState<ViewedFile | null>(null)
  const viewDoc = (docId: string, title: string, filename: string) => setViewing({ title, filename, path: onbApi.employeeFilePath(e.id, docId) })
  const resend = useMutation({
    mutationFn: () => onbApi.resendInvite(e.id),
    onSuccess: async (v) => { await apply(v); toast('good', `A new invite is on its way to ${e.personal_email}.`) },
    onError: fail,
  })
  // Roles: HR's choice until onboarding is complete (23 Nov 2026).
  const roleChoices = useAssignableRoles(view.can_change_roles)
  const [changingRoles, setChangingRoles] = useState(false)
  const [roleDraft, setRoleDraft] = useState<string[]>([])
  const saveRoles = useMutation({
    mutationFn: () => onbApi.setRoles(e.id, roleDraft),
    onSuccess: async (v) => { await apply(v); setChangingRoles(false); toast('good', `Role updated for ${e.full_name}.`) },
    onError: fail,
  })
  const [changingJoining, setChangingJoining] = useState(false)
  const [newJoiningDate, setNewJoiningDate] = useState('')
  const [joiningNote, setJoiningNote] = useState('')
  const changeJoining = useMutation({
    mutationFn: () => onbApi.changeJoiningDate(e.id, newJoiningDate, joiningNote.trim() || undefined),
    onSuccess: async (v) => {
      await apply(v)
      setChangingJoining(false)
      setJoiningNote('')
      toast('good', 'Joining date updated. Any previous offer letter was voided so you can issue a new one.')
    },
    onError: fail,
  })
  const [cancelling, setCancelling] = useState(false)
  const [cancelReason, setCancelReason] = useState('')
  const cancelOnb = useMutation({
    mutationFn: () => onbApi.cancelOnboarding(e.id, cancelReason.trim()),
    onSuccess: async (v) => {
      await apply(v)
      setCancelling(false)
      setCancelReason('')
      toast('good', `Onboarding cancelled for ${e.full_name}. Their temporary sign-in has been closed.`)
    },
    onError: fail,
  })
  const done = (key: string) => view.checklist.find((i) => i.key === key)?.done
  const a = e.address
  const download = async (docId: string) => {
    const doc = view.requirements.flatMap((r) => r.documents).find((d) => d.id === docId)
    if (doc) try { await empApi.downloadDocument(e.id, doc) } catch { toast('bad', 'Download failed.') }
  }

  return (
    <div className="flex flex-col gap-6">
      <Link to="/hr/onboarding" className="-mb-2 inline-flex items-center gap-1.5 self-start text-[14px] font-semibold text-ink-2 hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> Onboarding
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
              {e.date_of_joining && <>, joining {formatDate(e.date_of_joining)}</>}
              {e.reporting_manager ? <>, reports to {e.reporting_manager.full_name}</> : view.new_hire && view.status !== 'cancelled' ? <>, <span className="text-attention">no reporting manager yet</span></> : null}
            </p>
            <p className="mt-1.5 text-[13.5px] text-ink-3">
              {view.submitted_at ? `Submitted ${timeAgo(view.submitted_at)}` : view.status === 'invited' ? 'Hasn’t signed in yet' : 'Filling in their details'}
              {view.reminder_sent_at ? `. Reminder sent ${timeAgo(view.reminder_sent_at)}.` : view.reminder_due_on ? `. Reminder due ${formatDate(view.reminder_due_on)}.` : '.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {view.status === 'invited' && <Button variant="secondary" busy={resend.isPending} onClick={() => resend.mutate()}><Mail aria-hidden className="size-4" /> Send a new invite</Button>}
            {view.status === 'submitted' && <Button variant="secondary" onClick={() => setSendingBack(true)}><RotateCcw aria-hidden className="size-4" /> Send back</Button>}
            {view.status === 'submitted' && !view.new_hire && (
              <Button busy={activate.isPending} disabled={!view.can_activate} onClick={() => activate.mutate()}>
                <CheckCircle2 aria-hidden className="size-4" /> Verify and activate
              </Button>
            )}
            {/* New hires: an offer letter before the account is active (19 Nov 2026). */}
            {view.status === 'submitted' && view.new_hire && (
              <>
                <Button variant="secondary" onClick={() => onbApi.previewOffer(e.id, e.full_name).catch(() => toast('bad', 'Couldn’t open the letter.'))}>
                  <FileText aria-hidden className="size-4" /> Preview offer letter
                </Button>
                <Button disabled={!view.can_release_offer} onClick={() => setReleasing(true)}><Send aria-hidden className="size-4" /> Release offer letter</Button>
              </>
            )}
            {view.status === 'offer_signed' && (
              <>
                <Button variant="secondary" onClick={() => { setNote(''); setReturningOffer(true) }}><RotateCcw aria-hidden className="size-4" /> Ask to upload again</Button>
                <Button busy={activate.isPending} disabled={!view.can_activate} onClick={() => activate.mutate()}>
                  <CheckCircle2 aria-hidden className="size-4" /> Approve and activate
                </Button>
              </>
            )}
            {view.status !== 'active' && view.status !== 'cancelled' && view.new_hire && (
              <Menu
                label="More onboarding actions"
                items={[
                  {
                    label: 'Change joining date',
                    icon: CalendarClock,
                    onSelect: () => { setNewJoiningDate(e.date_of_joining ?? ''); setJoiningNote(''); setChangingJoining(true) },
                  },
                  {
                    label: 'Cancel onboarding',
                    icon: Ban,
                    onSelect: () => { setCancelReason(''); setCancelling(true) },
                  },
                ]}
                trigger={(p) => <Button {...p} variant="secondary"><MoreHorizontal aria-hidden className="size-4" /> More</Button>}
              />
            )}
          </div>
        </div>
        {view.status === 'submitted' && !view.new_hire && view.activate_blockers.length > 0 && (
          <div className="mt-5"><Banner kind="attention" title="Before you can activate">{view.activate_blockers.join(' ')}</Banner></div>
        )}
        {view.status === 'submitted' && view.new_hire && view.release_blockers.length > 0 && (
          <div className="mt-5"><Banner kind="attention" title="Before you can release the offer letter">{view.release_blockers.join(' ')}</Banner></div>
        )}
        {view.status === 'offer_signed' && view.activate_blockers.length > 0 && (
          <div className="mt-5">
            <Banner kind="attention" title="Before you can activate">
              <div className="flex flex-col gap-1.5">
                <ul className="list-disc pl-5">
                  {view.activate_blockers.map((b, i) => (
                    <li key={i}>
                      {b}{' '}
                      {b.toLowerCase().includes('reporting manager') && (
                        <Link className="font-semibold underline" to={`/hr/employees/${e.id}`}>Choose reporting manager in profile</Link>
                      )}
                      {b.toLowerCase().includes('salary') && (
                        <Link className="font-semibold underline" to={`/hr/payroll?view=salaries&employee=${e.id}`}>Revise salary</Link>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            </Banner>
          </div>
        )}
        {view.offer && (view.status === 'offer_released' || view.status === 'offer_signed') && (
          <div className="mt-5 flex flex-col gap-3 rounded-xl border border-line bg-surface-2 p-4 sm:flex-row sm:items-center">
            <span className="flex size-10 flex-none items-center justify-center rounded-xl bg-accent-soft text-accent-ink"><FileSignature aria-hidden className="size-5" /></span>
            <div className="min-w-0 flex-1">
              <p className="font-semibold">
                {view.status === 'offer_signed' ? 'Signed offer letter received. Open it, then approve it or ask for it again.' : `Waiting for ${e.full_name.split(' ')[0]} to sign and upload the offer letter.`}
              </p>
              <p className="text-[13.5px] text-ink-3">
                Offer letter sent {view.offer.released_at ? timeAgo(view.offer.released_at) : ''} to {e.personal_email}
                {view.offer.signed_at ? `. Signed copy uploaded ${timeAgo(view.offer.signed_at)}.` : '.'}
              </p>
              {view.status === 'offer_released' && view.note && <p className="mt-1 text-[13.5px] text-ink-2">You asked them to upload it again: “{view.note}”</p>}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" onClick={() => viewDoc(view.offer!.letter_id, 'Offer letter', letterName)}><Eye aria-hidden className="size-3.5" /> Offer letter</Button>
              {view.offer.signed_id && (
                <Button size="sm" onClick={() => viewDoc(view.offer!.signed_id!, 'Signed offer letter', view.offer!.signed_filename ?? 'Signed offer letter.pdf')}>
                  <Eye aria-hidden className="size-3.5" /> View signed copy
                </Button>
              )}
            </div>
          </div>
        )}
        {view.roles.length > 0 && (
          <div className="mt-5 flex flex-col gap-3 rounded-xl border border-line bg-surface-2 p-4 sm:flex-row sm:items-center">
            <span className="flex size-10 flex-none items-center justify-center rounded-xl bg-brand-tint text-brand-ink"><ShieldCheck aria-hidden className="size-5" /></span>
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-center gap-1.5 font-semibold">Role {view.roles.map((r) => <Tag key={r.code}>{r.name}</Tag>)}</p>
              <p className="text-[13.5px] text-ink-3">
                {view.can_change_roles
                  ? 'What they can see and do once they’re active. You can change it until onboarding is complete.'
                  : 'Onboarding is complete, so only the System Admin can change roles now.'}
              </p>
            </div>
            {view.can_change_roles && (
              <Button size="sm" variant="secondary" onClick={() => { setRoleDraft(view.roles.map((r) => r.code)); setChangingRoles(true) }}>
                <Pencil aria-hidden className="size-3.5" /> Change role
              </Button>
            )}
          </div>
        )}
        {view.status === 'returned' && view.note && (
          <div className="mt-5"><Banner kind="info" title="Sent back with this note">{view.note}</Banner></div>
        )}
        {view.status === 'active' && (
          <div className="mt-5"><Banner kind="good" title="Onboarding complete">
            {view.completed_at ? `Verified ${formatDateTime(view.completed_at)}. ` : ''}<Link className="font-semibold underline" to={`/hr/employees/${e.id}`}>Open their profile</Link>
          </Banner></div>
        )}
        {view.status === 'cancelled' && (
          <div className="mt-5"><Banner kind="bad" title="Onboarding cancelled">
            {view.cancelled_at ? `Cancelled ${formatDateTime(view.cancelled_at)}. ` : ''}
            {view.cancel_reason ? `Reason: “${view.cancel_reason}”. ` : ''}
            Temporary sign-in has been closed.
          </Banner></div>
        )}
      </Card>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
        <Card className="p-6">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-[17px] font-bold">Details</h2>
            <Link to={`/hr/employees/${e.id}`} className="inline-flex items-center gap-1.5 text-[14px] font-semibold text-brand hover:underline"><Pencil aria-hidden className="size-3.5" /> Edit in profile</Link>
          </div>
          <div className="flex flex-col gap-5">
            {[
              ['personal', 'Personal', [['Date of birth', e.date_of_birth && formatDate(e.date_of_birth)], ['Gender', e.gender ? GENDERS[e.gender] : 'Not given'], ['PAN', e.pan_masked ?? 'Not given']]],
              ['address', 'Contact and address', [['Mobile', e.mobile], ['Personal email', e.personal_email],
                ['Address', a?.address_line1 && [a.address_line1, a.address_line2, a.city, a.state, a.postal_code].filter(Boolean).join(', ')]]],
              ['emergency', 'Emergency contact', (e.emergency_contacts ?? []).length
                ? (e.emergency_contacts ?? []).map((c) => [c.relationship, `${c.name}, ${c.phone}`])
                : [['Contact', null]]],
              ['bank', 'Bank', [['Account', e.bank_account_masked], ['IFSC', e.bank_ifsc], ['Bank', e.bank_name]]],
            ].map(([key, title, facts]) => {
              const ok = key === 'address' ? done('address') && done('contact') : done(key as string)
              return (
                <section key={key as string}>
                  <h3 className="mb-2 flex items-center gap-2 text-[13.5px] font-bold">
                    {ok ? <Check aria-hidden className="size-4 text-good" strokeWidth={3} /> : <X aria-hidden className="size-4 text-bad" strokeWidth={3} />}
                    {title as string}
                  </h3>
                  <dl className="grid gap-x-6 gap-y-2.5 pl-6 sm:grid-cols-2">
                    {(facts as [string, React.ReactNode][]).map(([l, v], i) => <Fact key={`${l}-${i}`} label={l} value={v} wide={l === 'Address'} />)}
                  </dl>
                </section>
              )
            })}
          </div>
        </Card>

        <Card className="p-6">
          <h2 className="text-[17px] font-bold">Documents</h2>
          <p className="mb-4 text-[13.5px] text-ink-3">Open each file, then verify it or say what’s wrong.</p>
          {view.requirements.length === 0 ? <p className="text-ink-3">No document types are set up.</p> : (
            <ul className="flex flex-col gap-3">
              {view.requirements.map((r) => (
                <div key={r.type.id}>
                  <DocumentRow req={r} editable={false} onDownload={download} onView={(id) => {
                    const d = r.documents.find((x) => x.id === id)
                    if (d) viewDoc(id, r.type.name, d.original_filename)
                  }} />
                  {r.documents.filter((d) => d.review_status === 'pending').map((d) => (
                    <div key={d.id} className="-mt-1 flex flex-wrap items-center justify-end gap-2 rounded-b-xl border border-t-0 border-line bg-surface-2 px-4 py-2.5">
                      <span className="mr-auto text-[13px] font-medium text-ink-2">Opened it? Verify it or say what’s wrong.</span>
                      <Button size="sm" variant="danger-ghost" onClick={() => { setNote(''); setRejecting(d) }}><X aria-hidden className="size-3.5" /> Reject</Button>
                      <Button size="sm" busy={review.isPending && review.variables?.doc.id === d.id} onClick={() => review.mutate({ doc: d, status: 'verified' })}>
                        <Check aria-hidden className="size-3.5" /> Verify
                      </Button>
                    </div>
                  ))}
                </div>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Dialog open={changingRoles} onClose={() => setChangingRoles(false)} title={`Role for ${e.full_name}`}
        description="What they can see and do once they’re active. After onboarding is complete, only the System Admin can change it.">
        <form className="flex flex-col gap-4" onSubmit={(ev) => { ev.preventDefault(); if (roleDraft.length) saveRoles.mutate() }}>
          {roleChoices.data
            ? <RolePicker roles={roleChoices.data} value={roleDraft} onChange={setRoleDraft} error={roleDraft.length ? undefined : 'Choose at least one role.'} />
            : <Skeleton className="h-40" />}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setChangingRoles(false)}>Cancel</Button>
            <Button type="submit" busy={saveRoles.isPending} disabled={!roleDraft.length}>Save role</Button>
          </div>
        </form>
      </Dialog>

      <Dialog open={sendingBack} onClose={() => setSendingBack(false)} title="Send back for changes?"
        description={`${e.full_name} gets an email with your note and can edit again. Rejected documents show your reason.`}>
        <form className="flex flex-col gap-4" onSubmit={(ev) => { ev.preventDefault(); if (note.trim().length >= 3) sendBack.mutate() }}>
          <TextField label="What needs changing" value={note} onChange={(ev) => setNote(ev.target.value)} autoFocus placeholder="e.g. Please upload a clearer photo of your PAN card." />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setSendingBack(false)}>Cancel</Button>
            <Button type="submit" busy={sendBack.isPending} disabled={note.trim().length < 3}>Send back</Button>
          </div>
        </form>
      </Dialog>
      <FileViewer file={viewing} onClose={() => setViewing(null)} />
      <Dialog open={releasing} onClose={() => setReleasing(false)} title="Release the offer letter?"
        description={`The letter, with ${e.full_name}’s name and today’s date, is emailed to ${e.personal_email} as a PDF. Their details stay locked, and their account stays temporary until you approve the signed copy.`}>
        <div className="flex flex-col gap-4">
          <button type="button" className="self-start text-[14px] font-semibold text-brand hover:underline"
            onClick={() => onbApi.previewOffer(e.id, e.full_name).catch(() => toast('bad', 'Couldn’t open the letter.'))}>Preview the letter first</button>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setReleasing(false)}>Cancel</Button>
            <Button busy={release.isPending} onClick={() => release.mutate()}><Send aria-hidden className="size-4" /> Release and email</Button>
          </div>
        </div>
      </Dialog>
      <Dialog open={returningOffer} onClose={() => setReturningOffer(false)} title="Ask them to upload the signed letter again?"
        description={`${e.full_name} gets an email with your note and uploads the signed copy again.`}>
        <form className="flex flex-col gap-4" onSubmit={(ev) => { ev.preventDefault(); if (note.trim().length >= 3) returnOffer.mutate() }}>
          <TextField label="What’s wrong with it" value={note} onChange={(ev) => setNote(ev.target.value)} autoFocus placeholder="e.g. The letter isn’t signed." />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setReturningOffer(false)}>Cancel</Button>
            <Button type="submit" busy={returnOffer.isPending} disabled={note.trim().length < 3}>Send</Button>
          </div>
        </form>
      </Dialog>
      <Dialog open={!!rejecting} onClose={() => setRejecting(null)} title="Reject this document?" description={rejecting ? `${rejecting.title}: ${rejecting.original_filename}` : undefined}>
        <form className="flex flex-col gap-4" onSubmit={(ev) => { ev.preventDefault(); if (rejecting && note.trim()) review.mutate({ doc: rejecting, status: 'rejected', note: note.trim() }) }}>
          <TextField label="Reason (they’ll see this)" value={note} onChange={(ev) => setNote(ev.target.value)} autoFocus placeholder="e.g. The photo is blurry" />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRejecting(null)}>Cancel</Button>
            <Button type="submit" variant="danger" busy={review.isPending} disabled={!note.trim()}>Reject</Button>
          </div>
        </form>
      </Dialog>
      <Dialog open={changingJoining} onClose={() => setChangingJoining(false)} title="Change joining date?"
        description="Updates their joining date. Any previously released or signed offer letter is voided so you can release a fresh offer letter for them to sign again.">
        <form className="flex flex-col gap-4" onSubmit={(ev) => { ev.preventDefault(); if (newJoiningDate && newJoiningDate !== e.date_of_joining) changeJoining.mutate() }}>
          <TextField label="New joining date" type="date" value={newJoiningDate} onChange={(ev) => setNewJoiningDate(ev.target.value)} required autoFocus />
          <TextField label="Note (optional)" value={joiningNote} onChange={(ev) => setJoiningNote(ev.target.value)} placeholder="e.g. Notice period extended at previous company" />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setChangingJoining(false)}>Cancel</Button>
            <Button type="submit" busy={changeJoining.isPending} disabled={!newJoiningDate || newJoiningDate === e.date_of_joining}>Update joining date</Button>
          </div>
        </form>
      </Dialog>
      <Dialog open={cancelling} onClose={() => setCancelling(false)} title={`Cancel onboarding for ${e.full_name}?`}
        description="Closes their temporary sign-in immediately. Their record and Employee ID are kept for audit, and uploaded documents are deleted after 7 days.">
        <form className="flex flex-col gap-4" onSubmit={(ev) => { ev.preventDefault(); if (cancelReason.trim().length >= 3) cancelOnb.mutate() }}>
          <TextField label="Reason" value={cancelReason} onChange={(ev) => setCancelReason(ev.target.value)} autoFocus required placeholder="e.g. Candidate declined the offer" />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setCancelling(false)}>Keep open</Button>
            <Button type="submit" variant="danger" busy={cancelOnb.isPending} disabled={cancelReason.trim().length < 3}>Cancel onboarding</Button>
          </div>
        </form>
      </Dialog>
    </div>
  )
}

/* ---------------------------------------------------------------- settings */

function OnboardingSettings() {
  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
      <div className="flex flex-col gap-6">
        <ReminderSetting />
        <OfferSignatorySetting />
      </div>
      <DocumentTypes />
    </div>
  )
}

function OfferSignatorySetting() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['onboarding', 'offer-signatory'], queryFn: onbApi.getOfferSignatory })
  const [name, setName] = useState<string | null>(null)
  const [desig, setDesig] = useState<string | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [sigVersion, setSigVersion] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (file) {
      const url = URL.createObjectURL(file)
      setPreviewUrl(url)
      return () => URL.revokeObjectURL(url)
    }
    if (!q.data?.has_signature) {
      setPreviewUrl(null)
      return
    }
    let active = true
    let loadedUrl: string | null = null
    onbApi.fetchOfferSignature().then((blob) => {
      if (!active) return
      loadedUrl = URL.createObjectURL(blob)
      setPreviewUrl(loadedUrl)
    }).catch(() => { if (active) setPreviewUrl(null) })
    return () => {
      active = false
      if (loadedUrl) URL.revokeObjectURL(loadedUrl)
    }
  }, [file, q.data?.has_signature, sigVersion])

  const currentName = name ?? q.data?.director_name ?? ''
  const currentDesig = desig ?? q.data?.director_designation ?? 'Director'
  const dirty = name !== null || desig !== null || file !== null
  const canSave = currentName.trim().length >= 2 && currentDesig.trim().length >= 2 && (!!file || !!q.data?.has_signature)

  const save = useMutation({
    mutationFn: () => onbApi.putOfferSignatory(currentName.trim(), currentDesig.trim(), file),
    onSuccess: async (v) => {
      qc.setQueryData(['onboarding', 'offer-signatory'], v)
      setName(null)
      setDesig(null)
      setFile(null)
      setSigVersion((n) => n + 1)
      await qc.invalidateQueries({ queryKey: ['onboarding', 'one'] })
      toast('good', 'Director’s signature settings saved.')
    },
    onError: (e) => toast('bad', e instanceof ApiError ? (Object.values(e.details)[0] ?? e.message) : 'Couldn’t save signature settings.'),
  })

  return (
    <Card className="p-6">
      <div className="mb-1 flex items-center gap-2.5">
        <span className="flex size-9 items-center justify-center rounded-lg bg-accent-soft text-accent-ink"><FileSignature aria-hidden className="size-[18px]" /></span>
        <h2 className="text-[16px] font-bold">Director’s offer letter signature</h2>
      </div>
      <p className="mb-5 text-[13.5px] text-ink-2">Uploaded once and printed automatically on every offer letter PDF alongside the Director’s name and designation.</p>
      {q.isPending ? <Skeleton className="h-36" /> : (
        <form className="flex flex-col gap-4" onSubmit={(ev) => { ev.preventDefault(); if (canSave) save.mutate() }}>
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label="Director’s name" value={currentName} onChange={(e) => setName(e.target.value)} placeholder="e.g. Rajesh Kumar" required />
            <TextField label="Designation" value={currentDesig} onChange={(e) => setDesig(e.target.value)} placeholder="e.g. Managing Director" required />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface-2 p-3.5">
            {previewUrl ? (
              <img src={previewUrl} alt="Director signature preview" className="h-12 max-w-[200px] rounded bg-white object-contain px-2 py-1" />
            ) : (
              <span className="text-[13.5px] text-ink-3">No signature image uploaded yet (PNG or JPG).</span>
            )}
            <div>
              <input ref={inputRef} type="file" accept="image/png,image/jpeg,.png,.jpg,.jpeg" className="sr-only"
                onChange={(e) => { const f = e.target.files?.[0]; if (f) setFile(f); e.target.value = '' }} />
              <Button size="sm" variant="secondary" onClick={() => inputRef.current?.click()}>
                <Upload aria-hidden className="size-3.5" /> {q.data?.has_signature || file ? 'Replace image' : 'Upload signature'}
              </Button>
            </div>
          </div>
          <div className="flex justify-end">
            <Button type="submit" busy={save.isPending} disabled={!dirty || !canSave}>Save signatory</Button>
          </div>
        </form>
      )}
    </Card>
  )
}

function ReminderSetting() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['onboarding', 'settings'], queryFn: onbApi.getSettings })
  const [days, setDays] = useState<string | null>(null)
  const [when, setWhen] = useState<'before' | 'after' | null>(null)
  const offset = q.data?.reminder_offset_days ?? 0
  const d = days ?? String(Math.abs(offset))
  const w = when ?? (offset > 0 ? 'after' : 'before')
  const save = useMutation({
    mutationFn: () => onbApi.putSettings((w === 'before' ? -1 : 1) * Number(d || 0)),
    onSuccess: (v) => { qc.setQueryData(['onboarding', 'settings'], v); setDays(null); setWhen(null); toast('good', 'Reminder timing saved.') },
    onError: (e) => toast('bad', e instanceof ApiError ? 'Choose between 30 days before and 60 days after joining.' : 'Couldn’t save.'),
  })
  return (
    <Card className="p-6">
      <div className="mb-1 flex items-center gap-2.5">
        <span className="flex size-9 items-center justify-center rounded-lg bg-brand-soft text-brand-ink"><BellRing aria-hidden className="size-[18px]" /></span>
        <h2 className="text-[16px] font-bold">Reminder email</h2>
      </div>
      <p className="mb-5 text-[13.5px] text-ink-2">One reminder per new hire, sent only if their onboarding isn’t finished. Checked every hour.</p>
      {q.isPending ? <Skeleton className="h-11" /> : (
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
          <TextField label="Days" type="number" min={0} max={60} value={d} onChange={(e) => setDays(e.target.value)} className="w-24" inputClassName="tabular" />
          <div className="flex flex-col gap-1.5">
            <label htmlFor="rem-when" className="text-[13.5px] font-semibold">When</label>
            <select id="rem-when" value={w} onChange={(e) => setWhen(e.target.value as 'before' | 'after')}
              className="h-11 rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
              <option value="before">before joining</option>
              <option value="after">after joining</option>
            </select>
          </div>
          <Button type="submit" busy={save.isPending} disabled={days === null && when === null}>Save</Button>
        </form>
      )}
      {d === '0' && <p className="mt-3 text-[13px] text-ink-3">Sent on the joining date itself.</p>}
    </Card>
  )
}

function DocumentTypes() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['document-types'], queryFn: onbApi.listTypes })
  const [editing, setEditing] = useState<DocumentType | 'new' | null>(null)
  const update = useMutation({
    mutationFn: ({ t, body }: { t: DocumentType; body: Parameters<typeof onbApi.updateType>[1] }) => onbApi.updateType(t.id, body),
    // Show the change at once; put it back if the server refuses.
    onMutate: ({ t, body }) => {
      const before = qc.getQueryData<DocumentType[]>(['document-types'])
      qc.setQueryData<DocumentType[]>(['document-types'], (list) => list?.map((x) => (x.id === t.id ? { ...x, ...body } : x)))
      return { before }
    },
    onError: (e, _v, ctx) => {
      if (ctx?.before) qc.setQueryData(['document-types'], ctx.before)
      toast('bad', e instanceof ApiError ? e.message : 'Couldn’t save.')
    },
    onSettled: async () => { await qc.invalidateQueries({ queryKey: ['document-types'] }); await qc.invalidateQueries({ queryKey: ['onboarding'] }) },
  })
  return (
    <Card>
      <div className="flex items-start justify-between gap-3 border-b border-line px-6 py-4">
        <div>
          <h2 className="text-[16px] font-bold">Documents to collect</h2>
          <p className="text-[13.5px] text-ink-3">Required ones must be uploaded before a new hire can submit, and verified before you activate them.</p>
        </div>
        <Button size="sm" onClick={() => setEditing('new')}><Plus aria-hidden className="size-3.5" /> Add</Button>
      </div>
      {q.isPending ? <div className="p-6"><Skeleton className="h-40" /></div> : (
        <ul className="divide-y divide-line">
          {(q.data ?? []).map((t) => (
            <li key={t.id} className={cx('flex flex-wrap items-center gap-3 px-6 py-3.5', !t.is_active && 'opacity-60')}>
              <div className="min-w-0 flex-1">
                <p className="font-semibold">{t.name} {!t.is_active && <Tag>Off</Tag>}</p>
                {t.description && <p className="truncate text-[13px] text-ink-3">{t.description}</p>}
              </div>
              <label className="flex cursor-pointer items-center gap-2 text-[13.5px] font-semibold">
                <input type="checkbox" className="size-4 accent-[var(--brand)]" checked={t.is_mandatory} disabled={!t.is_active}
                  onChange={(e) => update.mutate({ t, body: { is_mandatory: e.target.checked } })} />
                Required
              </label>
              <Menu label={`Options for ${t.name}`}
                items={[
                  { label: 'Edit', icon: Pencil, onSelect: () => setEditing(t) },
                  t.is_active
                    ? { label: 'Stop collecting', icon: PowerOff, onSelect: () => update.mutate({ t, body: { is_active: false } }) }
                    : { label: 'Collect again', icon: Power, onSelect: () => update.mutate({ t, body: { is_active: true } }) },
                ]}
                trigger={(p) => <Button {...p} variant="ghost" size="icon"><MoreHorizontal aria-hidden className="size-[18px]" /></Button>} />
            </li>
          ))}
        </ul>
      )}
      {editing && <TypeDialog value={editing} onClose={() => setEditing(null)} />}
    </Card>
  )
}

function TypeDialog({ value, onClose }: { value: DocumentType | 'new'; onClose: () => void }) {
  const qc = useQueryClient()
  const isNew = value === 'new'
  const [name, setName] = useState(isNew ? '' : value.name)
  const [description, setDescription] = useState(isNew ? '' : value.description ?? '')
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => (isNew ? onbApi.createType({ name, description: description || null }) : onbApi.updateType(value.id, { name, description: description || null })),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['document-types'] }); onClose() },
    onError: (e) => setError(e instanceof ApiError ? (e.details.name ?? e.message) : 'Couldn’t save.'),
  })
  return (
    <Dialog open onClose={onClose} title={isNew ? 'Add a document type' : `Edit ${value.name}`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (name.trim().length >= 2) save.mutate(); else setError('Enter a name.') }}>
        <TextField label="Name" value={name} onChange={(e) => { setName(e.target.value); setError(null) }} error={error ?? undefined} autoFocus placeholder="e.g. Passport" />
        <TextField label="What to upload (optional)" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Shown to the new hire" />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={save.isPending}>{isNew ? 'Add' : 'Save'}</Button>
        </div>
      </form>
    </Dialog>
  )
}
