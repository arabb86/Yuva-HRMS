import { useQuery } from '@tanstack/react-query'
import { ArrowRight, Inbox } from 'lucide-react'
import { Link } from 'react-router-dom'

import * as teamApi from '@/api/team'
import { Card, Skeleton } from '@/components/ui'
import { cx } from '@/lib/cx'
import { formatDate } from '@/lib/labels'

export function MyTeamCard() {
  const summary = useQuery({
    queryKey: ['team', 'summary'],
    queryFn: teamApi.getTeamSummary,
  })

  const s = summary.data

  return (
    <Card className="p-6">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h2 className="text-[17px] font-bold tracking-[-0.01em]">My team</h2>
          <p className="text-[13px] text-ink-3">Direct reports and their presence today.</p>
        </div>
        <Link to="/team" className="text-[14px] font-semibold text-brand hover:underline">
          Open team
        </Link>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-xl bg-surface-2 px-4 py-3.5">
          <p className="text-[13px] font-medium text-ink-2">Team size</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold tracking-[-0.02em] text-ink">
              {s?.team_count ?? 0}
            </p>
          )}
        </div>

        <div className="rounded-xl bg-surface-2 px-4 py-3.5">
          <p className="text-[13px] font-medium text-ink-2">Present today</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold tracking-[-0.02em] text-good">
              {s?.present_today ?? 0}
            </p>
          )}
        </div>

        <div className="rounded-xl bg-surface-2 px-4 py-3.5">
          <p className="text-[13px] font-medium text-ink-2">On leave</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold tracking-[-0.02em] text-brand">
              {s?.on_leave_today ?? 0}
            </p>
          )}
        </div>

        <div className="rounded-xl bg-surface-2 px-4 py-3.5">
          <p className="text-[13px] font-medium text-ink-2">Approvals waiting</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p
              className={cx(
                'tabular mt-1 text-[26px] leading-tight font-bold tracking-[-0.02em]',
                (s?.pending_approvals ?? 0) > 0 ? 'text-attention' : 'text-ink-3',
              )}
            >
              {s?.pending_approvals ?? 0}
            </p>
          )}
        </div>
      </div>

      {(s?.pending_approvals ?? 0) > 0 && (
        <ul className="mt-4">
          <li>
            <Link
              to="/team/approvals"
              className="group flex items-center gap-3 rounded-xl px-3 py-3 hover:bg-surface-2"
            >
              <span className="flex size-9 items-center justify-center rounded-lg bg-attention-soft text-attention">
                <Inbox aria-hidden className="size-[18px]" />
              </span>
              <span className="flex-1 font-medium">
                <span className="tabular font-bold">{s!.pending_approvals}</span>{' '}
                {s!.pending_approvals === 1
                  ? 'request is waiting for your approval'
                  : 'requests are waiting for your approval'}
              </span>
              <ArrowRight
                aria-hidden
                className="size-4 text-ink-3 transition-transform group-hover:translate-x-0.5"
              />
            </Link>
          </li>
        </ul>
      )}

      {s && (s.upcoming_joiners.length > 0 || s.upcoming_leavers.length > 0) && (
        <div className="mt-3 text-[13px] text-ink-2 flex flex-col gap-1">
          {s.upcoming_joiners.map((j) => (
            <span key={j.id} className="text-good font-medium">
              • {j.full_name} joins on {formatDate(j.date)}
            </span>
          ))}
          {s.upcoming_leavers.map((l) => (
            <span key={l.id} className="text-attention font-medium">
              • {l.full_name} leaves on {formatDate(l.date)}
            </span>
          ))}
        </div>
      )}
    </Card>
  )
}
