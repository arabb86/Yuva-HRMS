import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Archive, ArrowDown, ArrowLeft, ArrowUp, BookOpen, Eye, MoreHorizontal, Pencil, Plus, Rocket, RotateCcw, Search, Sparkles, Trash2, UserPlus, X,
} from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import * as empApi from '@/api/employees'
import * as trApi from '@/api/training'
import type { EmployeeListItem, Program, ProgramListItem, ProgramStatus, StepKind, TrainingStep } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, EmptyState, Menu, PageHeader, Segmented, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { timeAgo } from '@/lib/format'
import { KIND, OverdueNote, StepContent, Tracker, areaCls, downloadStep, errText } from './shared'

const PROGRAM_STATUS: Record<ProgramStatus, { label: string; tone: 'neutral' | 'good' | 'attention' }> = {
  draft: { label: 'Draft', tone: 'attention' },
  published: { label: 'Published', tone: 'good' },
  archived: { label: 'Archived', tone: 'neutral' },
}

/* ---------------------------------------------------------------- the HR page */

export function HrTrainingPage() {
  const [params, setParams] = useSearchParams()
  const view = params.get('view') === 'progress' ? 'progress' : 'programs'
  const set = (v: string) => { const n = new URLSearchParams(params); if (v === 'programs') n.delete('view'); else n.set('view', v); setParams(n, { replace: true }) }
  const [creating, setCreating] = useState(false)
  const all = useQuery({ queryKey: ['training', 'programs', 'all'], queryFn: () => trApi.programs('all') })
  const depts = useQuery({ queryKey: ['org', 'departments', 'active'], queryFn: () => empApi.listOrg('departments', false), enabled: view === 'progress' })
  return (
    <>
      <PageHeader title="Training" description="Build trainings from documents, links and text, assign them, and follow who has finished."
        actions={<Button onClick={() => setCreating(true)}><Plus aria-hidden className="size-[18px]" /> New training</Button>} />
      <div className="mb-5">
        <Segmented label="View" value={view} onChange={set} options={[{ value: 'programs', label: 'Trainings' }, { value: 'progress', label: 'Progress' }]} />
      </div>
      {view === 'progress' ? (
        <div className="flex flex-col gap-6">
          <Card><Tracker departments={depts.data} programs={all.data?.filter((p) => p.counts.assigned > 0)} /></Card>
          <HrRecommendationsCard />
        </div>
      ) : <ProgramList onNew={() => setCreating(true)} />}
      <ProgramDialog open={creating} onClose={() => setCreating(false)} />
    </>
  )
}

type Filter = 'active' | 'archived'

function ProgramList({ onNew }: { onNew: () => void }) {
  const [filter, setFilter] = useState<Filter>('active')
  const list = useQuery({ queryKey: ['training', 'programs', filter], queryFn: () => trApi.programs(filter === 'archived' ? 'archived' : undefined) })
  return (
    <div className="flex flex-col gap-4">
      <div><Segmented<Filter> label="Which trainings" value={filter} onChange={setFilter} options={[{ value: 'active', label: 'Current' }, { value: 'archived', label: 'Archived' }]} /></div>
      {list.isPending ? <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-44 rounded-2xl" />)}</div>
        : list.isError ? <Banner kind="bad">{errText(list.error, 'Couldn’t load.')}</Banner>
          : !list.data.length ? (
            <Card><EmptyState icon={BookOpen} title={filter === 'archived' ? 'Nothing archived' : 'No trainings yet'}
              action={filter === 'active' ? <Button onClick={onNew}><Plus aria-hidden className="size-4" /> New training</Button> : undefined}>
              {filter === 'archived' ? 'Trainings you archive appear here with their history.'
                : 'Create a training, add documents, links or text, publish it, then assign it to people or departments.'}
            </EmptyState></Card>
          ) : (
            <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {list.data.map((p) => <li key={p.id}><ProgramCard p={p} /></li>)}
            </ul>
          )}
    </div>
  )
}

function ProgramCard({ p }: { p: ProgramListItem }) {
  const c = p.counts
  const pct = c.assigned ? Math.round((c.completed / c.assigned) * 100) : 0
  return (
    <Link to={`/hr/training/${p.id}`} className="flex h-full flex-col gap-3 rounded-2xl border border-line bg-surface p-5 shadow-card transition-colors hover:border-ink-3">
      <div className="flex items-start gap-2">
        <h2 className="min-w-0 flex-1 text-[16px] leading-snug font-bold">{p.title}</h2>
        <StatusPill tone={PROGRAM_STATUS[p.status].tone}>{PROGRAM_STATUS[p.status].label}</StatusPill>
      </div>
      {p.description && <p className="line-clamp-2 text-[13.5px] text-ink-2">{p.description}</p>}
      <div className="flex flex-wrap gap-1.5">
        <Tag>{p.step_count} step{p.step_count === 1 ? '' : 's'}</Tag>
        {p.is_mandatory && <Tag>Mandatory</Tag>}
        {p.for_new_joiners && <Tag>New joiners</Tag>}
        {p.due_days && <Tag>{p.due_days} days to finish</Tag>}
      </div>
      <div className="mt-auto flex flex-col gap-1.5 border-t border-line pt-3">
        {c.assigned ? (
          <>
            <div className="flex items-baseline justify-between text-[13px]">
              <span className="text-ink-2"><b className="text-ink">{c.completed}</b> of {c.assigned} completed</span>
              <OverdueNote count={c.overdue} />
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-surface-3"><div className="h-full rounded-full bg-good" style={{ width: `${pct}%` }} /></div>
          </>
        ) : <span className="text-[13px] text-ink-3">Not assigned to anyone yet</span>}
      </div>
    </Link>
  )
}

/* ---------------------------------------------------------------- create / edit details */

function ProgramDialog({ open, onClose, program }: { open: boolean; onClose: () => void; program?: Program }) {
  const qc = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [joiners, setJoiners] = useState(false)
  const [mandatory, setMandatory] = useState(false)
  const [due, setDue] = useState('')
  const [passMark, setPassMark] = useState('80')
  const [maxAttempts, setMaxAttempts] = useState('3')
  const [errors, setErrors] = useState<Record<string, string>>({})
  useEffect(() => {
    if (!open) return
    setTitle(program?.title ?? ''); setDescription(program?.description ?? ''); setJoiners(program?.for_new_joiners ?? false)
    setMandatory(program?.is_mandatory ?? false)
    setDue(program?.due_days ? String(program.due_days) : '')
    setPassMark(String(program?.pass_mark_percent ?? 80))
    setMaxAttempts(String(program?.max_attempts ?? 3))
    setErrors({})
  }, [open, program])
  const m = useMutation({
    mutationFn: () => {
      const body = {
        title, description: description.trim() || null, for_new_joiners: joiners, is_mandatory: mandatory,
        due_days: due ? Number(due) : null, pass_mark_percent: Number(passMark) || 80, max_attempts: Number(maxAttempts) || 3,
      }
      return program ? trApi.updateProgram(program.id, body) : trApi.createProgram(body)
    },
    onSuccess: async (p) => {
      qc.setQueryData(['training', 'program', p.id], p)
      await qc.invalidateQueries({ queryKey: ['training', 'programs'] })
      onClose()
      if (program) toast('good', 'Details saved.')
      else { toast('good', 'Training created. Now add its steps.'); navigate(`/hr/training/${p.id}`) }
    },
    onError: (e) => setErrors(e instanceof Error && 'details' in e ? { ...(e as { details: Record<string, string> }).details, _: errText(e) } : { _: errText(e) }),
  })
  return (
    <Dialog open={open} onClose={onClose} title={program ? 'Edit details' : 'New training'} width="max-w-lg"
      description={program ? undefined : 'Start with a title. You’ll add documents, links and text next.'}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); setErrors({}); m.mutate() }}>
        <TextField label="Title" value={title} onChange={(e) => setTitle(e.target.value)} required minLength={3} maxLength={150}
          placeholder="e.g. Information security basics" error={errors.title} />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="tr-desc" className="text-[13.5px] font-semibold">What it covers <span className="font-normal text-ink-3">(optional)</span></label>
          <textarea id="tr-desc" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={4000} className={areaCls} />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <TextField label="Days to finish (optional)" type="number" min={1} max={365} value={due} onChange={(e) => setDue(e.target.value)}
            error={errors.due_days} />
          <TextField label="Quiz pass mark (%)" type="number" min={1} max={100} value={passMark} onChange={(e) => setPassMark(e.target.value)} />
          <TextField label="Max quiz attempts" type="number" min={1} max={20} value={maxAttempts} onChange={(e) => setMaxAttempts(e.target.value)} />
        </div>
        <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-line p-3.5">
          <input type="checkbox" checked={mandatory} onChange={(e) => setMandatory(e.target.checked)} className="mt-0.5 size-4 accent-[var(--brand)]" />
          <span><span className="block font-semibold">Mandatory course</span>
            <span className="block text-[13px] text-ink-3">Requires a quiz step before it can be published.</span></span>
        </label>
        <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-line p-3.5">
          <input type="checkbox" checked={joiners} onChange={(e) => setJoiners(e.target.checked)} className="mt-0.5 size-4 accent-[var(--brand)]" />
          <span><span className="block font-semibold">Assign to new joiners automatically</span>
            <span className="block text-[13px] text-ink-3">Once published, everyone whose onboarding HR completes gets this training.</span></span>
        </label>
        {errors._ && !errors.title && <Banner kind="bad">{errors._}</Banner>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>{program ? 'Save' : 'Create'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- one training */

export function ProgramPage() {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const q = useQuery({ queryKey: ['training', 'program', id], queryFn: () => trApi.program(id) })
  const [editing, setEditing] = useState(false)
  const [step, setStep] = useState<TrainingStep | 'new' | null>(null)
  const [assigning, setAssigning] = useState(false)
  const [confirm, setConfirm] = useState<'archive' | 'delete' | null>(null)
  const [preview, setPreview] = useState(false)
  const p = q.data
  const put = async (next: Program, msg?: string) => {
    qc.setQueryData(['training', 'program', id], next)
    await qc.invalidateQueries({ queryKey: ['training', 'programs'] })
    if (msg) toast('good', msg)
  }
  const status = useMutation({
    mutationFn: (s: ProgramStatus) => trApi.updateProgram(id, { title: p!.title, description: p!.description, for_new_joiners: p!.for_new_joiners, is_mandatory: p!.is_mandatory,
      due_days: p!.due_days, status: s }),
    onSuccess: (next) => { setConfirm(null); return put(next, next.status === 'published' ? 'Published. You can assign it now.' : next.status === 'archived' ? 'Archived.' : 'Saved.') },
    onError: (e) => { setConfirm(null); toast('bad', errText(e)) },
  })
  const remove = useMutation({
    mutationFn: () => trApi.deleteProgram(id),
    onSuccess: async () => { toast('good', 'Training deleted.'); await qc.invalidateQueries({ queryKey: ['training', 'programs'] }); navigate('/hr/training') },
    onError: (e) => { setConfirm(null); toast('bad', errText(e)) },
  })
  const move = useMutation({
    mutationFn: (ids: string[]) => trApi.reorder(id, ids),
    onSuccess: (next) => put(next),
    onError: (e) => toast('bad', errText(e)),
  })
  const delStep = useMutation({
    mutationFn: (sid: string) => trApi.deleteStep(id, sid),
    onSuccess: (next) => put(next, 'Step removed.'),
    onError: (e) => toast('bad', errText(e)),
  })

  if (q.isError) return <NotFound />
  if (!p) return <Skeleton className="h-96 rounded-2xl" />
  const archived = p.status === 'archived'
  const ids = p.steps.map((s) => s.id)
  const swap = (i: number, j: number) => { const n = [...ids];[n[i], n[j]] = [n[j], n[i]]; move.mutate(n) }

  return (
    <>
      <Link to="/hr/training" className="mb-3 inline-flex items-center gap-1.5 text-[14px] font-semibold text-ink-2 hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> Training
      </Link>
      <PageHeader title={p.title}
        description={<span className="flex flex-wrap items-center gap-2"><StatusPill tone={PROGRAM_STATUS[p.status].tone}>{PROGRAM_STATUS[p.status].label}</StatusPill>
          {p.is_mandatory && <Tag>Mandatory</Tag>}{p.for_new_joiners && <Tag>New joiners get it automatically</Tag>}<Tag>{p.due_days ? `${p.due_days} days to finish` : 'No due date'}</Tag>
          <span className="text-[13px] text-ink-3">Updated {timeAgo(p.updated_at)}</span></span>}
        actions={
          <>
            {p.status === 'draft' && <Button onClick={() => status.mutate('published')} busy={status.isPending} disabled={!p.steps.length}>
              <Rocket aria-hidden className="size-[18px]" /> Publish</Button>}
            {p.status === 'published' && <Button onClick={() => setAssigning(true)}><UserPlus aria-hidden className="size-[18px]" /> Assign</Button>}
            {archived && <Button variant="secondary" onClick={() => status.mutate('published')} busy={status.isPending}><RotateCcw aria-hidden className="size-[18px]" /> Restore</Button>}
            <Menu label="More actions" trigger={(t) => <Button variant="secondary" size="icon" {...t} aria-label="More actions"><MoreHorizontal aria-hidden className="size-[18px]" /></Button>}
              items={[
                { label: 'Edit details', icon: Pencil, onSelect: () => setEditing(true) },
                { label: 'Preview as employee', icon: Eye, onSelect: () => setPreview(true), hidden: !p.steps.length },
                { label: 'Archive', icon: Archive, onSelect: () => setConfirm('archive'), hidden: p.status !== 'published' },
                { label: 'Delete', icon: Trash2, onSelect: () => setConfirm('delete'), tone: 'danger', hidden: p.counts.assigned > 0 },
              ]} />
          </>
        } />

      {p.status === 'draft' && <div className="mb-5"><Banner kind="attention" title="Draft">
        {p.steps.length ? 'Publish it when the steps are ready. Only published trainings can be assigned.' : 'Add at least one step, then publish it.'}</Banner></div>}
      {archived && <div className="mb-5"><Banner kind="info" title="Archived">It can’t be assigned to anyone new. People already assigned can still finish it.</Banner></div>}

      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <Card className="self-start">
          <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-4">
            <div><h2 className="text-[16px] font-bold">Steps</h2><p className="text-[13px] text-ink-3">People tick each one off. When all are ticked, it’s complete.</p></div>
            {!archived && <Button size="sm" variant="secondary" onClick={() => setStep('new')}><Plus aria-hidden className="size-4" /> Add step</Button>}
          </div>
          {p.description && <p className="border-b border-line px-5 py-3 text-[14px] whitespace-pre-line text-ink-2">{p.description}</p>}
          {!p.steps.length ? (
            <EmptyState icon={Sparkles} title="No steps yet" action={<Button size="sm" onClick={() => setStep('new')}><Plus aria-hidden className="size-4" /> Add the first step</Button>}>
              A step is a document to read, a link to open (such as a video), or text you write here.
            </EmptyState>
          ) : (
            <ol className="divide-y divide-line">
              {p.steps.map((s, i) => {
                const K = KIND[s.kind].icon
                return (
                  <li key={s.id} className="flex items-start gap-3 px-5 py-3.5">
                    <span className="mt-0.5 grid size-7 flex-none place-items-center rounded-full bg-surface-3 text-[12.5px] font-bold text-ink-2">{i + 1}</span>
                    <div className="min-w-0 flex-1">
                      <p className="flex items-center gap-1.5 font-semibold"><K aria-hidden className="size-4 flex-none text-ink-3" /><span className="min-w-0 break-words">{s.title}</span></p>
                      <p className="text-[12.5px] text-ink-3">{KIND[s.kind].label}{s.kind === 'document' && s.file_name ? ` · ${s.file_name}` : ''}</p>
                    </div>
                    {!archived && (
                      <div className="flex flex-none items-center">
                        <Button size="icon" variant="ghost" aria-label={`Move “${s.title}” up`} disabled={i === 0 || move.isPending} onClick={() => swap(i, i - 1)}><ArrowUp aria-hidden className="size-4" /></Button>
                        <Button size="icon" variant="ghost" aria-label={`Move “${s.title}” down`} disabled={i === p.steps.length - 1 || move.isPending} onClick={() => swap(i, i + 1)}><ArrowDown aria-hidden className="size-4" /></Button>
                        <Menu label={`Step ${i + 1} actions`} trigger={(t) => <Button size="icon" variant="ghost" {...t} aria-label={`Actions for “${s.title}”`}><MoreHorizontal aria-hidden className="size-4" /></Button>}
                          items={[
                            { label: 'Edit', icon: Pencil, onSelect: () => setStep(s) },
                            { label: 'Remove', icon: Trash2, tone: 'danger', onSelect: () => delStep.mutate(s.id), hidden: p.status !== 'draft' && p.steps.length === 1 },
                          ]} />
                      </div>
                    )}
                  </li>
                )
              })}
            </ol>
          )}
        </Card>

        <Card className="self-start">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
            <div>
              <h2 className="text-[16px] font-bold">People</h2>
              <p className="text-[13px] text-ink-3">{p.counts.assigned ? `${p.counts.completed} of ${p.counts.assigned} completed · ${p.counts.in_progress} in progress · ${p.counts.not_started} not started` : 'Nobody assigned yet.'}</p>
            </div>
            {p.status === 'published' && <Button size="sm" variant="secondary" onClick={() => setAssigning(true)}><UserPlus aria-hidden className="size-4" /> Assign</Button>}
          </div>
          {p.counts.assigned ? <Tracker programId={p.id} showProgram={false} /> : (
            <EmptyState icon={UserPlus} title="Nobody assigned yet">
              {p.status === 'published' ? 'Assign it to people or whole departments.' : p.status === 'draft' ? 'Publish it first, then assign it.' : 'Restore it to assign it.'}
              {p.for_new_joiners && p.status === 'published' && ' New joiners will get it when their onboarding is completed.'}
            </EmptyState>
          )}
        </Card>
      </div>

      <ProgramDialog open={editing} onClose={() => setEditing(false)} program={p} />
      <StepDialog program={p} step={step} onClose={() => setStep(null)} onSaved={put} />
      <AssignDialog open={assigning} program={p} onClose={() => setAssigning(false)} />
      <PreviewDialog open={preview} program={p} onClose={() => setPreview(false)} />
      <Dialog open={confirm === 'archive'} onClose={() => setConfirm(null)} title="Archive this training?"
        description="Nobody new can be assigned it, and it stops going to new joiners. People already assigned can still finish it. You can restore it later.">
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setConfirm(null)}>Cancel</Button>
          <Button busy={status.isPending} onClick={() => status.mutate('archived')}>Archive</Button>
        </div>
      </Dialog>
      <Dialog open={confirm === 'delete'} onClose={() => setConfirm(null)} title="Delete this training?" description="Its steps and files are deleted too. This can’t be undone.">
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setConfirm(null)}>Cancel</Button>
          <Button variant="danger" busy={remove.isPending} onClick={() => remove.mutate()}>Delete</Button>
        </div>
      </Dialog>
    </>
  )
}

/* ---------------------------------------------------------------- add / edit a step */

function StepDialog({ program, step, onClose, onSaved }: {
  program: Program; step: TrainingStep | 'new' | null; onClose: () => void; onSaved: (p: Program, msg?: string) => Promise<void>
}) {
  const editing = step && step !== 'new' ? step : null
  const [kind, setKind] = useState<StepKind>('document')
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [url, setUrl] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [questions, setQuestions] = useState<{ question: string; options: string[]; correct_index: number }[]>([
    { question: '', options: ['', ''], correct_index: 0 },
  ])
  const [errors, setErrors] = useState<Record<string, string>>({})
  useEffect(() => {
    if (!step) return
    setKind(editing ? editing.kind : 'document'); setTitle(editing?.title ?? ''); setBody(editing?.body ?? ''); setUrl(editing?.url ?? '')
    setQuestions(editing?.quiz_questions?.length
      ? editing.quiz_questions.map((q) => ({ question: q.question, options: [...q.options], correct_index: q.correct_index ?? 0 }))
      : [{ question: '', options: ['', ''], correct_index: 0 }])
    setFile(null); setErrors({})
  }, [step, editing])
  const m = useMutation({
    mutationFn: () => {
      if (editing) {
        return trApi.updateStep(program.id, editing.id, {
          title, body: body.trim() || null, url: editing.kind === 'link' ? url : null,
          ...(editing.kind === 'quiz' ? { quiz_questions: questions } : {}),
        })
      }
      if (kind === 'document') return trApi.addDocument(program.id, file!, title, body)
      return trApi.addStep(program.id, {
        kind: kind as 'text' | 'link' | 'quiz', title, body: body.trim() || null, url: kind === 'link' ? url : null,
        quiz_questions: kind === 'quiz' ? questions : null,
      })
    },
    onSuccess: async (p) => { onClose(); await onSaved(p, editing ? 'Step saved.' : 'Step added.') },
    onError: (e) => setErrors({ ...(e as { details?: Record<string, string> }).details, _: errText(e) }),
  })
  const k = editing ? editing.kind : kind
  return (
    <Dialog open={!!step} onClose={onClose} title={editing ? 'Edit step' : 'Add a step'} width="max-w-lg">
      <form className="flex flex-col gap-4" onSubmit={(e) => {
        e.preventDefault(); setErrors({})
        if (!editing && kind === 'document' && !file) { setErrors({ file: 'Choose a file.' }); return }
        m.mutate()
      }}>
        {!editing && <Segmented<StepKind> label="Kind of step" value={kind} onChange={(v) => { setKind(v); setErrors({}) }}
          options={[{ value: 'document', label: 'Document' }, { value: 'link', label: 'Link' }, { value: 'text', label: 'Text' }, { value: 'quiz', label: 'Quiz' }]} />}
        {k === 'document' && !editing && (
          <div className="flex flex-col gap-1.5">
            <label htmlFor="tr-file" className="text-[13.5px] font-semibold">File</label>
            <input id="tr-file" type="file" accept=".pdf,.docx,.xlsx,.pptx,.png,.jpg,.jpeg" onChange={(e) => {
              const f = e.target.files?.[0] ?? null
              setFile(f)
              if (f && !title) setTitle(f.name.replace(/\.[^.]+$/, '').slice(0, 150))
            }} className="text-[14px] file:mr-3 file:h-9 file:cursor-pointer file:rounded-lg file:border file:border-line-2 file:bg-surface-2 file:px-3 file:font-semibold" />
            {errors.file ? <p className="text-[13px] font-medium text-bad">{errors.file}</p>
              : <p className="text-[13px] text-ink-3">PDF, Word, Excel, PowerPoint, JPG or PNG, up to 10 MB.</p>}
          </div>
        )}
        <TextField label="Title" value={title} onChange={(e) => setTitle(e.target.value)} required minLength={2} maxLength={150} error={errors.title}
          placeholder={k === 'link' ? 'e.g. Watch: welcome from the founders' : k === 'text' ? 'e.g. Our working hours' : 'e.g. Employee handbook'} />
        {k === 'link' && <TextField label="Web address" type="url" value={url} onChange={(e) => setUrl(e.target.value)} required placeholder="https://"
          hint="A video, a shared file or any web page." error={errors.url} />}
        {k === 'quiz' ? (
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-[13.5px] font-semibold">Questions (pick the correct answer)</span>
              <Button type="button" size="sm" variant="secondary" onClick={() => setQuestions((qs) => [...qs, { question: '', options: ['', ''], correct_index: 0 }])}>
                Add question
              </Button>
            </div>
            {questions.map((q, qi) => (
              <div key={qi} className="flex flex-col gap-2 rounded-xl border border-line p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12.5px] font-bold">Question {qi + 1}</span>
                  {questions.length > 1 && (
                    <Button type="button" size="sm" variant="ghost" onClick={() => setQuestions((qs) => qs.filter((_, i) => i !== qi))}>Remove</Button>
                  )}
                </div>
                <TextField label="Question" value={q.question} required onChange={(e) => setQuestions((qs) => qs.map((x, i) => i === qi ? { ...x, question: e.target.value } : x))} />
                {q.options.map((opt, oi) => (
                  <div key={oi} className="flex items-center gap-2">
                    <input type="radio" name={`correct-${qi}`} checked={q.correct_index === oi}
                      onChange={() => setQuestions((qs) => qs.map((x, i) => i === qi ? { ...x, correct_index: oi } : x))} />
                    <input value={opt} required placeholder={`Option ${oi + 1}`}
                      onChange={(e) => setQuestions((qs) => qs.map((x, i) => i === qi ? { ...x, options: x.options.map((o, j) => j === oi ? e.target.value : o) } : x))}
                      className="h-9 flex-1 rounded-[10px] border border-line-2 bg-surface px-3 text-[13.5px]" />
                  </div>
                ))}
                {q.options.length < 6 && (
                  <Button type="button" size="sm" variant="ghost" className="self-start"
                    onClick={() => setQuestions((qs) => qs.map((x, i) => i === qi ? { ...x, options: [...x.options, ''] } : x))}>
                    + Option
                  </Button>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="flex flex-col gap-1.5">
            <label htmlFor="tr-body" className="text-[13.5px] font-semibold">{k === 'text' ? 'Text' : <>Note <span className="font-normal text-ink-3">(optional)</span></>}</label>
            <textarea id="tr-body" value={body} onChange={(e) => setBody(e.target.value)} required={k === 'text'} maxLength={k === 'document' ? 2000 : 20000}
              className={cx(areaCls, k === 'text' && 'min-h-48')} placeholder={k === 'text' ? 'Write what people should read.' : 'e.g. Read sections 1 to 3.'}
              aria-invalid={!!errors.body || undefined} />
            {errors.body && <p className="text-[13px] font-medium text-bad">{errors.body}</p>}
          </div>
        )}
        {errors._ && !errors.title && !errors.url && !errors.body && !errors.file && <Banner kind="bad">{errors._}</Banner>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>{editing ? 'Save' : 'Add step'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- assign */

function AssignDialog({ open, program, onClose }: { open: boolean; program: Program; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [q, setQ] = useState('')
  const [people, setPeople] = useState<EmployeeListItem[]>([])
  const [depts, setDepts] = useState<string[]>([])
  const [due, setDue] = useState('')
  const [error, setError] = useState('')
  useEffect(() => { if (open) { setQ(''); setPeople([]); setDepts([]); setDue(''); setError('') } }, [open])
  const departments = useQuery({ queryKey: ['org', 'departments', 'active'], queryFn: () => empApi.listOrg('departments', false), enabled: open })
  const search = useQuery({
    queryKey: ['employees', 'pick', q], queryFn: () => empApi.listEmployees({ q: q.trim() || undefined, status: 'active', sort: 'name', page_size: 8 }),
    enabled: open,
  })
  const m = useMutation({
    mutationFn: () => trApi.assign(program.id, { employee_ids: people.map((p) => p.id), department_ids: depts, due_date: due || null }),
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: ['training'] })
      onClose()
      toast('good', r.added
        ? `Assigned to ${r.added} ${r.added === 1 ? 'person' : 'people'}${r.already_assigned ? `; ${r.already_assigned} already had it` : ''}. They’ve been emailed.`
        : 'Everyone you chose already has this training.')
    },
    onError: (e) => setError(errText(e)),
  })
  const today = new Date()
  const min = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`
  const chosen = new Set(people.map((p) => p.id))
  return (
    <Dialog open={open} onClose={onClose} title={`Assign “${program.title}”`} width="max-w-xl"
      description="Choose people, whole departments, or both. Anyone who already has it is skipped.">
      <form className="flex flex-col gap-5" onSubmit={(e) => { e.preventDefault(); setError(''); m.mutate() }}>
        {(departments.data?.length ?? 0) > 0 && (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1.5 text-[13.5px] font-semibold">Departments</legend>
            <div className="flex flex-wrap gap-2">
              {departments.data!.map((d) => {
                const on = depts.includes(d.id)
                return (
                  <label key={d.id} className={cx('inline-flex cursor-pointer items-center gap-2 rounded-full border px-3 py-1.5 text-[13.5px] font-medium',
                    on ? 'border-brand bg-brand-soft text-brand-ink' : 'border-line-2 hover:border-ink-3')}>
                    <input type="checkbox" className="sr-only" checked={on} onChange={() => setDepts(on ? depts.filter((x) => x !== d.id) : [...depts, d.id])} />
                    {d.name} <span className="text-[12px] text-ink-3">{d.employee_count}</span>
                  </label>
                )
              })}
            </div>
          </fieldset>
        )}
        <div className="flex flex-col gap-2">
          <label htmlFor="tr-people" className="text-[13.5px] font-semibold">People</label>
          {people.length > 0 && (
            <ul className="flex flex-wrap gap-1.5" aria-label="Chosen people">
              {people.map((p) => (
                <li key={p.id} className="inline-flex items-center gap-1.5 rounded-full bg-surface-2 py-1 pr-1 pl-3 text-[13.5px] font-medium">
                  {p.full_name}
                  <button type="button" aria-label={`Remove ${p.full_name}`} onClick={() => setPeople(people.filter((x) => x.id !== p.id))}
                    className="grid size-6 place-items-center rounded-full hover:bg-surface-3"><X aria-hidden className="size-3.5" /></button>
                </li>
              ))}
            </ul>
          )}
          <div className="relative">
            <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
            <input id="tr-people" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or Employee ID" autoComplete="off"
              className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
          </div>
          <ul className="max-h-56 divide-y divide-line overflow-y-auto rounded-xl border border-line" aria-label="Search results">
            {search.isPending ? <li className="p-3"><Skeleton className="h-8" /></li> : !search.data?.items.length ? (
              <li className="p-3 text-[13.5px] text-ink-3">No one matches.</li>
            ) : search.data.items.map((e) => (
              <li key={e.id}>
                <label className="flex cursor-pointer items-center gap-3 px-3 py-2 hover:bg-surface-2/60">
                  <input type="checkbox" checked={chosen.has(e.id)} className="size-4 accent-[var(--brand)]"
                    onChange={() => setPeople(chosen.has(e.id) ? people.filter((x) => x.id !== e.id) : [...people, e])} />
                  <Avatar name={e.full_name} seed={e.id} size={28} />
                  <span className="min-w-0 text-[14px]"><span className="block font-medium">{e.full_name}</span>
                    <span className="block text-[12px] text-ink-3">{e.employee_id}{e.department && ` · ${e.department.name}`}</span></span>
                </label>
              </li>
            ))}
          </ul>
        </div>
        <TextField label="Due date (optional)" type="date" min={min} value={due} onChange={(e) => setDue(e.target.value)} className="sm:w-64"
          hint={program.due_days ? `Leave empty to give everyone ${program.due_days} days.` : 'Leave empty for no due date.'} />
        {error && <Banner kind="bad">{error}</Banner>}
        <div className="flex items-center justify-end gap-2">
          <span className="mr-auto text-[13px] text-ink-3">{people.length} {people.length === 1 ? 'person' : 'people'}, {depts.length} department{depts.length === 1 ? '' : 's'}</span>
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending} disabled={!people.length && !depts.length}>Assign</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- what employees see */

function PreviewDialog({ open, program, onClose }: { open: boolean; program: Program; onClose: () => void }) {
  return (
    <Dialog open={open} onClose={onClose} title={program.title} width="max-w-2xl" description="This is how the steps look to people assigned this training.">
      <ol className="flex flex-col gap-3">
        {program.steps.map((s, i) => (
          <li key={s.id} className="rounded-xl border border-line p-4">
            <p className="mb-2 font-semibold">{i + 1}. {s.title}</p>
            <StepContent step={s} download={() => downloadStep(trApi.filePath(program.id, s.id), s.file_name)} />
          </li>
        ))}
      </ol>
      <div className="mt-5 flex justify-end"><Button variant="secondary" onClick={onClose}>Close</Button></div>
    </Dialog>
  )
}

function HrRecommendationsCard() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['training', 'hr-recommendations'], queryFn: trApi.hrRecommendations })
  const [deciding, setDeciding] = useState<{ id: string; status: 'assigned' | 'not_now' } | null>(null)
  const [note, setNote] = useState('')
  const m = useMutation({
    mutationFn: () => trApi.decideRecommendation(deciding!.id, { status: deciding!.status, note: note.trim() }),
    onSuccess: async () => {
      setDeciding(null); setNote('')
      await qc.invalidateQueries({ queryKey: ['training', 'hr-recommendations'] })
      toast('good', 'Recommendation updated.')
    },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <Card>
      <div className="border-b border-line px-5 py-4">
        <h2 className="text-[16px] font-bold">Manager recommendations</h2>
      </div>
      {q.isPending ? <div className="p-5"><Skeleton className="h-24" /></div> : !q.data?.length ? (
        <EmptyState icon={BookOpen} title="No recommendations yet" />
      ) : (
        <ul className="divide-y divide-line">
          {q.data.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-[14px]">
              <div>
                <span className="font-semibold">{r.employee.full_name} ({r.employee.employee_id})</span> · {r.topic}
                <span className="block text-[12.5px] text-ink-3">Recommended by {r.manager_name ?? 'Manager'} · {r.reason}{r.decision_note ? ` · Note: ${r.decision_note}` : ''}</span>
              </div>
              {r.status === 'pending' ? (
                <div className="flex gap-2">
                  <Button size="sm" onClick={() => setDeciding({ id: r.id, status: 'assigned' })}>Mark Assigned</Button>
                  <Button size="sm" variant="secondary" onClick={() => setDeciding({ id: r.id, status: 'not_now' })}>Not now</Button>
                </div>
              ) : (
                <StatusPill tone={r.status === 'assigned' ? 'good' : 'neutral'}>{r.status === 'assigned' ? 'Assigned' : 'Not now'}</StatusPill>
              )}
            </li>
          ))}
        </ul>
      )}
      <Dialog open={!!deciding} onClose={() => setDeciding(null)} title={deciding?.status === 'assigned' ? 'Mark recommendation Assigned' : 'Mark recommendation Not now'}>
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (note.trim().length >= 3) m.mutate() }}>
          <TextField label="Note" value={note} onChange={(e) => setNote(e.target.value)} autoFocus required />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setDeciding(null)}>Cancel</Button>
            <Button type="submit" busy={m.isPending} disabled={note.trim().length < 3}>Confirm</Button>
          </div>
        </form>
      </Dialog>
    </Card>
  )
}
