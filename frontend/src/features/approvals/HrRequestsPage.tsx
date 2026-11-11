import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'

import * as attApi from '@/api/attendance'
import * as leaveApi from '@/api/leave'
import * as tsApi from '@/api/timesheets'
import { PageHeader, Segmented } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { AttendanceRequests } from '@/features/attendance/pages'
import { LeaveRequests } from '@/features/leave/pages'
import { TimesheetReview } from '@/features/timesheets/pages'

function useParam(name: string, fallback: string): [string, (v: string) => void] {
  const [params, setParams] = useSearchParams()
  const value = params.get(name) || fallback
  return [value, (v) => { const n = new URLSearchParams(params); n.delete('status'); if (v && v !== fallback) n.set(name, v); else n.delete(name); setParams(n, { replace: true }) }]
}

/**
 * For the person the System Admin named to approve HR's own leave, timesheets and attendance requests.
 * The server only shows them HR's requests; HR themselves see everyone's on their own pages.
 */
export function HrRequestsPage() {
  const { can } = useAuth()
  const [tab, setTab] = useParam('view', 'leave')
  const leave = useQuery({ queryKey: ['leave', 'requests', 'pending', '', true], queryFn: () => leaveApi.requests('pending', '', true) })
  const ts = useQuery({ queryKey: ['timesheets', 'queue', 'submitted', true], queryFn: () => tsApi.queue('submitted', undefined, true) })
  const att = useQuery({ queryKey: ['attendance', 'requests', 'pending', true], queryFn: () => attApi.requests('pending', true) })
  const isHr = can('leave.manage') || can('timesheets.manage') || can('attendance.manage')
  return (
    <>
      <PageHeader title="HR’s requests" description={isHr
        ? 'Leave, timesheets and attendance requests from HR that are waiting for you.'
        : 'You approve HR’s own leave, timesheets and attendance requests. Only theirs are shown here.'} />
      <div className="mb-5">
        <Segmented label="View" value={tab} onChange={setTab} options={[
          { value: 'leave', label: 'Leave', count: leave.data?.length },
          { value: 'timesheets', label: 'Timesheets', count: ts.data?.length },
          { value: 'attendance', label: 'Attendance', count: att.data?.length },
        ]} />
      </div>
      {tab === 'timesheets' ? <TimesheetReview hrOnly /> : tab === 'attendance' ? <AttendanceRequests hrOnly /> : <LeaveRequests hrOnly />}
    </>
  )
}
