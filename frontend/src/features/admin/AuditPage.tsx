import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'

import * as adminApi from '@/api/admin'
import { ApiError } from '@/api/client'
import type { AuditEntry } from '@/api/types'
import { Badge, Banner, Button, PageHeader, Spinner } from '@/components/ui'
import { ROLE_LABELS } from '@/features/shell/nav'
import { actionLabel, formatDateTime } from '@/lib/format'

const PAGE_SIZE = 50

const ACTION_FILTERS = [
  { value: '', label: 'All events' },
  { value: 'auth.login', label: 'Sign-ins' },
  { value: 'auth.password', label: 'Passwords' },
  { value: 'auth.account', label: 'Lockouts' },
  { value: 'user.', label: 'User changes' },
]

function tone(action: string): 'bad' | 'attention' | 'neutral' | 'brand' {
  if (action.includes('failed') || action.includes('reuse') || action.includes('deactivated')) return 'bad'
  if (action.includes('locked') || action.includes('blocked')) return 'attention'
  if (action.startsWith('user.')) return 'brand'
  return 'neutral'
}

function describe(e: AuditEntry): string {
  const d = e.details as Record<string, unknown>
  const parts: string[] = []
  if (typeof d.employee_id === 'string') parts.push(d.employee_id)
  const names = (codes: unknown[]) => codes.map((c) => ROLE_LABELS[String(c)] ?? String(c)).join(', ')
  if (Array.isArray(d.roles)) parts.push(`roles: ${names(d.roles)}`)
  if (Array.isArray(d.before) && Array.isArray(d.after)) parts.push(`${names(d.before)} to ${names(d.after)}`)
  if (typeof d.reason === 'string') parts.push(d.reason.replaceAll('_', ' '))
  if (d.first_login === true) parts.push('first sign-in')
  return parts.join('; ')
}

export function AuditPage() {
  const [action, setAction] = useState('')
  const [actor, setActor] = useState('')
  const [actorInput, setActorInput] = useState('')
  const [page, setPage] = useState(1)

  const audit = useQuery({
    queryKey: ['audit', { action, actor, page }],
    queryFn: () => adminApi.listAudit({ action, actor, page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })
  const totalPages = audit.data ? Math.max(1, Math.ceil(audit.data.total / PAGE_SIZE)) : 1

  return (
    <>
      <PageHeader title="Audit log" description="Sign-ins, password events and account changes, newest first. Entries can’t be edited or deleted." />

      <form
        className="mb-4 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault()
          setPage(1)
          setActor(actorInput)
        }}
      >
        <select aria-label="Event type" value={action} onChange={(e) => { setAction(e.target.value); setPage(1) }}
          className="h-10 rounded-md border border-line-strong bg-surface px-3">
          {ACTION_FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
        </select>
        <label className="sr-only" htmlFor="actor">Done by (Employee ID)</label>
        <input id="actor" value={actorInput} onChange={(e) => setActorInput(e.target.value)} placeholder="Done by, e.g. YIS0001"
          className="tabular h-10 w-52 rounded-md border border-line-strong bg-surface px-3 uppercase placeholder:normal-case" />
        <Button type="submit" variant="secondary">Filter</Button>
      </form>

      {audit.isPending ? (
        <Spinner label="Loading the audit log" />
      ) : audit.isError ? (
        <Banner kind="bad" title="Couldn’t load the audit log">{audit.error instanceof ApiError ? audit.error.message : 'Try again.'}</Banner>
      ) : audit.data.items.length === 0 ? (
        <div className="rounded-lg border border-dashed border-line-strong bg-surface p-8 text-center">
          <p className="font-medium">No events match</p>
          <p className="mt-1 text-muted">Try another event type, or clear the Employee ID.</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full min-w-[760px] text-left text-[14.5px]">
            <thead className="border-b border-line bg-sunk text-sm whitespace-nowrap text-muted">
              <tr>
                <th scope="col" className="px-4 py-2.5 font-medium">When (IST)</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Event</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Done by</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Details</th>
                <th scope="col" className="px-4 py-2.5 font-medium">IP address</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {audit.data.items.map((e) => (
                <tr key={e.id}>
                  <td className="tabular px-4 py-2.5 text-sm whitespace-nowrap text-muted">{formatDateTime(e.occurred_at)}</td>
                  <td className="px-4 py-2.5"><Badge tone={tone(e.action)}>{actionLabel(e.action)}</Badge></td>
                  <td className="px-4 py-2.5">
                    {e.actor_employee_id ? (
                      <>
                        <span className="tabular font-medium">{e.actor_employee_id}</span>
                        <span className="text-muted"> {e.actor_name}</span>
                      </>
                    ) : (
                      <span className="text-muted">System or unknown</span>
                    )}
                  </td>
                  <td className="px-4 py-2.5 text-sm">{describe(e) || <span className="text-muted">—</span>}</td>
                  <td className="tabular px-4 py-2.5 text-sm text-muted">{e.ip ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {audit.data && audit.data.total > PAGE_SIZE && (
        <nav aria-label="Pages" className="mt-4 flex items-center justify-between text-sm text-muted">
          <span>Page {page} of {totalPages}</span>
          <span className="flex gap-2">
            <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
            <Button size="sm" variant="secondary" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</Button>
          </span>
        </nav>
      )}
    </>
  )
}
