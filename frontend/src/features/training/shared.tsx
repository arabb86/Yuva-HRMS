import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, BookOpen, CheckCircle2, Download, ExternalLink, FileText, Link2, Search, Type, UserMinus } from 'lucide-react'

import * as trApi from '@/api/training'
import { ApiError, downloadFile } from '@/api/client'
import type { StepKind, TrainingAssignment, TrainingDetail, TrainingState, TrainingStep } from '@/api/types'
import { Avatar, Banner, Button, Dialog, Drawer, EmptyState, Segmented, Skeleton, StatusPill, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { cx } from '@/lib/cx'
import { formatDateTime } from '@/lib/format'
import { formatBytes, formatDate } from '@/lib/labels'

type Tone = 'good' | 'attention' | 'bad' | 'neutral' | 'brand'

export const STATE: Record<TrainingState, { label: string; tone: Tone }> = {
  not_started: { label: 'Not started', tone: 'neutral' },
  in_progress: { label: 'In progress', tone: 'brand' },
  completed: { label: 'Completed', tone: 'good' },
}

export const SOURCE: Record<TrainingAssignment['source'], string> = {
  person: 'Assigned by HR',
  department: 'Assigned to their department',
  new_joiner: 'New joiner training',
}

export const MY_SOURCE: Record<TrainingAssignment['source'], string> = {
  person: 'Assigned to you',
  department: 'Assigned to your department',
  new_joiner: 'Assigned to you as a new joiner',
}

export const KIND: Record<StepKind, { label: string; icon: typeof FileText }> = {
  document: { label: 'Document', icon: FileText },
  link: { label: 'Link', icon: Link2 },
  text: { label: 'Reading', icon: Type },
  quiz: { label: 'Quiz', icon: CheckCircle2 },
}

export const areaCls = 'min-h-24 w-full rounded-[10px] border border-line-2 bg-surface px-3.5 py-2.5 text-[14.5px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'
export const selectCls = 'h-10 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15'

export function errText(e: unknown, fallback = 'That didn’t work.') {
  if (!(e instanceof ApiError)) return fallback
  const first = Object.values(e.details ?? {})[0]
  return first && !e.message.includes(first) ? `${e.message} ${first}` : e.message
}

export function StatePill({ a }: { a: Pick<TrainingAssignment, 'state' | 'overdue'> }) {
  if (a.overdue) return <StatusPill tone="bad">Overdue</StatusPill>
  return <StatusPill tone={STATE[a.state].tone}>{STATE[a.state].label}</StatusPill>
}

export function Progress({ done, total, className }: { done: number; total: number; className?: string }) {
  const pct = total ? Math.round((done / total) * 100) : 0
  return (
    <span className={cx('flex items-center gap-2.5', className)} title={`${done} of ${total} steps done`}>
      <span className="block h-1.5 w-20 flex-none overflow-hidden rounded-full bg-surface-3" role="progressbar" aria-valuemin={0} aria-valuemax={total}
        aria-valuenow={done} aria-label="Steps done">
        <span className={cx('block h-full rounded-full', done === total && total ? 'bg-good' : 'bg-brand')} style={{ width: `${pct}%` }} />
      </span>
      <span className="tabular text-[13px] text-ink-3">{done}/{total}</span>
    </span>
  )
}

export function dueText(a: Pick<TrainingAssignment, 'due_date' | 'completed_at' | 'overdue'>) {
  if (a.completed_at) return `Completed ${formatDate(a.completed_at.slice(0, 10))}`
  if (!a.due_date) return 'No due date'
  return a.overdue ? `Was due ${formatDate(a.due_date)}` : `Due ${formatDate(a.due_date)}`
}

/** What a step shows: the text, the link, or the file. */
export function StepContent({ step, download }: { step: TrainingStep; download?: () => Promise<void> }) {
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  return (
    <div className="flex min-w-0 flex-col gap-2.5">
      {step.body && <p className="text-[14.5px] break-words whitespace-pre-line text-ink-2">{step.body}</p>}
      {step.kind === 'link' && step.url && (
        <a href={step.url} target="_blank" rel="noopener noreferrer"
          className="inline-flex max-w-full items-center gap-1.5 self-start rounded-lg text-[14px] font-semibold text-brand hover:underline">
          <ExternalLink aria-hidden className="size-4 flex-none" /><span className="truncate">Open {hostOf(step.url)}</span>
        </a>
      )}
      {step.kind === 'document' && download && (
        <div className="flex flex-wrap items-center gap-3 self-start rounded-xl border border-line px-3 py-2">
          <FileText aria-hidden className="size-5 flex-none text-ink-3" />
          <span className="min-w-0 text-[14px]"><span className="block truncate font-medium">{step.file_name}</span>
            {step.file_size !== null && <span className="block text-[12px] text-ink-3">{formatBytes(step.file_size)}</span>}</span>
          <Button size="sm" variant="secondary" busy={busy} onClick={async () => {
            setBusy(true)
            try { await download() } catch { toast('bad', 'Couldn’t download.') } finally { setBusy(false) }
          }}><Download aria-hidden className="size-4" /> Download</Button>
        </div>
      )}
    </div>
  )
}

export function hostOf(url: string) {
  try { return new URL(url).host.replace(/^www\./, '') } catch { return 'link' }
}

/* ---------------------------------------------------------------- progress table (HR) */

type StateFilter = 'all' | 'open' | 'overdue' | 'completed'

export function Tracker({ programId, departments, programs, showProgram = true }: {
  programId?: string
  departments?: { id: string; name: string }[]
  programs?: { id: string; title: string }[]
  showProgram?: boolean
}) {
  const [state, setState] = useState<StateFilter>('all')
  const [q, setQ] = useState('')
  const [program, setProgram] = useState('')
  const [dept, setDept] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const query = { program_id: programId || program || undefined, department_id: dept || undefined, state: state === 'all' ? undefined : state }
  const list = useQuery({ queryKey: ['training', 'track', query], queryFn: () => trApi.track(query) })
  const rows = (list.data ?? []).filter((a) => {
    const t = q.trim().toLowerCase()
    return !t || a.employee.full_name.toLowerCase().includes(t) || a.employee.employee_id.toLowerCase().includes(t)
  })
  return (
    <>
      <div className={cx('flex flex-col gap-3 border-b border-line p-4', showProgram && 'xl:flex-row xl:items-center')}>
        <Segmented<StateFilter> label="Show" value={state} onChange={setState} options={[
          { value: 'all', label: 'Everyone' }, { value: 'open', label: 'Not finished' }, { value: 'overdue', label: 'Overdue' },
          { value: 'completed', label: 'Completed' },
        ]} />
        <div className={cx('grid grid-cols-1 gap-2', (programs || departments) && 'sm:grid-cols-3', showProgram && 'xl:ml-auto xl:flex')}>
          {programs && (
            <select aria-label="Training" value={program} onChange={(e) => setProgram(e.target.value)} className={cx(selectCls, 'xl:w-52')}>
              <option value="">All trainings</option>
              {programs.map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
            </select>
          )}
          {departments && (
            <select aria-label="Department" value={dept} onChange={(e) => setDept(e.target.value)} className={cx(selectCls, 'xl:w-44')}>
              <option value="">All departments</option>
              {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          )}
          <div className={cx('relative', showProgram && 'xl:w-56')}>
            <label htmlFor={`tr-search-${programId ?? 'all'}`} className="sr-only">Search people</label>
            <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
            <input id={`tr-search-${programId ?? 'all'}`} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or Employee ID"
              className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
          </div>
        </div>
      </div>
      {list.isPending ? (
        <div className="flex flex-col gap-3 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</div>
      ) : list.isError ? (
        <div className="p-5"><Banner kind="bad">{errText(list.error, 'Couldn’t load.')}</Banner></div>
      ) : rows.length === 0 ? (
        <EmptyState icon={BookOpen} title={q || state !== 'all' || program || dept ? 'No one matches' : 'No one is assigned yet'}>
          {q || state !== 'all' || program || dept ? 'Try a different filter.' : 'Assign a published training to people or departments to track it here.'}
        </EmptyState>
      ) : (
        <div className="overflow-x-auto">
          <table className={cx('w-full text-left text-[14.5px]', showProgram && 'md:min-w-[760px]')}>
            <thead>
              <tr className="text-[12.5px] font-semibold text-ink-3">
                <th scope="col" className="px-5 pt-4 pb-2 font-semibold">Person</th>
                {showProgram && <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">Training</th>}
                <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold sm:table-cell">Progress</th>
                <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold lg:table-cell">Due</th>
                <th scope="col" className="px-5 pt-4 pb-2 text-right font-semibold">Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((a) => (
                <tr key={a.id} onClick={() => setOpen(a.id)} className={cx('cursor-pointer border-t border-line hover:bg-surface-2/60', a.overdue && 'bg-bad-soft/30')}>
                  <td className="px-5 py-3">
                    <button type="button" onClick={(e) => { e.stopPropagation(); setOpen(a.id) }} className="flex items-center gap-3 text-left">
                      <Avatar name={a.employee.full_name} seed={a.employee.id} size={32} />
                      <span className="min-w-0"><span className="block font-semibold">{a.employee.full_name}</span>
                        <span className="block text-[12.5px] text-ink-3">{a.employee.employee_id}{a.employee.department && ` · ${a.employee.department.name}`}</span>
                        {showProgram && <span className="block text-[12.5px] text-ink-2 md:hidden">{a.program.title}</span>}</span>
                    </button>
                  </td>
                  {showProgram && <td className="hidden px-3 py-3 md:table-cell">{a.program.title}</td>}
                  <td className="hidden px-3 py-3 sm:table-cell"><Progress done={a.steps_done} total={a.steps_total} /></td>
                  <td className={cx('hidden px-3 py-3 text-[13.5px] lg:table-cell', a.overdue ? 'font-semibold text-bad' : 'text-ink-2')}>
                    {a.completed_at ? formatDate(a.completed_at.slice(0, 10)) : a.due_date ? formatDate(a.due_date) : '—'}
                  </td>
                  <td className="px-5 py-3 text-right"><StatePill a={a} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <AssignmentDrawer id={open} onClose={() => setOpen(null)} />
    </>
  )
}

/* ---------------------------------------------------------------- one person's progress */

export function AssignmentDrawer({ id, onClose }: { id: string | null; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const one = useQuery({ queryKey: ['training', 'assignment', id], queryFn: () => trApi.assignment(id!), enabled: !!id })
  const [completing, setCompleting] = useState(false)
  const [removing, setRemoving] = useState(false)
  const [actionDlg, setActionDlg] = useState<'allow-attempt' | 'due-date' | 'retake' | 'escalate' | 'refresher' | null>(null)
  const a = one.data
  const refresh = () => qc.invalidateQueries({ queryKey: ['training'] })
  const remove = useMutation({
    mutationFn: () => trApi.unassign(id!),
    onSuccess: async () => { toast('good', 'Training removed from this person.'); setRemoving(false); onClose(); await refresh() },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <>
    <Drawer open={!!id} onClose={onClose} title={a ? a.employee.full_name : 'Training'} description={a?.program.title}
      footer={a && (a.can_complete || a.can_unassign || a.completed_at) ? (
        <div className="flex flex-wrap gap-2">
          {a.can_unassign && <Button variant="ghost" onClick={() => setRemoving(true)}><UserMinus aria-hidden className="size-4" /> Remove</Button>}
          {!a.completed_at && (
            <>
              {(a.quiz_locked || (a.quiz_attempts?.length ?? 0) > 0) && (
                <Button size="sm" variant="secondary" onClick={() => setActionDlg('allow-attempt')}>Allow attempt</Button>
              )}
              <Button size="sm" variant="secondary" onClick={() => setActionDlg('due-date')}>Due date</Button>
              {(a.quiz_attempts?.length ?? 0) > 0 && (
                <Button size="sm" variant="secondary" onClick={() => setActionDlg('retake')}>Retake</Button>
              )}
              <Button size="sm" variant="secondary" onClick={() => setActionDlg('escalate')}>Escalate</Button>
            </>
          )}
          {a.can_complete && <Button onClick={() => setCompleting(true)}><CheckCircle2 aria-hidden className="size-4" /> Mark complete</Button>}
          {a.completed_at && <Button variant="secondary" onClick={() => setActionDlg('refresher')}>Assign refresher</Button>}
        </div>
      ) : undefined}>
      {one.isPending ? <Skeleton className="h-64" /> : one.isError ? <Banner kind="bad">{errText(one.error, 'Couldn’t load.')}</Banner> : a && (
        <div className="flex flex-col gap-5">
          <div className="flex flex-wrap items-center gap-3"><StatePill a={a} /><Progress done={a.steps_done} total={a.steps_total} /></div>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-[13.5px]">
            <div><dt className="text-ink-3">Assigned</dt><dd className="font-medium">{formatDate(a.assigned_at.slice(0, 10))}</dd></div>
            <div><dt className="text-ink-3">How</dt><dd className="font-medium">{SOURCE[a.source]}</dd></div>
            <div><dt className="text-ink-3">Due</dt><dd className={cx('font-medium', a.overdue && 'text-bad')}>{a.due_date ? formatDate(a.due_date) : 'No due date'}</dd></div>
            <div><dt className="text-ink-3">Started</dt><dd className="font-medium">{a.started_at ? formatDateTime(a.started_at) : 'Not yet'}</dd></div>
            {a.completed_at && <div className="col-span-2"><dt className="text-ink-3">Completed</dt><dd className="font-medium">
              {formatDateTime(a.completed_at)}{a.completed_by_hr && ` · marked complete by ${a.completed_by}`}</dd></div>}
          </dl>
          {a.completion_note && <Banner kind="info" title="HR note">{a.completion_note}</Banner>}
          {a.evidence_name && (
            <Button size="sm" variant="secondary" className="self-start"
              onClick={async () => { try { await downloadFile(trApi.evidencePath(a.id), a.evidence_name!) } catch { toast('bad', 'Download failed.') } }}>
              <Download aria-hidden className="size-4" /> Evidence: {a.evidence_name}
            </Button>
          )}
          {(a.quiz_attempts?.length ?? 0) > 0 && (
            <div className="rounded-xl border border-line p-3 text-[13px]">
              <p className="font-semibold">Quiz: {a.attempts_used ?? 0}/{a.attempts_allowed ?? 3} attempts · Best {a.best_score ?? 0}%</p>
              {a.quiz_locked && <p className="text-bad">Locked after failed attempts.</p>}
            </div>
          )}
          {a.refresher_reason && <Banner kind="info" title="Refresher">{a.refresher_reason}</Banner>}
          {(a.events?.length ?? 0) > 0 && (
            <div>
              <h3 className="mb-1.5 text-[13px] font-bold tracking-wide text-ink-3 uppercase">History</h3>
              <ul className="flex flex-col gap-1 text-[12.5px] text-ink-2">
                {a.events!.map((e, idx) => (
                  <li key={idx}><span className="capitalize">{e.action.replaceAll('_', ' ')}</span>{e.by ? ` by ${e.by}` : ''} · {formatDateTime(e.at)}{e.note ? `: ${e.note}` : ''}</li>
                ))}
              </ul>
            </div>
          )}
          <div>
            <h3 className="mb-2 text-[13px] font-bold tracking-wide text-ink-3 uppercase">Steps</h3>
            <ol className="flex flex-col divide-y divide-line rounded-xl border border-line">
              {a.steps.map((s, i) => {
                const K = KIND[s.kind].icon
                return (
                  <li key={s.id} className="flex items-start gap-3 px-3.5 py-3">
                    <span className={cx('mt-0.5 grid size-6 flex-none place-items-center rounded-full text-[12px] font-bold',
                      s.done ? 'bg-good text-white' : 'bg-surface-3 text-ink-3')} aria-hidden>{s.done ? '✓' : i + 1}</span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-1.5 font-medium"><K aria-hidden className="size-4 flex-none text-ink-3" />{s.title}</span>
                      <span className="block text-[12.5px] text-ink-3">{s.done ? `Done ${formatDateTime(s.done_at)}` : 'Not done'}</span>
                    </span>
                  </li>
                )
              })}
            </ol>
          </div>
        </div>
      )}
    </Drawer>
      {a && <CompleteDialog open={completing} a={a} onClose={() => setCompleting(false)} onDone={refresh} />}
      {a && actionDlg && <AssignmentActionDialog action={actionDlg} a={a} onClose={() => setActionDlg(null)} onDone={refresh} />}
      {a && (
        <Dialog open={removing} onClose={() => setRemoving(false)} title="Remove this training?"
          description={`${a.employee.full_name} will no longer see “${a.program.title}”. Their progress so far is discarded.`}>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setRemoving(false)}>Keep</Button>
            <Button variant="danger" busy={remove.isPending} onClick={() => remove.mutate()}>Remove</Button>
          </div>
        </Dialog>
      )}
    </>
  )
}

function AssignmentActionDialog({ action, a, onClose, onDone }: {
  action: 'allow-attempt' | 'due-date' | 'retake' | 'escalate' | 'refresher'; a: TrainingDetail; onClose: () => void; onDone: () => Promise<void>
}) {
  const [note, setNote] = useState('')
  const [due, setDue] = useState(a.due_date ?? '')
  const toast = useToast()
  const titles = {
    'allow-attempt': 'Allow another quiz attempt',
    'due-date': 'Change due date',
    retake: 'Require retake',
    escalate: 'Escalate to Director',
    refresher: 'Assign refresher',
  }
  const m = useMutation({
    mutationFn: () => {
      const n = note.trim()
      if (action === 'allow-attempt') return trApi.allowAttempt(a.id, n)
      if (action === 'due-date') return trApi.changeDueDate(a.id, due, n)
      if (action === 'retake') return trApi.requireRetake(a.id, n)
      if (action === 'escalate') return trApi.escalate(a.id, n)
      return trApi.assignRefresher(a.id, { due_date: due || null, note: n })
    },
    onSuccess: async () => { toast('good', 'Updated.'); onClose(); await onDone() },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <Dialog open onClose={onClose} title={titles[action]}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (note.trim().length >= 3) m.mutate() }}>
        {(action === 'due-date' || action === 'refresher') && (
          <TextField label={action === 'due-date' ? 'New due date' : 'Due date (optional)'} type="date" value={due}
            required={action === 'due-date'} onChange={(e) => setDue(e.target.value)} />
        )}
        <TextField label="Reason / note" value={note} onChange={(e) => setNote(e.target.value)} autoFocus required minLength={3} maxLength={500} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending} disabled={note.trim().length < 3 || (action === 'due-date' && !due)}>Confirm</Button>
        </div>
      </form>
    </Dialog>
  )
}

function CompleteDialog({ open, a, onClose, onDone }: { open: boolean; a: TrainingDetail; onClose: () => void; onDone: () => Promise<void> }) {
  const [note, setNote] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState('')
  const toast = useToast()
  const m = useMutation({
    mutationFn: () => trApi.complete(a.id, note, file!),
    onSuccess: async () => { toast('good', 'Marked complete.'); onClose(); setNote(''); setFile(null); await onDone() },
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open={open} onClose={onClose} title="Mark as complete?"
      description={`Requires both a reason and an evidence file (for example a certificate).`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (!file) return; setError(''); m.mutate() }}>
        <TextField label="Reason" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Attended the session on 12 Nov"
          required minLength={3} maxLength={500} error={error || undefined} />
        <label className="flex flex-col gap-1 text-[13.5px] font-medium">
          <span>Evidence file (PDF, Office, JPG, PNG)</span>
          <input type="file" required onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-[13.5px]" />
        </label>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending} disabled={!file || note.trim().length < 3}>Mark complete</Button>
        </div>
      </form>
    </Dialog>
  )
}

export function OverdueNote({ count }: { count: number }) {
  if (!count) return null
  return (
    <span className="inline-flex items-center gap-1 text-[13px] font-semibold text-bad">
      <AlertTriangle aria-hidden className="size-3.5" />{count} overdue
    </span>
  )
}

export const downloadStep = (path: string, name: string | null) => downloadFile(path, name || 'document')
