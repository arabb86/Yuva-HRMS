import { Navigate } from 'react-router-dom'

import { PageHeader } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { usesMySpace } from '@/features/shell/nav'
import { TodayCard } from '@/features/attendance/TodayCard'
import { LeaveCard } from '@/features/leave/LeaveCard'
import { HomeTrainingCard } from '@/features/training/TrainingCard'
import { MyRequestsCard, ThisWeekCard } from '@/features/home/EmployeeCards'
import { LatestPayslipCard, NextHolidayCard, UnsentTimesheetsCard } from '@/features/dashboard/MyCards'

/**
 * My Space overview (19 Nov 2026): in HR's portal, the person's own check-in, leave, pay and training,
 * moved here from Home so Home is only the HR overview. Employees keep these on Home.
 */
export function MySpacePage() {
  const { can } = useAuth()
  if (!usesMySpace(can)) return <Navigate to="/" replace />
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="My Space" description="Your own attendance, leave, timesheets, pay and training." />
      {can('me.attendance') && <TodayCard />}
      <ThisWeekCard />
      {/* Same arrangement as an employee's Home: what's waiting on you on the left, balances and pay on the right. */}
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] xl:has-[>div:empty]:grid-cols-[minmax(0,1fr)]">
        <div className="peer flex flex-col gap-6 empty:hidden">
          <UnsentTimesheetsCard />
          <MyRequestsCard />
          <HomeTrainingCard />
        </div>
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 empty:hidden md:peer-empty:grid-cols-2 xl:peer-empty:grid-cols-3">
          <LeaveCard />
          <NextHolidayCard />
          <LatestPayslipCard />
        </div>
      </div>
    </div>
  )
}
