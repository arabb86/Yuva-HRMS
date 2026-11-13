import { ApiError } from '@/api/client'
import type { BreakdownLine, PayIssue } from '@/api/types'
import { Banner } from '@/components/ui'
import { cx } from '@/lib/cx'

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
export const money = (v: string | number | null | undefined) => (v === null || v === undefined || v === '' ? '—' : inr.format(Number(v)))
export const num = (v: string | number | null | undefined) => {
  if (v === null || v === undefined) return '—'
  const n = Number(v)
  return Number.isInteger(n) ? String(n) : String(Number(n.toFixed(2)))
}
export const monthName = (m: string) => new Date(`${m.slice(0, 7)}-01T00:00:00`).toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })
export const monthKey = (m: string) => m.slice(0, 7)

export function errText(e: unknown, fallback = 'That didn’t work.') {
  if (!(e instanceof ApiError)) return fallback
  const first = Object.values(e.details ?? {})[0]
  return first && !e.message.includes(first) ? `${e.message} ${first}` : e.message
}

export function Issues({ items }: { items: PayIssue[] }) {
  if (!items.length) return null
  const block = items.filter((i) => i.level === 'block')
  const warn = items.filter((i) => i.level === 'warn')
  return (
    <div className="flex flex-col gap-2">
      {block.length > 0 && <Banner kind="bad" title="Must be fixed before finalising">{block.map((i) => <span key={i.message} className="block">{i.message}</span>)}</Banner>}
      {warn.length > 0 && <Banner kind="attention" title="Check">{warn.map((i) => <span key={i.message} className="block">{i.message}</span>)}</Banner>}
    </div>
  )
}

function Group({ title, lines, total, totalLabel, showFull, tone }: {
  title: string; lines: BreakdownLine[]; total: string; totalLabel: string; showFull: boolean; tone?: 'muted'
}) {
  return (
    <div>
      <div className="flex items-baseline justify-between border-b border-line pb-1.5">
        <h4 className="text-[13px] font-bold tracking-wide text-ink-3 uppercase">{title}</h4>
        {showFull && <span className="text-[12px] text-ink-3">Full month · This month</span>}
      </div>
      <ul className="divide-y divide-line">
        {lines.length === 0 && <li className="py-2 text-[13.5px] text-ink-3">None</li>}
        {lines.map((l) => (
          <li key={l.component_id} className="flex items-baseline gap-3 py-2">
            <span className="min-w-0 flex-1">
              <span className={cx('block text-[14px] font-medium', tone === 'muted' && 'text-ink-2')}>{l.name}</span>
              <span className="block text-[12px] text-ink-3">{l.basis}</span>
            </span>
            {showFull && <span className="tabular w-24 text-right text-[13px] text-ink-3">{l.full !== null ? money(l.full) : ''}</span>}
            <span className="tabular w-24 text-right text-[14px] font-semibold">{money(l.amount)}</span>
          </li>
        ))}
      </ul>
      <div className="flex justify-between rounded-lg bg-surface-2 px-3 py-2 text-[14px] font-bold">
        <span>{totalLabel}</span><span className="tabular">{money(total)}</span>
      </div>
    </div>
  )
}

/** CTC → employer contributions → gross (earnings) → deductions → net pay. */
export function Breakdown({ monthlyCtc, lines, gross, employerCosts, deductions, net, showFull = true }: {
  monthlyCtc: string; lines: BreakdownLine[]; gross: string; employerCosts: string; deductions: string; net: string; showFull?: boolean
}) {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-between rounded-xl bg-surface-2 px-4 py-3 text-[15px] font-bold">
        <span>Monthly CTC</span><span className="tabular">{money(monthlyCtc)}</span>
      </div>
      <Group title="Employer contributions (inside CTC)" lines={lines.filter((l) => l.kind === 'employer')} total={employerCosts}
        totalLabel="Employer contributions" showFull={showFull} tone="muted" />
      <Group title="Earnings" lines={lines.filter((l) => l.kind === 'earning')} total={gross} totalLabel="Gross salary" showFull={showFull} />
      <Group title="Deductions" lines={lines.filter((l) => l.kind === 'deduction')} total={deductions} totalLabel="Total deductions" showFull={false} />
      <div className="flex justify-between rounded-xl bg-brand px-4 py-3 text-[16px] font-bold text-white">
        <span>Net pay</span><span className="tabular">{money(net)}</span>
      </div>
    </div>
  )
}
