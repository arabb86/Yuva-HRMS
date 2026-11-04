import { useState } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Search, UserPlus } from 'lucide-react'
import { z } from 'zod'

import * as adminApi from '@/api/admin'
import { ApiError } from '@/api/client'
import type { Role, UserRow } from '@/api/types'
import { Badge, Banner, Button, Dialog, PageHeader, Spinner, TextField } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { ROLE_LABELS } from '@/features/shell/nav'
import { applyServerErrors } from '@/lib/forms'
import { formatDateTime, formatRelativeHours } from '@/lib/format'

const PAGE_SIZE = 20

function StatusBadges({ user }: { user: UserRow }) {
  if (!user.is_active) return <Badge tone="neutral">Deactivated</Badge>
  return (
    <span className="flex flex-wrap gap-1.5">
      {user.is_locked && <Badge tone="attention">Locked</Badge>}
      {user.must_change_password ? (
        <span className="flex flex-col items-start gap-0.5">
          <Badge tone="attention">Invite pending</Badge>
          {user.temp_password_expires_at && (
            <span className="text-[13px] text-muted">Temporary password {formatRelativeHours(user.temp_password_expires_at)}</span>
          )}
        </span>
      ) : (
        !user.is_locked && <Badge tone="good">Active</Badge>
      )}
      {user.last_invite_status === 'failed' && user.must_change_password && <Badge tone="bad">Email failed</Badge>}
    </span>
  )
}

export function UsersPage() {
  const { can, me } = useAuth()
  const canWrite = can('users.write')
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [role, setRole] = useState('')
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState<UserRow | null>(null)
  const [confirm, setConfirm] = useState<{ user: UserRow; action: 'deactivate' | 'activate' | 'resend' | 'unlock' } | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const roles = useQuery({ queryKey: ['roles'], queryFn: adminApi.listRoles, enabled: can('roles.read') })
  const users = useQuery({
    queryKey: ['users', { search, role, status, page }],
    queryFn: () => adminApi.listUsers({ q: search, role, status, page, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })

  const totalPages = users.data ? Math.max(1, Math.ceil(users.data.total / PAGE_SIZE)) : 1

  return (
    <>
      <PageHeader
        title="Users"
        description="Sign-in accounts and the roles that decide what each person can do. New accounts get an email with their Employee ID and a temporary password."
        actions={
          canWrite && (
            <Button onClick={() => setCreating(true)}>
              <UserPlus aria-hidden className="size-4" /> Add user
            </Button>
          )
        }
      />

      {notice && (
        <div className="mb-4">
          <Banner kind="good">{notice}</Banner>
        </div>
      )}

      <form
        role="search"
        className="mb-4 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault()
          setPage(1)
          setSearch(q)
        }}
      >
        <div className="relative min-w-[240px] flex-1">
          <label htmlFor="user-search" className="sr-only">
            Search users
          </label>
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
          <input
            id="user-search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search by name, Employee ID or email"
            className="h-10 w-full rounded-md border border-line-strong bg-surface pr-3 pl-9"
          />
        </div>
        <select aria-label="Role" value={role} onChange={(e) => { setRole(e.target.value); setPage(1) }}
          className="h-10 rounded-md border border-line-strong bg-surface px-3">
          <option value="">All roles</option>
          {roles.data?.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}
        </select>
        <select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}
          className="h-10 rounded-md border border-line-strong bg-surface px-3">
          <option value="">Any status</option>
          <option value="active">Active</option>
          <option value="pending">Invite pending</option>
          <option value="inactive">Deactivated</option>
        </select>
        <Button type="submit" variant="secondary">Search</Button>
      </form>

      {users.isPending ? (
        <Spinner label="Loading users" />
      ) : users.isError ? (
        <Banner kind="bad" title="Couldn’t load users">
          {users.error instanceof ApiError ? users.error.message : 'Try again.'}{' '}
          <button className="font-medium underline" onClick={() => users.refetch()}>Retry</button>
        </Banner>
      ) : users.data.items.length === 0 ? (
        <div className="rounded-lg border border-dashed border-line-strong bg-surface p-8 text-center">
          <p className="font-medium">No users match</p>
          <p className="mt-1 text-muted">Clear the search or filters to see everyone.</p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-line bg-surface">
          <table className="w-full min-w-[760px] text-left text-[14.5px]">
            <thead className="border-b border-line bg-sunk text-sm whitespace-nowrap text-muted">
              <tr>
                <th scope="col" className="px-4 py-2.5 font-medium">Employee ID</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Name and email</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Roles</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Status</th>
                <th scope="col" className="px-4 py-2.5 font-medium">Last sign-in</th>
                {canWrite && <th scope="col" className="px-4 py-2.5 font-medium"><span className="sr-only">Actions</span></th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {users.data.items.map((u) => {
                const isSelf = u.id === me?.user_id
                return (
                  <tr key={u.id} className={u.is_active ? '' : 'text-muted'}>
                    <td className="tabular px-4 py-3 font-semibold tracking-[0.02em]">{u.employee_id}</td>
                    <td className="px-4 py-3">
                      <p className="font-medium">{u.full_name}{isSelf && <span className="font-normal text-muted"> (you)</span>}</p>
                      <p className="text-sm text-muted">{u.personal_email}</p>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">{u.roles.map((r) => ROLE_LABELS[r] ?? r).join(', ')}</td>
                    <td className="px-4 py-3"><StatusBadges user={u} /></td>
                    <td className="px-4 py-3 text-sm whitespace-nowrap text-muted">{formatDateTime(u.last_login_at)}</td>
                    {canWrite && (
                      <td className="px-4 py-3">
                        {!isSelf && (
                          <div className="flex justify-end gap-1">
                            {u.is_active && <Button size="sm" variant="ghost" onClick={() => setEditing(u)}>Roles</Button>}
                            {u.is_active && u.must_change_password && (
                              <Button size="sm" variant="ghost" onClick={() => setConfirm({ user: u, action: 'resend' })}>Resend invite</Button>
                            )}
                            {u.is_locked && <Button size="sm" variant="ghost" onClick={() => setConfirm({ user: u, action: 'unlock' })}>Unlock</Button>}
                            {u.is_active ? (
                              <Button size="sm" variant="danger-ghost" onClick={() => setConfirm({ user: u, action: 'deactivate' })}>
                                Deactivate
                              </Button>
                            ) : (
                              <Button size="sm" variant="ghost" onClick={() => setConfirm({ user: u, action: 'activate' })}>Reactivate</Button>
                            )}
                          </div>
                        )}
                      </td>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {users.data && users.data.total > PAGE_SIZE && (
        <nav aria-label="Pages" className="mt-4 flex items-center justify-between text-sm text-muted">
          <span>
            {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, users.data.total)} of {users.data.total}
          </span>
          <span className="flex gap-2">
            <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
            <Button size="sm" variant="secondary" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</Button>
          </span>
        </nav>
      )}

      <CreateUserDialog
        open={creating}
        roles={roles.data ?? []}
        onClose={() => setCreating(false)}
        onCreated={(u) => {
          setCreating(false)
          setNotice(`${u.full_name} was added as ${u.employee_id}. An invite with a temporary password is on its way to ${u.personal_email}.`)
        }}
      />
      <EditRolesDialog user={editing} roles={roles.data ?? []} onClose={() => setEditing(null)} onSaved={(u) => {
        setEditing(null)
        setNotice(`Roles for ${u.full_name} updated. Their next request uses the new access.`)
      }} />
      <ConfirmDialog value={confirm} onClose={() => setConfirm(null)} onDone={(msg) => { setConfirm(null); setNotice(msg) }} />
    </>
  )
}

/* ---------------- Add user ---------------- */

const createSchema = z.object({
  full_name: z.string().trim().min(2, 'Enter the full name.'),
  personal_email: z.string().trim().email('Enter a valid email address.'),
  mobile: z.string().trim().optional(),
  roles: z.array(z.string()).min(1, 'Choose at least one role.'),
})
type CreateValues = z.infer<typeof createSchema>

function RoleChoices({ roles, register, error }: { roles: Role[]; register: ReturnType<typeof useForm<CreateValues>>['register']; error?: string }) {
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1.5 text-sm font-medium">Roles</legend>
      {roles.map((r) => (
        <label key={r.code} className="flex cursor-pointer items-start gap-3 rounded-md border border-line px-3 py-2.5 hover:bg-sunk has-[:checked]:border-brand has-[:checked]:bg-brand-tint">
          <input type="checkbox" value={r.code} className="mt-1 size-4 accent-[var(--brand)]" {...register('roles')} />
          <span>
            <span className="font-medium">{r.name}</span>
            <span className="block text-sm text-muted">{r.description}</span>
          </span>
        </label>
      ))}
      {error && <p className="text-sm text-bad">{error}</p>}
    </fieldset>
  )
}

function CreateUserDialog({ open, roles, onClose, onCreated }: { open: boolean; roles: Role[]; onClose: () => void; onCreated: (u: UserRow) => void }) {
  const queryClient = useQueryClient()
  const [formError, setFormError] = useState<string | null>(null)
  const form = useForm<CreateValues>({ resolver: zodResolver(createSchema), defaultValues: { full_name: '', personal_email: '', mobile: '', roles: [] } })
  const { register, handleSubmit, setError, reset, formState } = form

  const close = () => {
    reset()
    setFormError(null)
    onClose()
  }

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    try {
      const user = await adminApi.createUser({ ...values, mobile: values.mobile || null })
      await queryClient.invalidateQueries({ queryKey: ['users'] })
      reset()
      onCreated(user)
    } catch (err) {
      setFormError(applyServerErrors(err, setError, { full_name: 'full_name', personal_email: 'personal_email', mobile: 'mobile', roles: 'roles' }))
    }
  })

  return (
    <Dialog open={open} onClose={close} title="Add user">
      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        <p className="text-muted">The Employee ID is assigned automatically. The invite goes to this email.</p>
        {formError && <Banner kind="bad">{formError}</Banner>}
        <TextField label="Full name" autoFocus error={formState.errors.full_name?.message} {...register('full_name')} />
        <TextField label="Personal email" type="email" autoComplete="off" error={formState.errors.personal_email?.message} {...register('personal_email')} />
        <TextField label="Mobile (optional)" type="tel" error={formState.errors.mobile?.message} {...register('mobile')} />
        <RoleChoices roles={roles} register={register} error={formState.errors.roles?.message} />
        <div className="mt-2 flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={close}>Cancel</Button>
          <Button type="submit" busy={formState.isSubmitting}>Add user and send invite</Button>
        </div>
      </form>
    </Dialog>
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
      setSelected(null)
      onSaved(u)
    },
  })
  const close = () => {
    setSelected(null)
    save.reset()
    onClose()
  }
  return (
    <Dialog open={!!user} onClose={close} title={user ? `Roles for ${user.full_name}` : 'Roles'}>
      <div className="flex flex-col gap-4">
        {save.isError && <Banner kind="bad">{save.error instanceof ApiError ? save.error.message : 'Couldn’t save. Try again.'}</Banner>}
        <fieldset className="flex flex-col gap-2">
          <legend className="sr-only">Roles</legend>
          {roles.map((r) => (
            <label key={r.code} className="flex cursor-pointer items-start gap-3 rounded-md border border-line px-3 py-2.5 hover:bg-sunk has-[:checked]:border-brand has-[:checked]:bg-brand-tint">
              <input
                type="checkbox"
                className="mt-1 size-4 accent-[var(--brand)]"
                checked={current.includes(r.code)}
                onChange={(e) => setSelected(e.target.checked ? [...current, r.code] : current.filter((c) => c !== r.code))}
              />
              <span>
                <span className="font-medium">{r.name}</span>
                <span className="block text-sm text-muted">{r.description}</span>
              </span>
            </label>
          ))}
        </fieldset>
        {current.length === 0 && <p className="text-sm text-bad">Choose at least one role.</p>}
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
    title: 'Deactivate account',
    body: (u: UserRow) => `${u.full_name} (${u.employee_id}) will be signed out everywhere and won’t be able to sign in. Their records are kept.`,
    button: 'Deactivate',
    done: (u: UserRow) => `${u.full_name} was deactivated.`,
  },
  activate: {
    title: 'Reactivate account',
    body: (u: UserRow) => `${u.full_name} (${u.employee_id}) will be able to sign in again with their existing password.`,
    button: 'Reactivate',
    done: (u: UserRow) => `${u.full_name} was reactivated.`,
  },
  resend: {
    title: 'Send a new invite',
    body: (u: UserRow) => `A new temporary password goes to ${u.personal_email}. The previous one stops working immediately.`,
    button: 'Send new invite',
    done: (u: UserRow) => `A new invite is on its way to ${u.personal_email}.`,
  },
  unlock: {
    title: 'Unlock account',
    body: (u: UserRow) => `${u.full_name} was locked after repeated failed sign-ins. Unlock only if you’re sure it was them.`,
    button: 'Unlock',
    done: (u: UserRow) => `${u.full_name} can sign in again.`,
  },
} as const

function ConfirmDialog({
  value,
  onClose,
  onDone,
}: {
  value: { user: UserRow; action: keyof typeof CONFIRM_COPY } | null
  onClose: () => void
  onDone: (message: string) => void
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
      await queryClient.invalidateQueries({ queryKey: ['users'] })
      onDone(CONFIRM_COPY[value!.action].done(value!.user))
    },
  })
  const copy = value ? CONFIRM_COPY[value.action] : null
  const close = () => {
    run.reset()
    onClose()
  }
  return (
    <Dialog open={!!value} onClose={close} title={copy?.title ?? ''} width="max-w-md">
      {value && copy && (
        <div className="flex flex-col gap-4">
          <p>{copy.body(value.user)}</p>
          {run.isError && <Banner kind="bad">{run.error instanceof ApiError ? run.error.message : 'That didn’t work. Try again.'}</Banner>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={close}>Cancel</Button>
            <Button variant={value.action === 'deactivate' ? 'danger' : 'primary'} busy={run.isPending} onClick={() => run.mutate()}>
              {copy.button}
            </Button>
          </div>
        </div>
      )}
    </Dialog>
  )
}
