import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, RotateCcw, Send } from 'lucide-react'

import * as tsApi from '@/api/timesheets'
import type { MonthlyDayRow, MonthlyTimesheet, MonthlyTimesheetStatus } from '@/api/types'
import { Banner, Button, Dialog, Segmented, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { formatDate } from '@/lib/labels'
import { dayName, errText, hm } from './shared'

const MONTHLY_STATUS: Record<MonthlyTimesheetStatus, { label: string; tone: 'neutral' | 'attention' | 'good' | 'bad' }> = {
  draft: { label: 'Draft', tone: 'neutral' },
  submitted: { label: 'Submitted', tone: 'attention' },
  manager_approved: { label: 'Waiting for HR', tone: 'attention' },
  returned: { label: 'Returned', tone: 'bad' },
  approved: { label: 'Approved', tone: 'good' },
}

export function MonthlySheetBody({
  data,
  onOpenDay,
}: {
  data: MonthlyTimesheet
  onOpenDay?: (day: string) => void
}) {
  const qc = useQueryClient()
  const toast = useToast()
  const [note, setNote] = useState('')
  const [action, setAction] = useState<'approve' | 'return' | 'reopen' | 'hr_submit' | null>(null)

  const submitM = useMutation({
    mutationFn: () => tsApi.submitMonthly(data.month),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['timesheets'] })
      toast('good', 'Monthly timesheet submitted.')
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t submit.')),
  })

  const decideM = useMutation({
    mutationFn: () => {
      if (action === 'hr_submit') return tsApi.hrSubmitMonthly(data.employee.id, data.month, note.trim())
      if (!data.id) throw new Error('Missing monthly timesheet')
      if (action === 'approve') return tsApi.approveMonthly(data.id, note.trim() || null)
      if (action === 'return') return tsApi.returnMonthly(data.id, note.trim())
      return tsApi.reopenMonthly(data.id, note.trim())
    },
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['timesheets'] })
      toast('good', action === 'approve' ? 'Approved.' : action === 'return' ? 'Returned to employee.' : action === 'hr_submit' ? 'Submitted for leaver.' : 'Reopened.')
      setAction(null)
      setNote('')
    },
    onError: (e) => toast('bad', errText(e)),
  })

  const st = MONTHLY_STATUS[data.status]

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <StatusPill tone={st.tone}>{st.label}</StatusPill>
          <span className="text-[13.5px] text-ink-3">Deadline: {formatDate(data.deadline)}</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {data.can_submit && (
            <Button busy={submitM.isPending} onClick={() => submitM.mutate()}>
              <Send aria-hidden className="size-4" /> Submit month
            </Button>
          )}
          {data.can_hr_submit && (
            <Button onClick={() => { setAction('hr_submit'); setNote('') }}>
              <Send aria-hidden className="size-4" /> Submit for leaver
            </Button>
          )}
          {data.can_review && (
            <>
              <Button variant="secondary" onClick={() => { setAction('return'); setNote('') }}>Return</Button>
              <Button onClick={() => { setAction('approve'); setNote('') }}>
                <CheckCircle2 aria-hidden className="size-4" /> Approve
              </Button>
            </>
          )}
          {data.can_reopen && (
            <Button variant="secondary" onClick={() => { setAction('reopen'); setNote('') }}>
              <RotateCcw aria-hidden className="size-4" /> Reopen
            </Button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-xl border border-line p-3"><div className="text-[12.5px] text-ink-3">Office hours</div><div className="text-[20px] font-bold tabular">{hm(data.office_minutes_total)}</div></div>
        <div className="rounded-xl border border-line p-3"><div className="text-[12.5px] text-ink-3">Activity hours</div><div className="text-[20px] font-bold tabular">{hm(data.activity_minutes_total)}</div></div>
        <div className="rounded-xl border border-line p-3"><div className="text-[12.5px] text-ink-3">Warnings</div><div className="text-[20px] font-bold tabular">{data.warnings.length}</div></div>
        <div className="rounded-xl border border-line p-3"><div className="text-[12.5px] text-ink-3">Days</div><div className="text-[20px] font-bold tabular">{data.days.length}</div></div>
      </div>

      {data.warnings.length > 0 && (
        <Banner kind="attention">
          <div className="flex items-start gap-2">
            <AlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0" />
            <div>
              <p className="font-semibold">Needs attention (warnings, not blockers)</p>
              <ul className="mt-1 list-disc pl-4 text-[13px]">
                {data.warnings.slice(0, 6).map((w, i) => <li key={`${w.date}-${i}`}>{w.message}</li>)}
                {data.warnings.length > 6 && <li>and {data.warnings.length - 6} more…</li>}
              </ul>
            </div>
          </div>
        </Banner>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-left text-[13.5px]">
          <thead>
            <tr className="border-b border-line text-[12px] font-semibold uppercase tracking-wide text-ink-3">
              <th className="py-2 pr-3">Date</th>
              <th className="py-2 pr-3">Attendance</th>
              <th className="py-2 pr-3">In / Out</th>
              <th className="py-2 pr-3">Office</th>
              <th className="py-2 pr-3">Activities</th>
              <th className="py-2 pr-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {data.days.map((row: MonthlyDayRow) => (
              <tr key={row.date} className="hover:bg-surface-2/60">
                <td className="py-2.5 pr-3 font-medium whitespace-nowrap">{dayName(row.date)}</td>
                <td className="py-2.5 pr-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span>{row.leave_name ?? row.holiday_name ?? row.status.replace(/_/g, ' ')}</span>
                    {row.late && <Tag>Late</Tag>}
                    {row.remote && <Tag>{row.remote.replace(/_/g, ' ')}</Tag>}
                    {row.has_pending_request && <Tag>Pending correction</Tag>}
                  </div>
                </td>
                <td className="py-2.5 pr-3 tabular text-ink-2 whitespace-nowrap">
                  {row.check_in || row.check_out ? `${row.check_in ?? '—'} – ${row.check_out ?? '—'}` : '—'}
                </td>
                <td className="py-2.5 pr-3 tabular whitespace-nowrap">{hm(row.office_minutes)}</td>
                <td className="py-2.5 pr-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="tabular font-medium">{hm(row.activity_minutes)}</span>
                    {row.entries.length > 0 && (
                      <span className="text-[12.5px] text-ink-3">
                        ({row.entries.map((e) => e.category.name).join(', ')})
                      </span>
                    )}
                    {row.flag && <Tag>{row.flag.message}</Tag>}
                    {row.no_activities && <Tag>No activities</Tag>}
                  </div>
                </td>
                <td className="py-2.5 text-right">
                  {data.can_edit && onOpenDay && (
                    <Button variant="ghost" size="sm" onClick={() => onOpenDay(row.date)}>
                      {row.entries.length ? 'Edit' : 'Add'}
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {data.history.length > 0 && (
        <div className="border-t border-line pt-4">
          <h3 className="mb-2 text-[13px] font-bold uppercase tracking-wide text-ink-3">History</h3>
          <ul className="flex flex-col gap-1 text-[13px] text-ink-2">
            {data.history.map((h, i) => (
              <li key={i}>
                <span className="font-semibold capitalize">{h.action.replace(/_/g, ' ')}</span>
                {h.by && ` by ${h.by}`}
                {h.note && ` — “${h.note}”`}
              </li>
            ))}
          </ul>
        </div>
      )}

      <Dialog
        open={action !== null}
        onClose={() => setAction(null)}
        title={action === 'approve' ? 'Approve monthly timesheet' : action === 'return' ? 'Return monthly timesheet' : action === 'hr_submit' ? 'Submit leaver’s final month' : 'Reopen monthly timesheet'}
      >
        <div className="flex flex-col gap-4">
          <TextField
            label={action === 'approve' ? 'Comment (optional)' : 'Comment / reason (required)'}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder={action === 'approve' ? 'Looks good' : 'Explain what needs fixing or why HR is submitting'}
            autoFocus
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAction(null)}>Cancel</Button>
            <Button
              busy={decideM.isPending}
              disabled={(action === 'return' || action === 'reopen' || action === 'hr_submit') && note.trim().length < 2}
              onClick={() => decideM.mutate()}
            >
              {action === 'approve' ? 'Approve' : action === 'return' ? 'Return' : action === 'hr_submit' ? 'Submit' : 'Reopen'}
            </Button>
          </div>
        </div>
      </Dialog>
    </div>
  )
}

export function MonthlyReviewPanel() {
  const [status, setStatus] = useState<'submitted' | 'manager_approved' | 'returned' | 'approved' | 'all'>('submitted')
  const q = useQuery({ queryKey: ['timesheets', 'monthly', 'queue', status], queryFn: () => tsApi.monthlyQueue(status) })
  const lateQ = useQuery({ queryKey: ['timesheets', 'monthly', 'late'], queryFn: tsApi.lateMonthly })
  const [selected, setSelected] = useState<{ employeeId: string; month: string } | null>(null)
  const detailQ = useQuery({
    queryKey: ['timesheets', 'monthly', 'employee', selected?.employeeId, selected?.month],
    queryFn: () => tsApi.employeeMonthly(selected!.employeeId, selected!.month),
    enabled: selected !== null,
  })

  return (
    <div className="flex flex-col gap-5">
      {lateQ.data && lateQ.data.length > 0 && (
        <Banner kind="attention">
          <p className="font-semibold">Unsubmitted monthly timesheets past deadline ({lateQ.data.length})</p>
          <p className="mt-1 text-[13px]">
            {lateQ.data.slice(0, 5).map((x) => `${x.employee.full_name} (${x.month})`).join(' · ')}
            {lateQ.data.length > 5 ? ` · and ${lateQ.data.length - 5} more` : ''}
          </p>
        </Banner>
      )}
      <Segmented
        label="Status"
        value={status}
        onChange={(v) => setStatus(v as typeof status)}
        options={[
          { value: 'submitted', label: 'Waiting' },
          { value: 'returned', label: 'Returned' },
          { value: 'approved', label: 'Approved' },
          { value: 'all', label: 'All' },
        ]}
      />
      {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner> : !q.data.length ? (
        <p className="py-6 text-center text-[14px] text-ink-3">Nothing in this view.</p>
      ) : (
        <ul className="divide-y divide-line">
          {q.data.map((item) => {
            const st = MONTHLY_STATUS[item.status]
            return (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <p className="flex flex-wrap items-center gap-2 font-semibold">
                    {item.employee.full_name}
                    <span className="text-[13px] font-normal text-ink-3">{item.employee.employee_id} · {item.month}</span>
                    <StatusPill tone={st.tone}>{st.label}</StatusPill>
                    {item.warning_count > 0 && <Tag>{item.warning_count} warnings</Tag>}
                  </p>
                  <p className="text-[13px] text-ink-2">
                    Office {hm(item.office_minutes_total)} · Activities {hm(item.activity_minutes_total)}
                  </p>
                </div>
                <Button variant="secondary" size="sm" onClick={() => setSelected({ employeeId: item.employee.id, month: item.month })}>
                  Review
                </Button>
              </li>
            )
          })}
        </ul>
      )}
      <Dialog
        open={selected !== null}
        onClose={() => setSelected(null)}
        title={selected ? `Monthly timesheet · ${selected.month}` : 'Monthly timesheet'}
      >
        {detailQ.isPending ? <Skeleton className="h-48" /> : detailQ.isError ? <Banner kind="bad">{errText(detailQ.error)}</Banner> : detailQ.data && (
          <MonthlySheetBody data={detailQ.data} />
        )}
      </Dialog>
    </div>
  )
}
