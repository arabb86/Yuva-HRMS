import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import * as teamApi from '@/api/team'
import { Avatar, Card, PageHeader, Skeleton, StatusPill } from '@/components/ui'
import { TypeDot, days, when } from '@/features/leave/shared'
import { cx } from '@/lib/cx'

export function TeamLeavePage() {
  const summary = useQuery({ queryKey: ['team', 'summary'], queryFn: teamApi.getTeamSummary })
  const members = useQuery({ queryKey: ['team', 'members'], queryFn: teamApi.listTeamMembers })
  const approvals = useQuery({ queryKey: ['team', 'approvals'], queryFn: teamApi.getTeamApprovals })

  const s = summary.data
  const onLeaveMembers = (members.data ?? []).filter((m) => m.attendance_today === 'on_leave')
  const pendingRequests = approvals.data?.leave ?? []

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Team leave"
        description="Who’s away from your team today and upcoming leave requests."
      />

      <div className="grid grid-cols-2 gap-3 sm:max-w-md">
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">On leave today</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold text-brand">{s?.on_leave_today ?? 0}</p>
          )}
        </div>
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">Leave waiting for decision</p>
          {approvals.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <div className="mt-1 flex items-baseline justify-between">
              <p
                className={cx(
                  'tabular text-[26px] leading-tight font-bold',
                  pendingRequests.length > 0 ? 'text-attention' : 'text-ink-3',
                )}
              >
                {pendingRequests.length}
              </p>
              {pendingRequests.length > 0 && (
                <Link to="/team/approvals?view=leave" className="text-[13px] font-semibold text-brand hover:underline">
                  Review
                </Link>
              )}
            </div>
          )}
        </div>
      </div>

      {/* On Leave Today */}
      <Card>
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-[16px] font-bold">On leave today</h2>
        </div>
        {members.isPending ? (
          <div className="p-6">
            <Skeleton className="h-20" />
          </div>
        ) : onLeaveMembers.length === 0 ? (
          <p className="p-5 text-[14px] text-ink-3">Everyone in your team is working today.</p>
        ) : (
          <ul className="divide-y divide-line">
            {onLeaveMembers.map((m) => (
              <li key={m.id} className="flex items-center justify-between p-4">
                <div className="flex items-center gap-3">
                  <Avatar name={m.full_name} seed={m.employee_code} />
                  <div>
                    <p className="font-semibold">{m.full_name}</p>
                    <p className="text-[12.5px] text-ink-3">
                      {m.employee_code} · {m.department?.name}
                    </p>
                  </div>
                </div>
                <StatusPill tone="brand">{m.leave_today ?? 'On leave'}</StatusPill>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {/* Pending Leave Requests */}
      <Card>
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="text-[16px] font-bold">Waiting for your approval</h2>
          {pendingRequests.length > 0 && (
            <Link to="/team/approvals?view=leave" className="text-[13.5px] font-semibold text-brand hover:underline">
              Open approvals ({pendingRequests.length})
            </Link>
          )}
        </div>
        {approvals.isPending ? (
          <div className="p-6">
            <Skeleton className="h-24" />
          </div>
        ) : pendingRequests.length === 0 ? (
          <p className="p-5 text-[14px] text-ink-3">No leave requests waiting for your approval.</p>
        ) : (
          <ul className="divide-y divide-line">
            {pendingRequests.map((r) => (
              <li key={r.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
                <div className="flex items-center gap-3 min-w-0">
                  <Avatar name={r.employee.full_name} seed={r.employee.employee_id} />
                  <div className="min-w-0">
                    <p className="font-semibold text-ink">
                      {r.employee.full_name}{' '}
                      <span className="font-normal text-ink-3">({r.employee.employee_id})</span>
                    </p>
                    <p className="tabular text-[13px] text-ink-2">
                      <span className="inline-flex items-center gap-1 font-medium">
                        <TypeDot color={r.leave_type.color} />
                        {r.leave_type.name}
                      </span>
                      {' · '}
                      {when(r)} ({days(r.days)})
                    </p>
                    <p className="mt-0.5 text-[13px] text-ink-3">“{r.reason}”</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusPill tone="attention">Waiting for you</StatusPill>
                  <Link
                    to="/team/approvals?view=leave"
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
