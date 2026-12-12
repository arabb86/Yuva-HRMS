import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ClipboardList,
  Clock,
  Inbox,
  Paperclip,
} from 'lucide-react'
import { useSearchParams } from 'react-router-dom'

import * as attApi from '@/api/attendance'
import * as leaveApi from '@/api/leave'
import * as teamApi from '@/api/team'
import * as tsApi from '@/api/timesheets'
import { ApiError, downloadFile } from '@/api/client'
import type { AttendanceRequest, LeaveRequest, Timesheet } from '@/api/types'
import { FileViewer, type ViewedFile } from '@/components/FileViewer'
import {
  Avatar,
  Banner,
  Button,
  Card,
  Dialog,
  EmptyState,
  PageHeader,
  Segmented,
  Skeleton,
  StatusPill,
  Tag,
  TextField,
} from '@/components/ui'
import { useToast } from '@/components/toast'
import { KIND, requestWhen } from '@/features/attendance/shared'
import { TypeDot, days, when } from '@/features/leave/shared'
import { dayName, hm } from '@/features/timesheets/shared'
import { timeAgo } from '@/lib/format'

function errText(e: unknown, fallback = 'That didn’t work.') {
  if (e instanceof ApiError) return e.message
  return fallback
}

export function TeamApprovalsPage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('view') || 'leave'
  const setTab = (v: string) => {
    const next = new URLSearchParams(params)
    if (v === 'leave') next.delete('view')
    else next.set('view', v)
    setParams(next, { replace: true })
  }

  const approvals = useQuery({
    queryKey: ['team', 'approvals'],
    queryFn: teamApi.getTeamApprovals,
  })

  const leaveCount = approvals.data?.leave.length ?? 0
  const tsCount = approvals.data?.timesheets.length ?? 0
  const attCount = approvals.data?.attendance.length ?? 0

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Approvals"
        description="Leave, timesheets and attendance requests from your team waiting for your decision."
      />

      <div className="mb-1">
        <Segmented
          label="View"
          value={tab}
          onChange={setTab}
          options={[
            { value: 'leave', label: 'Leave', count: leaveCount },
            { value: 'timesheets', label: 'Timesheets', count: tsCount },
            { value: 'attendance', label: 'Attendance', count: attCount },
          ]}
        />
      </div>

      {approvals.isPending ? (
        <Card className="p-6">
          <Skeleton className="h-40" />
        </Card>
      ) : approvals.isError ? (
        <Banner kind="bad">{errText(approvals.error, 'Couldn’t load approvals.')}</Banner>
      ) : tab === 'timesheets' ? (
        <TeamTimesheetsQueue items={approvals.data.timesheets} />
      ) : tab === 'attendance' ? (
        <TeamAttendanceQueue items={approvals.data.attendance} />
      ) : (
        <TeamLeaveQueue items={approvals.data.leave} />
      )}
    </div>
  )
}

/* ---------------- Leave Approvals ---------------- */

function TeamLeaveQueue({ items }: { items: LeaveRequest[] }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [rejecting, setRejecting] = useState<LeaveRequest | null>(null)
  const [rejectNote, setRejectNote] = useState('')

  const approveM = useMutation({
    mutationFn: (id: string) => leaveApi.approve(id, null),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['team'] })
      await qc.invalidateQueries({ queryKey: ['leave'] })
      toast('good', 'Leave approved. Sent to HR for final sign-off.')
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t approve leave.')),
  })

  const rejectM = useMutation({
    mutationFn: () => leaveApi.reject(rejecting!.id, rejectNote.trim()),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['team'] })
      await qc.invalidateQueries({ queryKey: ['leave'] })
      toast('good', 'Leave request rejected.')
      setRejecting(null)
      setRejectNote('')
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t reject leave.')),
  })

  const downloadDoc = async (r: LeaveRequest) => {
    try {
      await downloadFile(leaveApi.documentPath(r.id), r.document_name ?? 'document')
    } catch {
      toast('bad', 'Couldn’t download the attached document.')
    }
  }

  if (!items.length) {
    return (
      <Card className="p-8">
        <EmptyState icon={Inbox} title="No leave requests waiting">
          When people in your team apply for leave, their requests appear here for your review first.
        </EmptyState>
      </Card>
    )
  }

  return (
    <>
      <ul className="flex flex-col gap-4">
        {items.map((r) => (
          <li key={r.id} className="rounded-2xl border border-line bg-surface p-5 shadow-card">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="flex items-start gap-3.5 min-w-0 flex-1">
                  <Avatar name={r.employee.full_name} seed={r.employee.employee_id} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-ink">{r.employee.full_name}</span>
                      <span className="tabular text-[12.5px] text-ink-3">{r.employee.employee_id}</span>
                      <span className="inline-flex items-center gap-1.5 text-[13px] font-medium text-ink-2">
                        <TypeDot color={r.leave_type.color} />
                        {r.leave_type.name}
                      </span>
                      <StatusPill tone="attention">Waiting for you</StatusPill>
                    </div>

                    <p className="tabular mt-1 text-[14.5px] font-medium text-ink-2">
                      {when(r)} · {days(r.days)}
                    </p>

                    <p className="mt-2 text-[14px] text-ink bg-surface-2/60 rounded-xl px-3.5 py-2.5">
                      “{r.reason}”
                    </p>

                    <p className="mt-2 text-[12.5px] text-ink-3">
                      Applied {timeAgo(r.created_at)}
                    </p>

                    {r.document_name && (
                      <p className="mt-2 text-[13px]">
                        <button
                          type="button"
                          onClick={() => downloadDoc(r)}
                          className="inline-flex items-center gap-1.5 font-semibold text-brand hover:underline"
                        >
                          <Paperclip aria-hidden className="size-3.5" /> {r.document_name}
                        </button>
                      </p>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2 self-end sm:self-start">
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setRejecting(r)
                      setRejectNote('')
                    }}
                  >
                    Reject
                  </Button>
                  <Button
                    size="sm"
                    busy={approveM.isPending && approveM.variables === r.id}
                    onClick={() => approveM.mutate(r.id)}
                  >
                    Approve
                  </Button>
                </div>
              </div>
            </li>
          ))}
        </ul>

      {/* Reject Reason Dialog */}
      <Dialog
        open={!!rejecting}
        onClose={() => setRejecting(null)}
        title="Reject leave request?"
        description={rejecting ? `${rejecting.employee.full_name} will see this reason.` : undefined}
      >
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault()
            if (rejectNote.trim().length >= 3) rejectM.mutate()
          }}
        >
          <TextField
            label="Reason for rejection"
            value={rejectNote}
            onChange={(e) => setRejectNote(e.target.value)}
            placeholder="e.g. Critical release scheduled during this period"
            autoFocus
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRejecting(null)}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="danger"
              busy={rejectM.isPending}
              disabled={rejectNote.trim().length < 3}
            >
              Reject request
            </Button>
          </div>
        </form>
      </Dialog>
    </>
  )
}

/* ---------------- Timesheets Approvals ---------------- */

function TeamTimesheetsQueue({ items }: { items: Timesheet[] }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [rejecting, setRejecting] = useState<Timesheet | null>(null)
  const [rejectNote, setRejectNote] = useState('')

  const approveM = useMutation({
    mutationFn: (id: string) => tsApi.approve(id, null),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['team'] })
      await qc.invalidateQueries({ queryKey: ['timesheets'] })
      toast('good', 'Timesheet approved. Sent to HR for final sign-off.')
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t approve timesheet.')),
  })

  const rejectM = useMutation({
    mutationFn: () => tsApi.reject(rejecting!.id!, rejectNote.trim()),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['team'] })
      await qc.invalidateQueries({ queryKey: ['timesheets'] })
      toast('good', 'Timesheet sent back for changes.')
      setRejecting(null)
      setRejectNote('')
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t send back timesheet.')),
  })

  if (!items.length) {
    return (
      <Card className="p-8">
        <EmptyState icon={ClipboardList} title="No timesheets waiting">
          When people in your team submit their timesheets, they will appear here for your approval.
        </EmptyState>
      </Card>
    )
  }

  return (
    <>
      <ul className="flex flex-col gap-4">
        {items.map((t) => (
          <li key={t.id} className="rounded-2xl border border-line bg-surface p-5 shadow-card">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-start gap-3.5 min-w-0 flex-1">
                <Avatar name={t.employee.full_name} seed={t.employee.employee_id} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-ink">{t.employee.full_name}</span>
                    <span className="tabular text-[12.5px] text-ink-3">{t.employee.employee_id}</span>
                    <StatusPill tone="attention">Waiting for you</StatusPill>
                  </div>

                  <p className="tabular mt-1 text-[14.5px] font-semibold text-ink">
                    {dayName(t.work_date)} · {hm(t.total_minutes)} logged
                  </p>

                  <ul className="mt-2.5 flex flex-col gap-1.5">
                    {t.entries.map((e) => (
                      <li key={e.id} className="flex items-start gap-2 text-[13.5px] text-ink-2">
                        <span className="tabular font-semibold text-ink">{hm(e.minutes)}</span>
                        <span>
                          {e.project?.name ? <span className="font-medium text-ink">{e.project.name} · </span> : null}
                          {e.category.name}: {e.description}
                        </span>
                      </li>
                    ))}
                  </ul>

                  <p className="mt-2 text-[12.5px] text-ink-3">
                    Submitted {t.submitted_at ? timeAgo(t.submitted_at) : 'recently'}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2 self-end sm:self-start">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setRejecting(t)
                    setRejectNote('')
                  }}
                >
                  Send back
                </Button>
                <Button
                  size="sm"
                  busy={approveM.isPending && approveM.variables === t.id}
                  onClick={() => t.id && approveM.mutate(t.id)}
                >
                  Approve
                </Button>
              </div>
            </div>
          </li>
        ))}
      </ul>

      {/* Reject / Send Back Dialog */}
      <Dialog
        open={!!rejecting}
        onClose={() => setRejecting(null)}
        title="Send timesheet back?"
        description={rejecting ? `${rejecting.employee.full_name} will see your note and can edit.` : undefined}
      >
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault()
            if (rejectNote.trim().length >= 3) rejectM.mutate()
          }}
        >
          <TextField
            label="Note for employee"
            value={rejectNote}
            onChange={(e) => setRejectNote(e.target.value)}
            placeholder="e.g. Please update project hours for client call"
            autoFocus
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRejecting(null)}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="danger"
              busy={rejectM.isPending}
              disabled={rejectNote.trim().length < 3}
            >
              Send back
            </Button>
          </div>
        </form>
      </Dialog>
    </>
  )
}

/* ---------------- Attendance Approvals ---------------- */

function TeamAttendanceQueue({ items }: { items: AttendanceRequest[] }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [rejecting, setRejecting] = useState<AttendanceRequest | null>(null)
  const [viewing, setViewing] = useState<ViewedFile | null>(null)
  const [rejectNote, setRejectNote] = useState('')

  const approveM = useMutation({
    mutationFn: (id: string) => attApi.approve(id, null),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['team'] })
      await qc.invalidateQueries({ queryKey: ['attendance'] })
      toast('good', 'Attendance request approved.')
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t approve attendance request.')),
  })

  const rejectM = useMutation({
    mutationFn: () => attApi.reject(rejecting!.id, rejectNote.trim()),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['team'] })
      await qc.invalidateQueries({ queryKey: ['attendance'] })
      toast('good', 'Attendance request rejected.')
      setRejecting(null)
      setRejectNote('')
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t reject attendance request.')),
  })

  if (!items.length) {
    return (
      <Card className="p-8">
        <EmptyState icon={Clock} title="No attendance requests waiting">
          When people in your team submit attendance corrections or WFH requests, they will appear here.
        </EmptyState>
      </Card>
    )
  }

  return (
    <>
      <ul className="flex flex-col gap-4">
        {items.map((r) => (
          <li key={r.id} className="rounded-2xl border border-line bg-surface p-5 shadow-card">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="flex items-start gap-3.5 min-w-0 flex-1">
                <Avatar name={r.employee.full_name} seed={r.employee.employee_id} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-ink">{r.employee.full_name}</span>
                    <span className="tabular text-[12.5px] text-ink-3">{r.employee.employee_id}</span>
                    <Tag>{KIND[r.kind]}</Tag>
                    <StatusPill tone="attention">Waiting for you</StatusPill>
                  </div>

                  <p className="tabular mt-1 text-[14.5px] font-medium text-ink-2">
                    {requestWhen(r)}
                  </p>

                  <p className="mt-2 text-[14px] text-ink bg-surface-2/60 rounded-xl px-3.5 py-2.5">
                    “{r.reason}”
                  </p>

                  {r.document_name && (
                    <button
                      type="button"
                      onClick={() => setViewing({ title: r.document_name!, path: attApi.documentPath(r.id), filename: r.document_name! })}
                      className="mt-2 inline-flex items-center gap-1.5 text-[13px] font-semibold text-brand hover:underline"
                    >
                      <Paperclip aria-hidden className="size-3.5" /> {r.document_name}
                    </button>
                  )}

                  <p className="mt-2 text-[12.5px] text-ink-3">
                    Asked {timeAgo(r.created_at)}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2 self-end sm:self-start">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setRejecting(r)
                    setRejectNote('')
                  }}
                >
                  Reject
                </Button>
                <Button
                  size="sm"
                  busy={approveM.isPending && approveM.variables === r.id}
                  onClick={() => approveM.mutate(r.id)}
                >
                  Approve
                </Button>
              </div>
            </div>
          </li>
        ))}
      </ul>

      {/* Reject Dialog */}
      <FileViewer file={viewing} onClose={() => setViewing(null)} />
      <Dialog
        open={!!rejecting}
        onClose={() => setRejecting(null)}
        title="Reject attendance request?"
        description={rejecting ? `${rejecting.employee.full_name} will see your reason.` : undefined}
      >
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault()
            if (rejectNote.trim().length >= 3) rejectM.mutate()
          }}
        >
          <TextField
            label="Reason"
            value={rejectNote}
            onChange={(e) => setRejectNote(e.target.value)}
            placeholder="e.g. Check-in logs don't match the requested time"
            autoFocus
          />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRejecting(null)}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="danger"
              busy={rejectM.isPending}
              disabled={rejectNote.trim().length < 3}
            >
              Reject
            </Button>
          </div>
        </form>
      </Dialog>
    </>
  )
}
