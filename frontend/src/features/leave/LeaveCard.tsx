import { useQuery } from '@tanstack/react-query'
import { CalendarDays, Plane, Plus, Sun } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { CardHead, EmptyLine } from '@/components/brand'

import * as attApi from '@/api/attendance'
import * as leaveApi from '@/api/leave'
import { Button, Card, Skeleton } from '@/components/ui'
import { localDate } from '@/features/attendance/shared'
import { formatDate } from '@/lib/labels'
import { useAuth } from '@/features/auth/AuthProvider'
import { TypeDot, num } from './shared'

/**
 * Home: your leave balances ("available of the year's total"), your next approved leave and Apply for leave
 * (20 Nov 2026), and requests waiting for you if you approve leave.
 */
export function LeaveCard({ holiday = true }: { holiday?: boolean }) {
  const { can } = useAuth()
  const navigate = useNavigate()
  const approver = can('leave.manage') && !can('dashboard.hr') // the HR dashboard shows what's waiting
  const mine = useQuery({ queryKey: ['leave', 'mine'], queryFn: leaveApi.mine, enabled: can('me.leave') })
  const waiting = useQuery({ queryKey: ['leave', 'summary'], queryFn: () => leaveApi.summary(), enabled: approver })
  const requests = useQuery({ queryKey: ['leave', 'mine', 'requests'], queryFn: leaveApi.myRequests, enabled: can('me.leave') })
  // The next company holiday, one line under your own leave (20 Nov 2026).
  const y = new Date().getFullYear()
  const hols = useQuery({ queryKey: ['holidays', y], queryFn: () => attApi.holidays(y), staleTime: 3_600_000, enabled: holiday && can('me.leave') })
  const holsNext = useQuery({ queryKey: ['holidays', y + 1], queryFn: () => attApi.holidays(y + 1), staleTime: 3_600_000, enabled: holiday && can('me.leave') && new Date().getMonth() === 11 })
  const d = mine.data
  if (!can('me.leave') && !approver) return null
  const today = localDate()
  const next = (requests.data ?? []).filter((r) => r.status === 'approved' && r.end_date >= today)
    .sort((a, b) => a.start_date.localeCompare(b.start_date))[0]
  const active = d?.balances.filter((b) => b.leave_type.is_active) ?? []
  return (
    <Card className="p-6">
      <CardHead icon={CalendarDays} title="Leave" to={can('me.leave') ? '/me/leave' : undefined} link="My leave" />
      {mine.isPending && can('me.leave') ? <Skeleton className="h-16" /> : can('me.leave') && !active.length ? (
        <EmptyLine>HR hasn’t set up leave types yet. Your balances will show here.</EmptyLine>
      ) : (
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-3">
          {active.map((b) => {
            const total = b.year_total !== null ? Number(b.year_total) : null
            const left = Number(b.available)
            const pct = total ? Math.max(0, Math.min(100, (left / total) * 100)) : null
            return (
              <li key={b.leave_type.id} className="rounded-xl bg-surface-2 px-4 py-3">
                <p className="flex items-center gap-1.5 text-[13px] font-medium text-ink-2"><TypeDot color={b.leave_type.color} /><span className="truncate">{b.leave_type.name}</span></p>
                <p className="mt-0.5 flex items-baseline gap-1.5">
                  <span className="tabular text-[22px] leading-tight font-bold">{num(b.available)}</span>
                  {total !== null && <span className="tabular text-[13px] text-ink-3">of {num(b.year_total)}</span>}
                </p>
                {pct !== null && (
                  <span aria-hidden className="mt-2 block h-1.5 overflow-hidden rounded-full bg-line">
                    <span className="block h-full rounded-full" style={{ width: `${pct}%`, background: b.leave_type.color }} />
                  </span>
                )}
                {Number(b.booked) > 0 && <p className="mt-1.5 text-[12px] text-ink-3">{num(b.booked)} waiting for approval</p>}
              </li>
            )
          })}
        </ul>
      )}
      {next && (
        <Link to="/me/leave" className="mt-3 flex items-center gap-3 rounded-xl border border-line px-4 py-3 hover:bg-surface-2/60">
          <Plane aria-hidden className="size-4 flex-none text-brand" />
          <span className="min-w-0 flex-1 text-[14px]">
            <span className="font-semibold">Next leave: </span>
            {next.leave_type.name}, {next.start_date === next.end_date ? formatDate(next.start_date) : `${formatDate(next.start_date)} – ${formatDate(next.end_date)}`}
          </span>
        </Link>
      )}
      {holiday && can('me.leave') && hols.isSuccess && (() => {
        const h = [...(hols.data ?? []), ...(holsNext.data ?? [])].filter((x) => x.date >= today).sort((a, b) => a.date.localeCompare(b.date))[0]
        const inDays = h ? Math.round((new Date(`${h.date}T00:00:00`).getTime() - new Date(`${today}T00:00:00`).getTime()) / 86_400_000) : 0
        return (
          <p className="mt-3 flex items-center gap-3 rounded-xl border border-line px-4 py-3 text-[14px]">
            <Sun aria-hidden className="size-4 flex-none text-teal" />
            {h ? (
              <span className="min-w-0 flex-1"><span className="font-semibold">Next holiday: </span>{h.name}, {formatDate(h.date)}
                <span className="text-ink-3"> · {inDays === 0 ? 'today' : inDays === 1 ? 'tomorrow' : `in ${inDays} days`}</span></span>
            ) : <span className="text-ink-3">No upcoming holidays added yet.</span>}
          </p>
        )
      })()}
      {d?.can_apply && (
        <Button variant="secondary" className="mt-3 w-full" onClick={() => navigate('/me/leave?apply=1')}>
          <Plus aria-hidden className="size-4" /> Apply for leave
        </Button>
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
