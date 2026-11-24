import { useEffect, useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Mail, MoreHorizontal, Search, ShieldCheck, Unlock, UserCheck, UserMinus, UserPlus, Users } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { z } from 'zod'

import * as adminApi from '@/api/admin'
import { ApiError } from '@/api/client'
import type { Role, UserRow } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, Drawer, EmptyState, Menu, PageHeader, Segmented, Select, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { ROLE_LABELS } from '@/features/shell/nav'
import { applyServerErrors, formatMobileInput } from '@/lib/forms'
import { formatRelativeHours, timeAgo } from '@/lib/format'
import { cx } from '@/lib/cx'

const PAGE_SIZE = 20
type StatusFilter = '' | 'active' | 'pending' | 'locked' | 'inactive'

function Status({ user }: { user: UserRow }) {
  if (!user.is_active) return <StatusPill tone="neutral">Deactivated</StatusPill>
  if (user.is_locked) return <StatusPill tone="bad">Locked</StatusPill>
  if (user.must_change_password) {
    return (
      <div className="flex flex-col items-start gap-1">
        <StatusPill tone="attention">{user.last_invite_status === 'failed' ? 'Invite email failed' : 'Invite sent'}</StatusPill>
        {user.temp_password_expires_at && (
          <span className="text-[12.5px] text-ink-3">Temporary password {formatRelativeHours(user.temp_password_expires_at)}</span>
        )}
      </div>
    )
  }
  return <StatusPill tone="good">Active</StatusPill>
}

function TableSkeleton() {
  return (
    <div className="divide-y divide-line">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="flex items-center gap-4 px-5 py-4">
          <Skeleton className="size-9 rounded-full" />
          <div className="flex-1 space-y-2"><Skeleton className="h-3.5 w-40" /><Skeleton className="h-3 w-56" /></div>
          <Skeleton className="h-6 w-20 rounded-full" />
        </div>
      ))}
    </div>
  )
}

export function UsersPage() {
  const { can, me } = useAuth()
  const toast = useToast()
  const canWrite = can('users.write')
  const [params, setParams] = useSearchParams()
  const status = (params.get('status') ?? '') as StatusFilter
  // ?q= opens the list already searched, e.g. from the access review on Home (18 Nov 2026).
  const [q, setQ] = useState(params.get('q') ?? '')
  const [search, setSearch] = useState(params.get('q') ?? '')
  const [role, setRole] = useState('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(params.get('new') === '1' && canWrite)
  const [editing, setEditing] = useState<UserRow | null>(null)
  const [confirm, setConfirm] = useState<{ user: UserRow; action: keyof typeof CONFIRM_COPY } | null>(null)

  useEffect(() => {
    if (params.get('new') === '1') {
      const next = new URLSearchParams(params)
      next.delete('new')
      setParams(next, { replace: true })
    }
  }, [params, setParams])

  const setStatus = (value: StatusFilter) => {
    const next = new URLSearchParams(params)
    if (value) next.set('status', value)
    else next.delete('status')
    setParams(next, { replace: true })
    setPage(1)
  }

  const roles = useQuery({ queryKey: ['roles'], queryFn: adminApi.listRoles, enabled: can('roles.read') })
  const summary = useQuery({ queryKey: ['summary'], queryFn: adminApi.getSummary })
  const users = useQuery({
    queryKey: ['users', { search, role, status, page }],
    queryFn: () => adminApi.listUsers({ q: search, role, status, page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })
  const s = summary.data
  const totalPages = users.data ? Math.max(1, Math.ceil(users.data.total / PAGE_SIZE)) : 1

  return (
    <>
      <PageHeader
        title="Users"
        description="Everyone who can sign in to YUVA HRMS, and what their role lets them do."
        actions={canWrite && (
          <Button onClick={() => setCreating(true)}>
            <UserPlus aria-hidden className="size-[18px]" /> Add user
          </Button>
        )}
      />

      <Card>
        <div className="flex flex-col gap-3 border-b border-line p-4 lg:flex-row lg:items-center lg:justify-between">
          <Segmented<StatusFilter>
            label="Filter by status"
            value={status}
            onChange={setStatus}
            options={[
              { value: '', label: 'All', count: s?.total_users },
              { value: 'active', label: 'Active', count: s?.active_users },
              { value: 'pending', label: 'Invited', count: s?.pending_invites },
              { value: 'locked', label: 'Locked', count: s?.locked_accounts },
              { value: 'inactive', label: 'Deactivated', count: s?.deactivated_users },
            ]}
          />
          <form
            role="search"
            className="flex gap-2"
            onSubmit={(e) => { e.preventDefault(); setPage(1); setSearch(q) }}
          >
            <div className="relative min-w-0 flex-1 lg:w-72">
              <label htmlFor="user-search" className="sr-only">Search users</label>
              <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
              <input
                id="user-search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                onBlur={() => { if (q !== search) { setPage(1); setSearch(q) } }}
                placeholder="Name, Employee ID or email"
                className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15"
              />
            </div>
            <Select label="Role" value={role} onChange={(e) => { setRole(e.target.value); setPage(1) }} className="w-40">
              <option value="">All roles</option>
              {roles.data?.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}
            </Select>
          </form>
        </div>

        {users.isPending ? (
          <TableSkeleton />
        ) : users.isError ? (
          <div className="p-5">
            <Banner kind="bad" title="Couldn’t load users">
              {users.error instanceof ApiError ? users.error.message : 'Try again.'}{' '}
              <button className="font-semibold underline" onClick={() => users.refetch()}>Retry</button>
            </Banner>
          </div>
        ) : users.data.items.length === 0 ? (
          <EmptyState icon={Users} title="No one matches" action={(search || role || status) && (
            <Button variant="secondary" onClick={() => { setQ(''); setSearch(''); setRole(''); setStatus('') }}>Clear filters</Button>
          )}>
            {search || role || status ? 'Try a different search or filter.' : 'Add the first user to get started.'}
          </EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[14.5px] md:min-w-[820px]">
              <thead>
                <tr className="text-[12.5px] font-semibold text-ink-3">
                  <th scope="col" className="px-5 pt-4 pb-2 font-semibold">Person</th>
                  <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">Employee ID</th>
                  <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">Role</th>
                  <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">Status</th>
                  <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold lg:table-cell">Last signed in</th>
                  <th scope="col" className="w-14 px-3 pt-4 pb-2"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {users.data.items.map((u) => {
                  const isSelf = u.id === me?.user_id
                  return (
                    <tr key={u.id} className={cx('border-t border-line transition-colors hover:bg-surface-2/60', !u.is_active && 'opacity-60')}>
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-3">
                          <Avatar name={u.full_name} seed={u.employee_id} />
                          <div className="min-w-0">
                            <p className="truncate font-semibold">
                              {u.full_name}
                              {isSelf && <span className="ml-1.5 text-[12.5px] font-medium text-ink-3">You</span>}
                            </p>
                            <p className="truncate text-[13px] text-ink-3">{u.personal_email}</p>
                            <div className="mt-1.5 flex flex-wrap items-center gap-2 md:hidden">
                              <span className="tabular text-[13px] font-semibold text-ink-2">{u.employee_id}</span>
                              <Status user={u} />
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="tabular hidden px-3 py-3.5 font-semibold tracking-[0.03em] text-ink-2 md:table-cell">{u.employee_id}</td>
                      <td className="hidden px-3 py-3.5 md:table-cell">
                        <div className="flex flex-wrap gap-1">{u.roles.map((r) => <Tag key={r}>{roles.data?.find((x) => x.code === r)?.name ?? ROLE_LABELS[r] ?? r}</Tag>)}</div>
                      </td>
                      <td className="hidden px-3 py-3.5 md:table-cell"><Status user={u} /></td>
                      <td className="hidden px-3 py-3.5 text-[13.5px] whitespace-nowrap text-ink-2 lg:table-cell">{timeAgo(u.last_login_at)}</td>
                      <td className="px-3 py-3.5 text-right">
                        {canWrite && !isSelf && (
                          <Menu
                            label={`Actions for ${u.full_name}`}
                            items={[
                              { label: 'Change roles', icon: ShieldCheck, onSelect: () => setEditing(u), hidden: !u.is_active },
                              { label: 'Send a new invite', icon: Mail, onSelect: () => setConfirm({ user: u, action: 'resend' }), hidden: !(u.is_active && u.must_change_password) },
                              { label: 'Unlock account', icon: Unlock, onSelect: () => setConfirm({ user: u, action: 'unlock' }), hidden: !u.is_locked },
                              { label: 'Reactivate', icon: UserCheck, onSelect: () => setConfirm({ user: u, action: 'activate' }), hidden: u.is_active },
                              { label: 'Deactivate', icon: UserMinus, onSelect: () => setConfirm({ user: u, action: 'deactivate' }), hidden: !u.is_active, tone: 'danger' },
                            ]}
                            trigger={(props) => (
                              <Button {...props} variant="ghost" size="icon">
                                <MoreHorizontal aria-hidden className="size-[18px]" />
                              </Button>
                            )}
                          />
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        {users.data && users.data.total > 0 && (
          <div className="flex items-center justify-between border-t border-line px-5 py-3 text-[13.5px] text-ink-3">
            <span className="tabular">
              {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, users.data.total)} of {users.data.total}
            </span>
            {users.data.total > PAGE_SIZE && (
              <span className="flex gap-2">
                <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
                <Button size="sm" variant="secondary" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</Button>
              </span>
            )}
          </div>
        )}
      </Card>

      <CreateUserDrawer
        open={creating}
        roles={(roles.data ?? []).filter((r) => r.code !== 'employee')}
        onClose={() => setCreating(false)}
        onCreated={(u) => {
          setCreating(false)
          toast('good', `${u.full_name} added as ${u.employee_id}. Their invite is on its way to ${u.personal_email}.`)
        }}
      />
      <EditRolesDialog user={editing} roles={roles.data ?? []} onClose={() => setEditing(null)} onSaved={(u) => {
        setEditing(null)
        toast('good', `Roles updated for ${u.full_name}.`)
      }} />
      <ConfirmDialog value={confirm} onClose={() => setConfirm(null)} onDone={(msg) => { setConfirm(null); toast('good', msg) }} />
    </>
  )
}

/* ---------------- Role choice (shared by add and edit) ---------------- */

function RoleOption({ role, checked, onChange, inputProps }: {
  role: Role; checked?: boolean; onChange?: (checked: boolean) => void; inputProps?: React.InputHTMLAttributes<HTMLInputElement>
}) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-line-2 px-3.5 py-3 transition-colors hover:bg-surface-2 has-[:checked]:border-brand has-[:checked]:bg-brand-soft">
      <input
        type="checkbox"
        value={role.code}
        className="mt-0.5 size-[18px] accent-[var(--brand)]"
        {...(onChange ? { checked, onChange: (e) => onChange(e.target.checked) } : {})}
        {...inputProps}
      />
      <span>
        <span className="block font-semibold">{role.name}</span>
        <span className="block text-[13.5px] text-ink-2">{role.description}</span>
      </span>
    </label>
  )
}

/* ---------------- Add user ---------------- */

const createSchema = z.object({
  full_name: z.string().trim().min(2, 'Enter the full name.'),
  personal_email: z.string().trim().email('Enter a valid email address.'),
  mobile: z.string().trim().optional().refine(
    (v) => !v || /^[6-9]\d{9}$/.test(formatMobileInput(v)),
    'Enter a 10-digit mobile number starting with 6, 7, 8 or 9.'
  ),
  roles: z.array(z.string()).min(1, 'Choose at least one role.'),
})
type CreateValues = z.infer<typeof createSchema>

function CreateUserDrawer({ open, roles, onClose, onCreated }: { open: boolean; roles: Role[]; onClose: () => void; onCreated: (u: UserRow) => void }) {
  const queryClient = useQueryClient()
  const [formError, setFormError] = useState<string | null>(null)
  const { register, handleSubmit, setError, reset, formState } = useForm<CreateValues>({
    resolver: zodResolver(createSchema),
    defaultValues: { full_name: '', personal_email: '', mobile: '', roles: [] },
  })

  const close = () => { reset(); setFormError(null); onClose() }

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    try {
      const user = await adminApi.createUser({ ...values, mobile: values.mobile || null })
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['users'] }),
        queryClient.invalidateQueries({ queryKey: ['summary'] }),
      ])
      reset()
      onCreated(user)
    } catch (err) {
      setFormError(applyServerErrors(err, setError, { full_name: 'full_name', personal_email: 'personal_email', mobile: 'mobile', roles: 'roles' }))
    }
  })

  return (
    <Drawer
      open={open}
      onClose={close}
      title="Add user"
      description="They’ll get an email with their Employee ID and a temporary password."
      footer={
        <>
          <Button variant="secondary" onClick={close}>Cancel</Button>
          <Button type="submit" form="create-user" busy={formState.isSubmitting}>Add user and send invite</Button>
        </>
      }
    >
      <form id="create-user" onSubmit={onSubmit} noValidate className="flex flex-col gap-5">
        {formError && <Banner kind="bad">{formError}</Banner>}
        <TextField label="Full name" autoFocus error={formState.errors.full_name?.message} {...register('full_name')} />
        <TextField label="Personal email" type="email" autoComplete="off" hint="The invite is sent here." error={formState.errors.personal_email?.message} {...register('personal_email')} />
        <TextField label="Mobile (optional)" type="tel" maxLength={17} error={formState.errors.mobile?.message}
          {...register('mobile', { onChange: (e) => { e.target.value = formatMobileInput(e.target.value) } })} />
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1.5 text-[13.5px] font-semibold">Role</legend>
          {roles.map((r) => <RoleOption key={r.code} role={r} inputProps={register('roles')} />)}
          {formState.errors.roles?.message && <p className="text-[13px] font-medium text-bad">{formState.errors.roles.message}</p>}
        </fieldset>
        <p className="rounded-xl bg-surface-2 px-3.5 py-3 text-[13.5px] text-ink-2">
          The Employee ID is assigned automatically, in order (YIS0001, YIS0002, …).
        </p>
      </form>
    </Drawer>
  )
}

/* ---------------- Edit roles ---------------- */

function EditRolesDialog({ user, roles, onClose, onSaved }: { user: UserRow | null; roles: Role[]; onClose: () => void; onSaved: (u: UserRow) => void }) {
  const queryClient = useQueryClient()
  const [selected, setSelected] = useState<string[] | null>(null)
  const current = selected ?? user?.roles ?? []
  const save = useMutation({
    mutationFn: () => adminApi.setUserRoles(user!.id, current),
    onSuccess: async (u) => {
      await queryClient.invalidateQueries({ queryKey: ['users'] })
      await queryClient.invalidateQueries({ queryKey: ['roles'] })
      setSelected(null)
      onSaved(u)
    },
  })
  const close = () => { setSelected(null); save.reset(); onClose() }
  return (
    <Dialog open={!!user} onClose={close} title={user ? `Roles for ${user.full_name}` : 'Roles'} description="Changes apply on their next request; they’ll need to sign in again.">
      <div className="flex flex-col gap-4">
        {save.isError && <Banner kind="bad">{save.error instanceof ApiError ? save.error.message : 'Couldn’t save. Try again.'}</Banner>}
        <fieldset className="flex flex-col gap-2">
          <legend className="sr-only">Roles</legend>
          {roles.map((r) => (
            <RoleOption key={r.code} role={r} checked={current.includes(r.code)}
              onChange={(on) => setSelected(on ? [...current, r.code] : current.filter((c) => c !== r.code))} />
          ))}
        </fieldset>
        {current.length === 0 && <p className="text-[13px] font-medium text-bad">Choose at least one role.</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={close}>Cancel</Button>
          <Button busy={save.isPending} disabled={current.length === 0} onClick={() => save.mutate()}>Save roles</Button>
        </div>
      </div>
    </Dialog>
  )
}

/* ---------------- Confirmations ---------------- */

const CONFIRM_COPY = {
  deactivate: {
    title: 'Deactivate this account?',
    body: (u: UserRow) => `${u.full_name} (${u.employee_id}) will be signed out everywhere and won’t be able to sign in. Their records are kept.`,
    button: 'Deactivate',
    done: (u: UserRow) => `${u.full_name} was deactivated.`,
  },
  activate: {
    title: 'Reactivate this account?',
    body: (u: UserRow) => `${u.full_name} (${u.employee_id}) will be able to sign in again with their existing password.`,
    button: 'Reactivate',
    done: (u: UserRow) => `${u.full_name} can sign in again.`,
  },
  resend: {
    title: 'Send a new invite?',
    body: (u: UserRow) => `A new temporary password goes to ${u.personal_email}. The previous one stops working immediately.`,
    button: 'Send new invite',
    done: (u: UserRow) => `A new invite is on its way to ${u.personal_email}.`,
  },
  unlock: {
    title: 'Unlock this account?',
    body: (u: UserRow) => `${u.full_name} was locked after repeated failed sign-ins. Unlock only if you’re sure it was them.`,
    button: 'Unlock',
    done: (u: UserRow) => `${u.full_name} can sign in again.`,
  },
} as const

function ConfirmDialog({ value, onClose, onDone }: {
  value: { user: UserRow; action: keyof typeof CONFIRM_COPY } | null; onClose: () => void; onDone: (message: string) => void
}) {
  const queryClient = useQueryClient()
  const run = useMutation({
    mutationFn: async () => {
      const { user, action } = value!
      if (action === 'deactivate') return adminApi.deactivateUser(user.id)
      if (action === 'activate') return adminApi.activateUser(user.id)
      if (action === 'resend') return adminApi.resendInvite(user.id)
      return adminApi.unlockUser(user.id)
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['users'] }),
        queryClient.invalidateQueries({ queryKey: ['summary'] }),
      ])
      onDone(CONFIRM_COPY[value!.action].done(value!.user))
    },
  })
  const copy = value ? CONFIRM_COPY[value.action] : null
  const close = () => { run.reset(); onClose() }
  return (
    <Dialog open={!!value} onClose={close} title={copy?.title ?? ''} description={value && copy ? copy.body(value.user) : undefined}>
      {value && copy && (
        <div className="flex flex-col gap-4">
          {run.isError && <Banner kind="bad">{run.error instanceof ApiError ? run.error.message : 'That didn’t work. Try again.'}</Banner>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={close}>Cancel</Button>
            <Button variant={value.action === 'deactivate' ? 'danger' : 'primary'} busy={run.isPending} onClick={() => run.mutate()}>{copy.button}</Button>
          </div>
        </div>
      )}
    </Dialog>
  )
}
