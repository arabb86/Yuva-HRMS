import { Navigate } from 'react-router-dom'

import { PageHeader } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { usesMySpace } from '@/features/shell/nav'
import { TodayCard } from '@/features/attendance/TodayCard'
import { MyHome } from '@/features/home/EmployeeCards'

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
      <MyHome />
    </div>
  )
}
