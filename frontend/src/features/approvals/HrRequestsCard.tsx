import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import * as attApi from '@/api/attendance'
import * as leaveApi from '@/api/leave'
import * as tsApi from '@/api/timesheets'
import { Card } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'

/** What's waiting from HR for the person who approves HR's own requests. */
export function useHrRequests() {
  const { can } = useAuth()
  const on = can('approvals.hr_requests')
  const leave = useQuery({ queryKey: ['leave', 'requests', 'pending', '', true], queryFn: () => leaveApi.requests('pending', '', true), enabled: on })
  const ts = useQuery({ queryKey: ['timesheets', 'queue', 'submitted', true], queryFn: () => tsApi.queue('submitted', undefined, true), enabled: on })
  const att = useQuery({ queryKey: ['attendance', 'requests', 'pending', true], queryFn: () => attApi.requests('pending', true), enabled: on })
  const items = ([['leave', leave.data?.length ?? 0, 'leave request'], ['timesheets', ts.data?.length ?? 0, 'timesheet day'],
    ['attendance', att.data?.length ?? 0, 'attendance request']] as const).filter(([, n]) => n > 0)
  return { on, items, total: items.reduce((a, [, n]) => a + n, 0) }
}

/** Home, for an approver of HR's requests who isn't a System Admin (a System Admin sees it as a tile under "Needs your attention"). */
export function HrRequestsCard() {
  const { can } = useAuth()
  const { on, items } = useHrRequests()
  if (!on || can('users.read')) return null
  return (
    <Card className="p-6">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-[17px] font-bold tracking-[-0.01em]">HR’s requests</h2>
        <Link to="/approvals" className="text-[14px] font-semibold text-brand hover:underline">Open</Link>
      </div>
      {items.length ? (
        <ul className="flex flex-col gap-2">
          {items.map(([view, n, label]) => (
            <li key={view}>
              <Link to={`/approvals?view=${view}`} className="flex items-center justify-between rounded-xl bg-attention-soft/70 px-4 py-3 text-[14px] font-semibold hover:bg-attention-soft">
                <span>{n} {label}{n === 1 ? '' : 's'} waiting for you</span><span className="text-brand">Review</span>
              </Link>
            </li>
          ))}
        </ul>
      ) : <p className="text-[14px] text-ink-3">Nothing from HR is waiting for you. You approve HR’s own leave, timesheets and attendance requests.</p>}
    </Card>
  )
}
