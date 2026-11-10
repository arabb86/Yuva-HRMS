import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { FileText, Receipt } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'

import * as payApi from '@/api/payroll'
import { downloadFile } from '@/api/client'
import { Banner, Button, Card, EmptyState, PageHeader, Segmented, Skeleton } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { cx } from '@/lib/cx'
import { formatDate } from '@/lib/labels'
import { Runs } from './Runs'
import { Salaries } from './Salaries'
import { Components, PayrollSettings } from './Setup'
import { Breakdown, errText, money, monthKey, monthName, num } from './shared'

export function PayrollPage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('view') || 'runs'
  const set = (v: string) => { const n = new URLSearchParams(params); if (v === 'runs') n.delete('view'); else n.set('view', v); setParams(n, { replace: true }) }
  const { can } = useAuth()
  return (
    <>
      <PageHeader title="Payroll" description="Salaries as CTC, how they split into pay, and each month’s payroll. HR prepares and finalises; finalising releases payslips." />
      <div className="mb-5">
        <Segmented label="View" value={tab} onChange={set} options={[
          { value: 'runs', label: 'Months' }, { value: 'salaries', label: 'Salaries' }, { value: 'components', label: 'Salary components' },
          ...(can('payroll.manage') ? [{ value: 'settings', label: 'Settings' }] : []),
        ]} />
      </div>
      {tab === 'salaries' ? <Salaries /> : tab === 'components' ? <Components /> : tab === 'settings' ? <PayrollSettings /> : <Runs />}
    </>
  )
}

/* ---------------------------------------------------------------- My payslips */

export function MyPayslipsPage() {
  const list = useQuery({ queryKey: ['payslips'], queryFn: payApi.myPayslips })
  const [open, setOpen] = useState<string | null>(null)
  const selected = open ?? (list.data?.[0] ? monthKey(list.data[0].month) : null)
  const slip = useQuery({ queryKey: ['payslips', selected], queryFn: () => payApi.myPayslip(selected!), enabled: !!selected })
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const p = slip.data
  return (
    <>
      <PageHeader title="My payslips" description="Released after HR finalises each month’s payroll." />
      {list.isPending ? <Skeleton className="h-64 rounded-2xl" /> : !list.data?.length ? (
        <Card><EmptyState icon={Receipt} title="No payslips yet">Your payslip appears here once HR finalises a month’s payroll.</EmptyState></Card>
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[280px_minmax(0,1fr)]">
          <Card className="self-start">
            <ul className="divide-y divide-line">
              {list.data.map((s) => {
                const key = monthKey(s.month)
                return (
                  <li key={key}>
                    <button type="button" onClick={() => setOpen(key)} aria-current={key === selected ? 'true' : undefined}
                      className={cx('flex w-full items-center gap-3 px-5 py-3.5 text-left hover:bg-surface-2/60', key === selected && 'bg-brand-soft/60')}>
                      <span className="flex-1"><span className="block font-semibold">{monthName(s.month)}</span>
                        {s.version > 1 && <span className="block text-[12px] text-ink-3">Corrected</span>}</span>
                      <span className="tabular font-semibold">{money(s.net)}</span>
                    </button>
                  </li>
                )
              })}
            </ul>
          </Card>
          <Card className="p-6">
            {slip.isPending ? <Skeleton className="h-96" /> : slip.isError ? <Banner kind="bad">{errText(slip.error, 'Couldn’t load.')}</Banner> : p && (
              <div className="flex flex-col gap-5">
                <div className="flex flex-wrap items-start gap-3">
                  <div className="flex-1">
                    <h2 className="text-[20px] font-bold">{monthName(p.month)}</h2>
                    <p className="text-[13.5px] text-ink-3">{p.company} · released {formatDate(p.released_at.slice(0, 10))}{p.version > 1 && ` · corrected (version ${p.version})`}</p>
                  </div>
                  <Button variant="secondary" busy={busy} onClick={async () => {
                    setBusy(true)
                    try { await downloadFile(payApi.myPdfPath(monthKey(p.month)), `payslip-${monthKey(p.month)}.pdf`) } catch { toast('bad', 'Couldn’t download.') } finally { setBusy(false) }
                  }}><FileText aria-hidden className="size-4" /> Download PDF</Button>
                </div>
                <dl className="grid grid-cols-2 gap-x-6 gap-y-2 rounded-xl bg-surface-2 p-4 text-[13.5px] sm:grid-cols-3">
                  {([['Employee ID', p.employee.employee_id], ['Designation', p.employee.designation], ['Department', p.employee.department],
                    ['Bank', [p.employee.bank_name, p.employee.bank_account].filter(Boolean).join(' ')], ['PAN', p.employee.pan],
                    ['Paid days', `${num(p.paid_days)} of ${num(p.period_days)}`], ['Annual CTC', money(p.annual_ctc)]] as const).map(([l, v]) => (
                    <div key={l}><dt className="text-ink-3">{l}</dt><dd className="font-semibold">{v || '—'}</dd></div>
                  ))}
                </dl>
                <Breakdown monthlyCtc={p.monthly_ctc} lines={p.breakdown} gross={p.gross} employerCosts={p.employer_costs} deductions={p.deductions} net={p.net} />
              </div>
            )}
          </Card>
        </div>
      )}
    </>
  )
}
