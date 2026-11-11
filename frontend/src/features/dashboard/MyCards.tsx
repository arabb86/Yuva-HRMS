import { useQuery } from '@tanstack/react-query'
import { ChevronRight, ClipboardList, Receipt } from 'lucide-react'
import { Link } from 'react-router-dom'

import * as dashApi from '@/api/dashboard'
import * as payApi from '@/api/payroll'
import { Card } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { formatDate } from '@/lib/labels'
import { money, monthName } from '@/features/payroll/shared'

/** Home: the latest released payslip. Hidden until there is one. */
export function LatestPayslipCard() {
  const { can } = useAuth()
  const list = useQuery({ queryKey: ['payslips'], queryFn: payApi.myPayslips, enabled: can('me.payslips') })
  const p = list.data?.[0]
  if (!p) return null
  return (
    <Card className="p-6">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-[17px] font-bold tracking-[-0.01em]">Latest payslip</h2>
        <Link to="/me/payslips" className="text-[14px] font-semibold text-brand hover:underline">All payslips</Link>
      </div>
      <Link to="/me/payslips" className="-mx-2 flex items-center gap-3 rounded-xl px-2 py-2 hover:bg-surface-2/60" aria-label={`${monthName(p.month)} payslip, net pay ${money(p.net)}`}>
        <span className="flex size-10 flex-none items-center justify-center rounded-xl bg-brand-soft text-brand"><Receipt aria-hidden className="size-5" /></span>
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{monthName(p.month)}{p.version > 1 && <span className="ml-2 text-[12.5px] font-normal text-ink-3">Corrected</span>}</span>
          <span className="block text-[13px] text-ink-3">Released {formatDate(p.released_at.slice(0, 10))}</span>
        </span>
        <span className="text-right"><span className="block text-[12px] text-ink-3">Net pay</span><span className="tabular text-[20px] font-bold">{money(p.net)}</span></span>
        <ChevronRight aria-hidden className="size-4 flex-none text-ink-3" />
      </Link>
    </Card>
  )
}

/** Home: past working days with no timesheet sent. Hidden when there are none. */
export function UnsentTimesheetsCard() {
  const { can } = useAuth()
  const q = useQuery({ queryKey: ['timesheets', 'unsent'], queryFn: dashApi.unsentTimesheets, enabled: can('me.timesheets') })
  if (!q.data?.count) return null
  const n = q.data.count
  return (
    <Card className="p-6">
      <Link to="/me/timesheets" className="flex items-center gap-3 rounded-xl bg-attention-soft/70 px-4 py-3 hover:bg-attention-soft">
        <ClipboardList aria-hidden className="size-5 flex-none text-attention" />
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{n} {n === 1 ? 'day’s timesheet hasn’t' : 'days’ timesheets haven’t'} been sent</span>
          {q.data.oldest && <span className="block text-[13px] text-ink-2">The oldest is {formatDate(q.data.oldest)}. You can fill in up to 30 days back.</span>}
        </span>
        <span className="flex-none text-[14px] font-semibold text-brand">Fill in</span>
      </Link>
    </Card>
  )
}
