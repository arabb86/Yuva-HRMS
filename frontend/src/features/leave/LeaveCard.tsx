import { useQuery } from '@tanstack/react-query'
import { CalendarDays } from 'lucide-react'
import { Link } from 'react-router-dom'
import { SectionIcon } from '@/components/brand'

import * as leaveApi from '@/api/leave'
import { Card, Skeleton } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { TypeDot, num } from './shared'

/** Home: your leave balances, and requests waiting for you if you approve leave. */
export function LeaveCard() {
  const { can } = useAuth()
  const approver = can('leave.manage') && !can('dashboard.hr') // the HR dashboard shows what's waiting
  const mine = useQuery({ queryKey: ['leave', 'mine'], queryFn: leaveApi.mine, enabled: can('me.leave') })
  const waiting = useQuery({ queryKey: ['leave', 'summary'], queryFn: () => leaveApi.summary(), enabled: approver })
  const d = mine.data
  if (!can('me.leave') && !approver) return null
  if (d && !d.balances.length && !waiting.data?.pending) return null
  return (
    <Card className="p-6">
      <div className="mb-4 flex items-center justify-between">
        <span className="flex items-center gap-3"><SectionIcon icon={CalendarDays} tone="indigo" /><h2 className="text-[17px] font-bold tracking-[-0.01em]">Leave</h2></span>
        {can('me.leave') && <Link to="/me/leave" className="text-[14px] font-semibold text-brand hover:underline">My leave</Link>}
      </div>
      {mine.isPending && can('me.leave') ? <Skeleton className="h-16" /> : (
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(140px,1fr))] gap-3">
          {d?.balances.filter((b) => b.leave_type.is_active).map((b) => (
            <li key={b.leave_type.id} className="rounded-xl bg-surface-2 px-4 py-3">
              <p className="flex items-center gap-1.5 text-[13px] font-medium text-ink-2"><TypeDot color={b.leave_type.color} /><span className="truncate">{b.leave_type.name}</span></p>
              <p className="tabular mt-0.5 text-[22px] leading-tight font-bold">{num(b.available)}</p>
            </li>
          ))}
        </ul>
      )}
      {!!waiting.data?.pending && (
        <Link to="/hr/leave"
          className="mt-4 flex items-center justify-between rounded-xl bg-attention-soft/70 px-4 py-3 text-[14px] font-semibold hover:bg-attention-soft">
          <span>{waiting.data.pending} leave {waiting.data.pending === 1 ? 'request is' : 'requests are'} waiting for you</span>
          <span className="text-brand">Review</span>
        </Link>
      )}
    </Card>
  )
}
