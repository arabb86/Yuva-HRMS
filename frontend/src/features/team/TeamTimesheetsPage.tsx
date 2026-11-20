import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import * as teamApi from '@/api/team'
import { ApiError } from '@/api/client'
import { Avatar, Banner, Card, PageHeader, Skeleton, StatusPill } from '@/components/ui'
import { dayName, hm } from '@/features/timesheets/shared'
import { cx } from '@/lib/cx'

function errText(e: unknown, fallback = 'That didn’t work.') {
  if (e instanceof ApiError) return e.message
  return fallback
}

export function TeamTimesheetsPage() {
  const approvals = useQuery({ queryKey: ['team', 'approvals'], queryFn: teamApi.getTeamApprovals })
  const members = useQuery({ queryKey: ['team', 'members'], queryFn: teamApi.listTeamMembers })

  const pendingTs = approvals.data?.timesheets ?? []

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Team timesheets"
        description="Review and sign off timesheets submitted by your direct reports."
      />

      <div className="grid grid-cols-2 gap-3 sm:max-w-md">
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">Waiting for approval</p>
          {approvals.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <div className="mt-1 flex items-baseline justify-between">
              <p
                className={cx(
                  'tabular text-[26px] leading-tight font-bold',
                  pendingTs.length > 0 ? 'text-attention' : 'text-ink-3',
                )}
              >
                {pendingTs.length}
              </p>
              {pendingTs.length > 0 && (
                <Link to="/team/approvals?view=timesheets" className="text-[13px] font-semibold text-brand hover:underline">
                  Review
                </Link>
              )}
            </div>
          )}
        </div>
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">Team members</p>
          {members.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold">{members.data?.length ?? 0}</p>
          )}
        </div>
      </div>

      {/* Pending Timesheets List */}
      <Card>
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="text-[16px] font-bold">Submitted timesheets</h2>
          {pendingTs.length > 0 && (
            <Link
              to="/team/approvals?view=timesheets"
              className="text-[13.5px] font-semibold text-brand hover:underline"
            >
              Open approvals ({pendingTs.length})
            </Link>
          )}
        </div>

        {approvals.isPending ? (
          <div className="p-6">
            <Skeleton className="h-24" />
          </div>
        ) : approvals.isError ? (
          <div className="p-5">
            <Banner kind="bad">{errText(approvals.error, 'Couldn’t load timesheets.')}</Banner>
          </div>
        ) : pendingTs.length === 0 ? (
          <p className="p-5 text-[14px] text-ink-3">No submitted timesheets waiting for your decision.</p>
        ) : (
          <ul className="divide-y divide-line">
            {pendingTs.map((t) => (
              <li key={t.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                <div className="flex items-center gap-3 min-w-0">
                  <Avatar name={t.employee.full_name} seed={t.employee.employee_id} />
                  <div className="min-w-0">
                    <p className="font-semibold text-ink">
                      {t.employee.full_name}{' '}
                      <span className="font-normal text-ink-3">({t.employee.employee_id})</span>
                    </p>
                    <p className="tabular text-[13px] text-ink-2">
                      <span className="font-medium text-ink">{dayName(t.work_date)}</span>
                      {' · '}
                      <span className="font-semibold text-ink">{hm(t.total_minutes)}</span> logged
                      {' · '}
                      <span>{t.entries.map((e) => e.project?.name ?? e.category.name).join(', ')}</span>
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <StatusPill tone="attention">Waiting for you</StatusPill>
                  <Link
                    to="/team/approvals?view=timesheets"
                    className="rounded-lg border border-line bg-surface px-3 py-1.5 text-[13px] font-semibold text-ink hover:bg-surface-2"
                  >
                    Review
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  )
}
