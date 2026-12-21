import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, BookOpen, CheckCircle2, ChevronRight, PartyPopper } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'

import * as trApi from '@/api/training'
import type { TrainingAssignment, TrainingDetail, TrainingStepProgress } from '@/api/types'
import { Banner, Button, Card, EmptyState, PageHeader, Skeleton } from '@/components/ui'
import { useToast } from '@/components/toast'
import { NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { formatDateTime } from '@/lib/format'
import { formatDate } from '@/lib/labels'
import { KIND, MY_SOURCE, Progress, StatePill, StepContent, downloadStep, dueText, errText } from './shared'

/* ---------------------------------------------------------------- my training */

export function MyTrainingPage() {
  const list = useQuery({ queryKey: ['training', 'mine'], queryFn: trApi.mine })
  const open = (list.data ?? []).filter((a) => !a.completed_at)
  const done = (list.data ?? []).filter((a) => a.completed_at)
  return (
    <>
      <PageHeader title="My training" description="Training HR has assigned to you. Open one, go through each step and tick it off." />
      {list.isPending ? <div className="grid gap-4 md:grid-cols-2">{[0, 1].map((i) => <Skeleton key={i} className="h-36 rounded-2xl" />)}</div>
        : list.isError ? <Banner kind="bad">{errText(list.error, 'Couldn’t load.')}</Banner>
          : !list.data.length ? (
            <Card><EmptyState icon={BookOpen} title="No training yet">When HR assigns you a training, it appears here and you’ll get an email.</EmptyState></Card>
          ) : (
            <div className="flex flex-col gap-8">
              <section aria-labelledby="todo">
                <h2 id="todo" className="mb-3 text-[15px] font-bold">To do <span className="font-normal text-ink-3">({open.length})</span></h2>
                {open.length ? <ul className="grid gap-4 md:grid-cols-2">{open.map((a) => <li key={a.id}><TrainingCard a={a} /></li>)}</ul>
                  : <Card><EmptyState icon={PartyPopper} title="All done">You’ve finished all your training.</EmptyState></Card>}
              </section>
              {done.length > 0 && (
                <section aria-labelledby="done">
                  <h2 id="done" className="mb-3 text-[15px] font-bold">Completed <span className="font-normal text-ink-3">({done.length})</span></h2>
                  <ul className="grid gap-4 md:grid-cols-2">{done.map((a) => <li key={a.id}><TrainingCard a={a} /></li>)}</ul>
                </section>
              )}
            </div>
          )}
    </>
  )
}

function TrainingCard({ a }: { a: TrainingAssignment }) {
  return (
    <Link to={`/me/training/${a.id}`} className={cx('flex h-full flex-col gap-3 rounded-2xl border bg-surface p-5 shadow-card transition-colors hover:border-ink-3',
      a.overdue ? 'border-bad/50' : 'border-line')}>
      <div className="flex items-start gap-2">
        <h3 className="min-w-0 flex-1 text-[16px] leading-snug font-bold">{a.program.title}</h3>
        <StatePill a={a} />
      </div>
      <div className="mt-auto flex flex-wrap items-center justify-between gap-3">
        <Progress done={a.steps_done} total={a.steps_total} />
        <span className={cx('text-[13px]', a.overdue ? 'font-semibold text-bad' : 'text-ink-3')}>{dueText(a)}</span>
      </div>
      <span className="inline-flex items-center gap-1 text-[13.5px] font-semibold text-brand">
        {a.completed_at ? 'View' : a.started_at ? 'Continue' : 'Start'} <ChevronRight aria-hidden className="size-4" />
      </span>
    </Link>
  )
}

export function MyTrainingDetailPage() {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['training', 'mine', id], queryFn: () => trApi.myOne(id) })
  const m = useMutation({
    mutationFn: ({ step, done }: { step: string; done: boolean }) => trApi.tick(id, step, done),
    onSuccess: async (next, vars) => {
      qc.setQueryData(['training', 'mine', id], next)
      await qc.invalidateQueries({ queryKey: ['training', 'mine'], exact: true })
      if (next.completed_at && vars.done) toast('good', 'Training complete. Well done!')
    },
    onError: (e) => toast('bad', errText(e)),
  })
  if (q.isError) return <NotFound />
  const a = q.data
  if (!a) return <Skeleton className="h-96 rounded-2xl" />
  return (
    <>
      <Link to="/me/training" className="mb-3 inline-flex items-center gap-1.5 text-[14px] font-semibold text-ink-2 hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> My training
      </Link>
      <PageHeader title={a.program.title}
        description={<span className="flex flex-wrap items-center gap-3"><StatePill a={a} /><Progress done={a.steps_done} total={a.steps_total} />
          <span className={cx('text-[13.5px]', a.overdue ? 'font-semibold text-bad' : 'text-ink-3')}>{dueText(a)}</span></span>} />
      {a.completed_at && (
        <div className="mb-5"><Banner kind="good" title="Completed">
          {a.completed_by_hr ? `HR marked this complete on ${formatDate(a.completed_at.slice(0, 10))}.${a.completion_note ? ` Note: ${a.completion_note}` : ''}`
            : `You finished this on ${formatDateTime(a.completed_at)}.`}
        </Banner></div>
      )}
      {a.overdue && <div className="mb-5"><Banner kind="bad" title="Overdue">This was due on {formatDate(a.due_date)}. Please finish it as soon as you can.</Banner></div>}
      {a.description && <Card className="mb-5 p-5"><p className="text-[14.5px] whitespace-pre-line text-ink-2">{a.description}</p></Card>}
      <ol className="flex flex-col gap-3">
        {a.steps.map((s, i) => (
          <StepCard key={s.id} n={i + 1} assignment={a} s={s} canTick={a.can_tick} busy={m.isPending && m.variables?.step === s.id}
            onTick={(done) => m.mutate({ step: s.id, done })}
            onQuizSubmitted={(next) => { qc.setQueryData(['training', 'mine', id], next); void qc.invalidateQueries({ queryKey: ['training', 'mine'], exact: true }) }}
            download={() => downloadStep(trApi.myFilePath(a.id, s.id), s.file_name)} />
        ))}
      </ol>
      <p className="mt-5 text-[13px] text-ink-3">{MY_SOURCE[a.source]} on {formatDate(a.assigned_at.slice(0, 10))}{a.assigned_by && ` by ${a.assigned_by}`}.</p>
    </>
  )
}

function StepCard({ n, assignment, s, canTick, busy, onTick, onQuizSubmitted, download }: {
  n: number; assignment: TrainingDetail; s: TrainingStepProgress; canTick: boolean; busy: boolean
  onTick: (done: boolean) => void; onQuizSubmitted: (next: TrainingDetail) => void; download: () => Promise<void>
}) {
  const toast = useToast()
  const K = KIND[s.kind].icon
  const id = `step-${s.id}`
  const questions = s.quiz_questions ?? []
  const [answers, setAnswers] = useState<Record<number, number>>({})
  const quizMut = useMutation({
    mutationFn: () => trApi.submitQuiz(assignment.id, s.id, questions.map((_, i) => answers[i])),
    onSuccess: (next) => {
      onQuizSubmitted(next)
      toast(next.quiz_passed ? 'good' : 'bad', next.quiz_passed ? 'Quiz passed!' : 'Did not reach pass mark.')
    },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <li className={cx('rounded-2xl border bg-surface p-5 shadow-card', s.done ? 'border-good/40' : 'border-line')}>
      <div className="flex items-start gap-3">
        <span className={cx('grid size-8 flex-none place-items-center rounded-full text-[13px] font-bold', s.done ? 'bg-good text-white' : 'bg-surface-3 text-ink-2')}
          aria-hidden>{s.done ? <CheckCircle2 className="size-[18px]" /> : n}</span>
        <div className="min-w-0 flex-1">
          <h2 className="text-[16px] font-bold break-words">{s.title}</h2>
          <p className="mb-3 flex items-center gap-1.5 text-[12.5px] text-ink-3"><K aria-hidden className="size-3.5" />{KIND[s.kind].label}</p>
          {s.kind === 'quiz' ? (
            <div className="flex flex-col gap-4">
              <p className="text-[13px] text-ink-3">
                Attempts used: {assignment.attempts_used ?? 0} of {assignment.attempts_allowed ?? 3}
                {assignment.best_score != null ? ` · Best score: ${assignment.best_score}%` : ''}
              </p>
              {!s.done && !assignment.quiz_locked && questions.map((q, qi) => (
                <fieldset key={qi} className="rounded-xl border border-line p-3.5">
                  <legend className="px-1 text-[14px] font-semibold">{qi + 1}. {q.question}</legend>
                  <div className="mt-2 flex flex-col gap-1.5">
                    {q.options.map((opt, oi) => (
                      <label key={oi} className="flex cursor-pointer items-center gap-2 text-[13.5px]">
                        <input type="radio" name={`q-${s.id}-${qi}`} checked={answers[qi] === oi} onChange={() => setAnswers((a) => ({ ...a, [qi]: oi }))} />
                        <span>{opt}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              ))}
              {assignment.quiz_locked && !s.done && (
                <Banner kind="bad" title="Quiz locked">You used all allowed attempts. Ask HR to allow another attempt.</Banner>
              )}
              {!s.done && !assignment.quiz_locked && (
                <Button size="sm" className="self-start" busy={quizMut.isPending}
                  disabled={questions.some((_, i) => answers[i] === undefined)} onClick={() => quizMut.mutate()}>
                  Submit quiz
                </Button>
              )}
            </div>
          ) : (
            <StepContent step={s} download={download} />
          )}
          <div className="mt-4 border-t border-line pt-3">
            {s.kind === 'quiz' ? (
              <span className="text-[13px] text-ink-3">{s.done ? `Passed ${formatDateTime(s.done_at)}` : 'Pass the quiz to complete this step'}</span>
            ) : canTick ? (
              <label htmlFor={id} className={cx('inline-flex cursor-pointer items-center gap-2.5 text-[14px] font-semibold', busy && 'opacity-60')}>
                <input id={id} type="checkbox" checked={s.done} disabled={busy} onChange={(e) => onTick(e.target.checked)} className="size-[18px] accent-[var(--good)]" />
                {s.done ? 'Done' : 'Mark as done'}
              </label>
            ) : (
              <span className="text-[13px] text-ink-3">{s.done ? `Done ${formatDateTime(s.done_at)}` : 'Not done'}</span>
            )}
            {s.kind !== 'quiz' && canTick && s.done && s.done_at && <span className="ml-3 text-[12.5px] text-ink-3">{formatDateTime(s.done_at)}</span>}
          </div>
        </div>
      </div>
    </li>
  )
}
