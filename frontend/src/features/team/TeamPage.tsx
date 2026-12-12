import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Mail,
  Phone,
  Plus,
  Search,
  UserMinus,
  UserPlus,
  Users,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import * as teamApi from '@/api/team'
import { ApiError } from '@/api/client'
import type { AbscondingFlag, TeamCandidate, TeamMember } from '@/api/types'
import {
  Avatar,
  Banner,
  Button,
  Card,
  Dialog,
  EmptyState,
  PageHeader,
  Skeleton,
  StatusPill,
  TextField,
} from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { cx } from '@/lib/cx'
import { formatDate, EXIT_STATUS, EXIT_TYPES } from '@/lib/labels'

function errText(e: unknown, fallback = 'That didn’t work.') {
  if (e instanceof ApiError) return e.message
  return fallback
}

export function TeamPage() {
  const { can } = useAuth()
  const canManage = can('team.manage')
  const canApprove = can('team.approve')
  const qc = useQueryClient()
  const toast = useToast()

  const summary = useQuery({ queryKey: ['team', 'summary'], queryFn: teamApi.getTeamSummary })
  const members = useQuery({ queryKey: ['team', 'members'], queryFn: teamApi.listTeamMembers })
  const exits = useQuery({ queryKey: ['team', 'exits'], queryFn: teamApi.listTeamExits })
  const absconding = useQuery({ queryKey: ['team', 'absconding'], queryFn: teamApi.listAbscondingFlags })

  const [addOpen, setAddOpen] = useState(false)
  const [removing, setRemoving] = useState<TeamMember | null>(null)
  const [reporting, setReporting] = useState<AbscondingFlag | null>(null)
  const [reportNote, setReportNote] = useState('')

  const reportM = useMutation({
    mutationFn: () => teamApi.reportAbsconding(reporting!.employee_id, reportNote.trim()),
    onSuccess: async () => {
      toast('good', `Reported ${reporting?.full_name} to HR for absconding.`)
      setReporting(null)
      setReportNote('')
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t report.')),
  })

  const removeM = useMutation({
    mutationFn: (id: string) => teamApi.removeTeamMember(id),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ['team'] })
      toast('good', `Removed ${removing?.full_name} from your team.`)
      setRemoving(null)
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t remove team member.')),
  })

  const s = summary.data

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="My team"
        description="Your direct reports and their presence today."
        actions={
          canManage && (
            <Button onClick={() => setAddOpen(true)}>
              <UserPlus aria-hidden className="size-[18px]" /> Add to team
            </Button>
          )
        }
      />

      {/* Summary Cards */}
      {(absconding.data?.length ?? 0) > 0 && (
        <Banner kind="bad" title="Absent 7+ working days without informing">
          <div className="mt-1 flex flex-col gap-2">
            {absconding.data!.map((f) => (
              <div key={f.employee_id} className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  <strong>{f.full_name}</strong> ({f.employee_code}) — {f.absent_working_days} working days absent{f.in_notice ? ' (during notice)' : ''}
                </span>
                <Button size="sm" variant="danger" onClick={() => setReporting(f)}>Report to HR</Button>
              </div>
            ))}
          </div>
        </Banner>
      )}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">Team members</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold">{s?.team_count ?? 0}</p>
          )}
        </div>
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">Present today</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold text-good">{s?.present_today ?? 0}</p>
          )}
        </div>
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">On leave today</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <p className="tabular mt-1 text-[26px] leading-tight font-bold text-brand">{s?.on_leave_today ?? 0}</p>
          )}
        </div>
        <div className="rounded-xl bg-surface px-4 py-3.5 shadow-card">
          <p className="text-[13px] font-medium text-ink-2">Approvals waiting</p>
          {summary.isPending ? (
            <Skeleton className="mt-2 h-7 w-12" />
          ) : (
            <div className="mt-1 flex items-baseline justify-between">
              <p
                className={cx(
                  'tabular text-[26px] leading-tight font-bold',
                  (s?.pending_approvals ?? 0) > 0 ? 'text-attention' : 'text-ink-3',
                )}
              >
                {s?.pending_approvals ?? 0}
              </p>
              {canApprove && (s?.pending_approvals ?? 0) > 0 && (
                <Link to="/team/approvals" className="text-[13px] font-semibold text-brand hover:underline">
                  Review
                </Link>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Upcoming Joiners and Leavers Notice */}
      {s && (s.upcoming_joiners.length > 0 || s.upcoming_leavers.length > 0) && (
        <Card className="p-4 bg-surface-2/60">
          <h3 className="mb-2 text-[14px] font-bold text-ink">Upcoming in the next 30 days</h3>
          <div className="flex flex-col gap-2 text-[13.5px]">
            {s.upcoming_joiners.map((j) => (
              <p key={j.id} className="flex items-center gap-2 text-ink-2">
                <span className="inline-block size-2 rounded-full bg-good" />
                <span className="font-semibold text-ink">{j.full_name}</span> ({j.employee_code}) joins on{' '}
                <span className="font-medium text-ink">{formatDate(j.date)}</span>
                {j.designation && <span className="text-ink-3"> · {j.designation}</span>}
              </p>
            ))}
            {s.upcoming_leavers.map((l) => (
              <p key={l.id} className="flex items-center gap-2 text-ink-2">
                <span className="inline-block size-2 rounded-full bg-attention" />
                <span className="font-semibold text-ink">{l.full_name}</span> ({l.employee_code}) last working day{' '}
                <span className="font-medium text-ink">{formatDate(l.date)}</span>
              </p>
            ))}
          </div>
        </Card>
      )}

      {/* Team Members List */}
      <Card>
        <div className="border-b border-line px-5 py-4">
          <h2 className="text-[16px] font-bold">Direct reports</h2>
        </div>

        {members.isPending ? (
          <div className="divide-y divide-line">
            {[0, 1, 2].map((i) => (
              <div key={i} className="flex items-center gap-4 px-5 py-4">
                <Skeleton className="size-10 rounded-full" />
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-4 w-40" />
                  <Skeleton className="h-3 w-24" />
                </div>
              </div>
            ))}
          </div>
        ) : members.isError ? (
          <div className="p-5">
            <Banner kind="bad">{errText(members.error, 'Couldn’t load team members.')}</Banner>
          </div>
        ) : !members.data?.length ? (
          <EmptyState
            icon={Users}
            title="No direct reports yet"
            action={
              canManage ? (
                <Button onClick={() => setAddOpen(true)}>
                  <UserPlus aria-hidden className="size-4" /> Add someone to your team
                </Button>
              ) : undefined
            }
          >
            {canManage
              ? 'Add members to your team to view their attendance, leave and review their requests.'
              : 'HR will assign people to your team.'}
          </EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[700px] text-left text-[14px]">
              <thead>
                <tr className="border-b border-line text-[12.5px] font-semibold text-ink-3">
                  <th scope="col" className="px-5 pt-4 pb-2.5 font-semibold">Person</th>
                  <th scope="col" className="px-3 pt-4 pb-2.5 font-semibold">Department & Role</th>
                  <th scope="col" className="px-3 pt-4 pb-2.5 font-semibold">Joined</th>
                  <th scope="col" className="px-3 pt-4 pb-2.5 font-semibold">Today's Status</th>
                  <th scope="col" className="px-3 pt-4 pb-2.5 font-semibold">Contact</th>
                  {canManage && <th scope="col" className="px-5 pt-4 pb-2.5 text-right font-semibold">Actions</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {members.data.map((m) => (
                  <tr key={m.id} className="hover:bg-surface-2/50 transition-colors">
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <Avatar name={m.full_name} seed={m.employee_code} />
                        <div>
                          <p className="font-semibold text-ink">{m.full_name}</p>
                          <p className="tabular text-[12.5px] text-ink-3">{m.employee_code}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-3.5">
                      <p className="font-medium">{m.designation?.name ?? '—'}</p>
                      <p className="text-[12.5px] text-ink-3">{m.department?.name ?? '—'}</p>
                    </td>
                    <td className="px-3 py-3.5 whitespace-nowrap text-ink-2">
                      {m.date_of_joining ? formatDate(m.date_of_joining) : '—'}
                    </td>
                    <td className="px-3 py-3.5">
                      {m.attendance_today === 'present' ? (
                        <StatusPill tone="good">Present</StatusPill>
                      ) : m.attendance_today === 'late' ? (
                        <StatusPill tone="attention">Late</StatusPill>
                      ) : m.attendance_today === 'half_day' ? (
                        <StatusPill tone="attention">Half day</StatusPill>
                      ) : m.attendance_today === 'on_leave' ? (
                        <StatusPill tone="brand">{m.leave_today ? `On leave (${m.leave_today})` : 'On leave'}</StatusPill>
                      ) : m.attendance_today === 'remote' ? (
                        <StatusPill tone="brand">Remote</StatusPill>
                      ) : (
                        <StatusPill tone="neutral">Not checked in</StatusPill>
                      )}
                    </td>
                    <td className="px-3 py-3.5 text-[13px] text-ink-2">
                      <p className="flex items-center gap-1.5">
                        <Mail aria-hidden className="size-3.5 text-ink-3" />
                        {m.work_email ?? m.personal_email}
                      </p>
                      {m.mobile && (
                        <p className="tabular mt-0.5 flex items-center gap-1.5 text-ink-3">
                          <Phone aria-hidden className="size-3.5" />
                          {m.mobile}
                        </p>
                      )}
                    </td>
                    {canManage && (
                      <td className="px-5 py-3.5 text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setRemoving(m)}
                          className="text-bad hover:bg-bad-soft"
                          title={`Remove ${m.full_name} from team`}
                        >
                          <UserMinus aria-hidden className="size-4" /> Remove
                        </Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {(exits.data?.length ?? 0) > 0 && (
        <Card className="overflow-hidden">
          <div className="border-b border-line px-5 py-4">
            <h2 className="text-[16px] font-bold">Team exits &amp; resignations</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[14.5px]">
              <thead className="border-b border-line bg-surface-2/60 text-[12.5px] font-semibold text-ink-3">
                <tr>
                  <th className="px-5 py-3">Employee</th>
                  <th className="px-3 py-3">Type</th>
                  <th className="px-3 py-3">Status</th>
                  <th className="px-3 py-3">Last working day</th>
                  <th className="px-5 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {exits.data!.map((ex) => {
                  const st = EXIT_STATUS[ex.status]
                  const day = ex.last_working_day ?? ex.requested_last_day
                  return (
                    <tr key={ex.id} className="hover:bg-surface-2/50 transition-colors">
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <Avatar name={ex.employee.full_name} seed={ex.employee.employee_id} />
                          <div>
                            <p className="font-semibold text-ink">{ex.employee.full_name}</p>
                            <p className="tabular text-[12.5px] text-ink-3">{ex.employee.employee_id}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-3 py-3.5 font-medium">{EXIT_TYPES[ex.exit_type]}</td>
                      <td className="px-3 py-3.5"><StatusPill tone={st.tone}>{st.label}</StatusPill></td>
                      <td className="px-3 py-3.5 text-ink-2">{day ? formatDate(day) : '—'}</td>
                      <td className="px-5 py-3.5 text-right">
                        <Link to={`/team/exits/${ex.id}`}>
                          <Button variant="secondary" size="sm">View</Button>
                        </Link>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Remove Confirmation Dialog */}
      <Dialog
        open={!!removing}
        onClose={() => setRemoving(null)}
        title={`Remove ${removing?.full_name} from team?`}
        description="They will no longer report to you. Leave and timesheet requests will go directly to HR until a new manager is assigned."
      >
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={() => setRemoving(null)}>
            Cancel
          </Button>
          <Button
            variant="danger"
            busy={removeM.isPending}
            onClick={() => removing && removeM.mutate(removing.id)}
          >
            Remove from team
          </Button>
        </div>
      </Dialog>

      {/* Add Team Member Dialog */}
      {addOpen && <AddMemberModal onClose={() => setAddOpen(false)} />}

      <Dialog
        open={!!reporting}
        onClose={() => { setReporting(null); setReportNote('') }}
        title={`Report ${reporting?.full_name} to HR?`}
        description="HR will be notified to start an Absconding exit."
      >
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (reportNote.trim().length >= 3) reportM.mutate() }}>
          <TextField label="Note for HR" value={reportNote} onChange={(e) => setReportNote(e.target.value)} autoFocus required placeholder="e.g. No response to calls or emails since last week" />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => { setReporting(null); setReportNote('') }}>Cancel</Button>
            <Button type="submit" variant="danger" busy={reportM.isPending} disabled={reportNote.trim().length < 3}>Report to HR</Button>
          </div>
        </form>
      </Dialog>
    </div>
  )
}

function AddMemberModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [search, setSearch] = useState('')
  const candidates = useQuery({
    queryKey: ['team', 'candidates'],
    queryFn: teamApi.listTeamCandidates,
  })

  const addM = useMutation({
    mutationFn: (c: TeamCandidate) => teamApi.addTeamMember(c.id),
    onSuccess: async (_, c) => {
      await qc.invalidateQueries({ queryKey: ['team'] })
      toast('good', `Added ${c.full_name} to your team.`)
      onClose()
    },
    onError: (e) => toast('bad', errText(e, 'Couldn’t add team member.')),
  })

  const filtered = (candidates.data ?? []).filter((c) => {
    if (!search.trim()) return true
    const s = search.toLowerCase()
    return (
      c.full_name.toLowerCase().includes(s) ||
      c.employee_code.toLowerCase().includes(s) ||
      (c.department && c.department.toLowerCase().includes(s)) ||
      (c.designation && c.designation.toLowerCase().includes(s))
    )
  })

  return (
    <Dialog open onClose={onClose} title="Add to your team" description="Select an active employee to add as your direct report.">
      <div className="flex flex-col gap-4">
        <div className="relative">
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, ID or department"
            autoFocus
            className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15"
          />
        </div>

        {candidates.isPending ? (
          <div className="space-y-2 py-4">
            <Skeleton className="h-12 rounded-xl" />
            <Skeleton className="h-12 rounded-xl" />
          </div>
        ) : candidates.isError ? (
          <Banner kind="bad">{errText(candidates.error, 'Couldn’t load candidates.')}</Banner>
        ) : filtered.length === 0 ? (
          <p className="py-6 text-center text-[14px] text-ink-3">
            {search ? 'No employees match your search.' : 'No available employees to add.'}
          </p>
        ) : (
          <ul className="max-h-72 overflow-y-auto divide-y divide-line rounded-xl border border-line">
            {filtered.map((c) => (
              <li key={c.id} className="flex items-center justify-between gap-3 p-3 hover:bg-surface-2/60">
                <div className="flex items-center gap-2.5 min-w-0">
                  <Avatar name={c.full_name} seed={c.employee_code} size={36} />
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-[14px] text-ink">{c.full_name}</p>
                    <p className="truncate text-[12px] text-ink-3">
                      {c.employee_code} {c.designation && `· ${c.designation}`} {c.department && `· ${c.department}`}
                    </p>
                  </div>
                </div>
                <Button
                  size="sm"
                  busy={addM.isPending && addM.variables?.id === c.id}
                  onClick={() => addM.mutate(c)}
                >
                  <Plus aria-hidden className="size-3.5" /> Add
                </Button>
              </li>
            ))}
          </ul>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
