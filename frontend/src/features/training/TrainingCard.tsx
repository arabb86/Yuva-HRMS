import { useQuery } from '@tanstack/react-query'
import { BookOpen, ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { SectionIcon } from '@/components/brand'

import * as trApi from '@/api/training'
import { Card } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { cx } from '@/lib/cx'
import { Progress, dueText } from './shared'

/** Home: training still to finish. Hidden when there's none. */
export function HomeTrainingCard() {
  const { can } = useAuth()
  const mine = useQuery({ queryKey: ['training', 'mine'], queryFn: trApi.mine, enabled: can('me.training') })
  const open = (mine.data ?? []).filter((a) => !a.completed_at)
  if (!can('me.training') || mine.isPending || mine.isError) return null
  // Nothing to finish: a line instead of an empty gap (20 Nov 2026).
  if (!open.length) return (
    <Card className="p-6">
      <div className="mb-3 flex items-center justify-between">
        <span className="flex items-center gap-3"><SectionIcon icon={BookOpen} tone="orange" /><h2 className="text-[17px] font-bold tracking-[-0.01em]">Training</h2></span>
        {!!mine.data?.length && <Link to="/me/training" className="text-[14px] font-semibold text-brand hover:underline">My training</Link>}
      </div>
      <p className="rounded-xl bg-surface-2 px-4 py-3 text-[14px] text-ink-2">
        {mine.data?.length === 1 ? 'All done: you’ve finished your training.' : mine.data?.length ? `All done: you’ve finished all ${mine.data.length} of your trainings.` : 'No training assigned yet. Anything HR assigns you shows here.'}
      </p>
    </Card>
  )
  return (
    <Card className="p-6">
      <div className="mb-3 flex items-center justify-between">
        <span className="flex items-center gap-3"><SectionIcon icon={BookOpen} tone="orange" /><h2 className="text-[17px] font-bold tracking-[-0.01em]">Training to finish</h2></span>
        <Link to="/me/training" className="text-[14px] font-semibold text-brand hover:underline">My training</Link>
      </div>
      <ul className="divide-y divide-line">
        {open.slice(0, 3).map((a) => (
          <li key={a.id}>
            <Link to={`/me/training/${a.id}`} className="-mx-2 flex items-center gap-3 rounded-lg px-2 py-3 hover:bg-surface-2/60">
              <span className="min-w-0 flex-1">
                <span className="block truncate font-semibold">{a.program.title}</span>
                <span className={cx('block text-[13px]', a.overdue ? 'font-semibold text-bad' : 'text-ink-3')}>{dueText(a)}</span>
              </span>
              <Progress done={a.steps_done} total={a.steps_total} className="hidden sm:flex" />
              <ChevronRight aria-hidden className="size-4 flex-none text-ink-3" />
            </Link>
          </li>
        ))}
      </ul>
      {open.length > 3 && <p className="mt-2 text-[13px] text-ink-3">And {open.length - 3} more.</p>}
    </Card>
  )
}
