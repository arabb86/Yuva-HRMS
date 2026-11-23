import { useQuery } from '@tanstack/react-query'
import { Users } from 'lucide-react'

import * as teamApi from '@/api/team'
import { ApiError } from '@/api/client'
import { Avatar, Banner, Card, EmptyState, PageHeader, Skeleton, StatusPill } from '@/components/ui'
import { todayLong } from '@/lib/format'

function errText(e: unknown, fallback = 'That didn’t work.') {
  if (e instanceof ApiError) return e.message
  return fallback
}

export function TeamAttendancePage() {
  const summary = useQuery({ queryKey: ['team', 'summary'], queryFn: teamApi.getTeamSummary })
  const members = useQuery({ queryKey: ['team', 'members'], queryFn: teamApi.listTeamMembers })

  const s = summary.data

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Team attendance"
        description={`Attendance and presence for your direct reports today (${todayLong()}).`}
      />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">Total team</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold">{s?.team_count ?? 0}</p>
          )}
        </div>
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">Present</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold text-good">{s?.present_today ?? 0}</p>
          )}
        </div>
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">On leave</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold text-brand">{s?.on_leave_today ?? 0}</p>
          )}
        </div>
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">Not checked in</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold text-ink-3">
              {Math.max(0, (s?.team_count ?? 0) - (s?.present_today ?? 0) - (s?.on_leave_today ?? 0))}
            </p>
          )}
        </div>
      </div>

      <Card>
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-[16px] font-bold">Today's Attendance Register</h2>
        </div>

        {members.isPending ? (
          <div className="p-6">
            <Skeleton className="h-40" />
          </div>
        ) : members.isError ? (
          <div className="p-5">
            <Banner kind="bad">{errText(members.error, 'Couldn’t load team attendance.')}</Banner>
          </div>
        ) : !members.data?.length ? (
          <EmptyState icon={Users} title="No direct reports">
            Add team members from the My team page to track their attendance here.
          </EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-[14px]">
              <thead>
                <tr className="border-b border-line text-[12.5px] font-semibold text-ink-3">
                  <th scope="col" className="px-5 pt-4 pb-2.5 font-semibold">Person</th>
                  <th scope="col" className="px-3 pt-4 pb-2.5 font-semibold">Department & Role</th>
                  <th scope="col" className="px-3 pt-4 pb-2.5 font-semibold">Status</th>
                  <th scope="col" className="px-5 pt-4 pb-2.5 text-right font-semibold">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {members.data.map((m) => (
                  <tr key={m.id} className="hover:bg-surface-2/50 transition-colors">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <Avatar name={m.full_name} seed={m.employee_code} />
                        <div>
                          <p className="font-semibold text-ink">{m.full_name}</p>
                          <p className="tabular text-[12.5px] text-ink-3">{m.employee_code}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3.5">
                      <p className="font-medium">{m.designation?.name ?? '—'}</p>
                      <p className="text-[12.5px] text-ink-3">{m.department?.name ?? '—'}</p>
                    </td>
                    <td className="px-3 py-3.5">
                      {m.attendance_today === 'present' ? (
                        <StatusPill tone="good">Present</StatusPill>
                      ) : m.attendance_today === 'late' ? (
                        <StatusPill tone="attention">Late</StatusPill>
                      ) : m.attendance_today === 'half_day' ? (
                        <StatusPill tone="attention">Half day</StatusPill>
                      ) : m.attendance_today === 'on_leave' ? (
                        <StatusPill tone="brand">{m.leave_today ? `On leave (${m.leave_today})` : 'On leave'}</StatusPill>
                      ) : m.attendance_today === 'remote' ? (
                        <StatusPill tone="brand">Remote</StatusPill>
                      ) : (
                        <StatusPill tone="neutral">Not checked in</StatusPill>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right text-[13px] text-ink-2">
                      {m.attendance_today === 'on_leave' && m.leave_today ? (
                        <span>{m.leave_today}</span>
                      ) : m.attendance_today === 'present' || m.attendance_today === 'late' ? (
                        <span className="text-good font-medium">Checked in today</span>
                      ) : (
                        <span className="text-ink-3">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
