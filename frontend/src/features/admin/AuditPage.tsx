import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ScrollText, Search } from 'lucide-react'

import * as adminApi from '@/api/admin'
import { ApiError } from '@/api/client'
import type { AuditEntry } from '@/api/types'
import { Avatar, Banner, Button, Card, EmptyState, PageHeader, Skeleton } from '@/components/ui'
import { ROLE_LABELS } from '@/features/shell/nav'
import { actionLabel, dayLabel, formatDateTime, timeOfDay } from '@/lib/format'
import { cx } from '@/lib/cx'
import { eventIcon } from './auditMeta'

const PAGE_SIZE = 50
/** Each area filters by the start of the action name. */
const AREAS: { value: string; label: string }[] = [
  { value: '', label: 'Everything' },
  { value: 'auth.login', label: 'Sign-ins' },
  { value: 'auth.password', label: 'Passwords' },
  { value: 'auth.account', label: 'Lockouts' },
  { value: 'user.', label: 'Users' },
  { value: 'role.', label: 'Roles' },
  { value: 'employee.', label: 'Employee records' },
  { value: 'org.', label: 'Organisation' },
  { value: 'onboarding.', label: 'Onboarding' },
  { value: 'offboarding.', label: 'Offboarding' },
  { value: 'attendance.', label: 'Attendance' },
  { value: 'leave.', label: 'Leave' },
  { value: 'timesheet.', label: 'Timesheets' },
  { value: 'payroll.', label: 'Payroll' },
  { value: 'training.', label: 'Training' },
  { value: 'settings.', label: 'Settings' },
]

function describe(e: AuditEntry): string {
  const d = (e.details ?? {}) as Record<string, unknown>
  const names = (codes: unknown[]) => codes.map((c) => ROLE_LABELS[String(c)] ?? String(c)).join(', ')
  const parts: string[] = []
  if (typeof d.employee_id === 'string') parts.push(d.employee_id)
  for (const k of ['title', 'name', 'step', 'month', 'date', 'cidr', 'file']) if (typeof d[k] === 'string') parts.push(d[k] as string)
  if (Array.isArray(d.roles)) parts.push(names(d.roles))
  // Role changes on a user list role codes; role edits list permissions, which are summarised, never printed.
  if (e.action === 'user.roles.changed' && Array.isArray(d.before) && Array.isArray(d.after)) parts.push(`${names(d.before)} to ${names(d.after)}`)
  if (e.action === 'role.updated' && Array.isArray(d.after)) parts.push(`${d.after.length} permissions`)
  if (typeof d.reason === 'string') parts.push(d.reason.replaceAll('_', ' '))
  if (d.first_login === true) parts.push('first sign-in')
  if (typeof d.minutes === 'number') parts.push(`${Math.floor(d.minutes / 60)}h ${d.minutes % 60}m`)
  return [...new Set(parts)].join(', ')
}

export function AuditPage() {
  const [filter, setFilter] = useState('')
  const [actor, setActor] = useState('')
  const [actorInput, setActorInput] = useState('')
  const [page, setPage] = useState(1)

  const audit = useQuery({
    queryKey: ['audit', { filter, actor, page }],
    queryFn: () => adminApi.listAudit({ action: filter, actor, page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })
  const totalPages = audit.data ? Math.max(1, Math.ceil(audit.data.total / PAGE_SIZE)) : 1

  const groups: { day: string; items: AuditEntry[] }[] = []
  for (const e of audit.data?.items ?? []) {
    const day = dayLabel(e.occurred_at)
    if (groups.at(-1)?.day !== day) groups.push({ day, items: [] })
    groups.at(-1)!.items.push(e)
  }

  return (
    <>
      <PageHeader title="Audit log" description="Everything done in YUVA HRMS, newest first: sign-ins, account changes and the work in every module. Entries can’t be edited or deleted. Times are in IST." />

      <Card>
        <div className="flex flex-col gap-3 border-b border-line p-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-2">
            <label htmlFor="area" className="text-[13.5px] font-semibold text-ink-2">Area</label>
            <select id="area" value={filter} onChange={(e) => { setFilter(e.target.value); setPage(1) }}
              className="h-10 rounded-[10px] border border-line-2 bg-surface px-3 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
              {AREAS.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
            </select>
          </div>
          <form className="relative lg:w-64" onSubmit={(e) => { e.preventDefault(); setPage(1); setActor(actorInput) }}>
            <label className="sr-only" htmlFor="actor">Done by (Employee ID)</label>
            <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
            <input
              id="actor"
              value={actorInput}
              onChange={(e) => setActorInput(e.target.value)}
              onBlur={() => { if (actorInput !== actor) { setPage(1); setActor(actorInput) } }}
              placeholder="Done by, e.g. YIS0001"
              className="tabular h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] uppercase outline-none placeholder:normal-case focus:border-brand focus:ring-4 focus:ring-brand/15"
            />
          </form>
        </div>

        {audit.isPending ? (
          <div className="flex flex-col gap-4 p-5">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : audit.isError ? (
          <div className="p-5">
            <Banner kind="bad" title="Couldn’t load the audit log">{audit.error instanceof ApiError ? audit.error.message : 'Try again.'}</Banner>
          </div>
        ) : groups.length === 0 ? (
          <EmptyState icon={ScrollText} title="No events match">Try another event type, or clear the Employee ID.</EmptyState>
        ) : (
          <div className="px-5 pb-2">
            {groups.map((g) => (
              <section key={g.day} aria-label={g.day}>
                <h2 className="sticky top-16 z-10 -mx-5 bg-surface/95 px-5 pt-4 pb-2 text-[13px] font-bold text-ink-3 backdrop-blur">{g.day}</h2>
                <ol className="relative ml-4 border-l border-line">
                  {g.items.map((e) => {
                    const { icon: Icon, tone } = eventIcon(e.action)
                    const detail = describe(e)
                    return (
                      <li key={e.id} className="relative flex gap-4 py-3 pl-7">
                        <span className={cx('absolute top-3 -left-4 flex size-8 items-center justify-center rounded-full ring-4 ring-surface', tone)}>
                          <Icon aria-hidden className="size-4" />
                        </span>
                        <div className="min-w-0 flex-1">
                          <p className="text-[14.5px]">
                            <span className="font-semibold">{actionLabel(e.action)}</span>
                            {detail && <span className="text-ink-2">: {detail}</span>}
                          </p>
                          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-ink-3">
                            {e.actor_employee_id ? (
                              <span className="flex items-center gap-1.5">
                                <Avatar name={e.actor_name ?? e.actor_employee_id} seed={e.actor_employee_id} size={20} />
                                <span className="font-medium text-ink-2">{e.actor_name}</span>
                                <span className="tabular">{e.actor_employee_id}</span>
                              </span>
                            ) : (
                              <span>System or unknown user</span>
                            )}
                            {e.ip && <span className="tabular">IP {e.ip}</span>}
                          </div>
                        </div>
                        <time dateTime={e.occurred_at} title={formatDateTime(e.occurred_at)} className="tabular shrink-0 pt-0.5 text-[13px] text-ink-3">
                          {timeOfDay(e.occurred_at)}
                        </time>
                      </li>
                    )
                  })}
                </ol>
              </section>
            ))}
          </div>
        )}

        {audit.data && audit.data.total > PAGE_SIZE && (
          <div className="flex items-center justify-between border-t border-line px-5 py-3 text-[13.5px] text-ink-3">
            <span>Page {page} of {totalPages}</span>
            <span className="flex gap-2">
              <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Newer</Button>
              <Button size="sm" variant="secondary" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Older</Button>
            </span>
          </div>
        )}
      </Card>
    </>
  )
}
