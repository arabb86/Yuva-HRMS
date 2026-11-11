import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, MoreHorizontal, Pencil, Plus, Search, ShieldCheck, Trash2, UserCheck } from 'lucide-react'

import * as adminApi from '@/api/admin'
import { ApiError } from '@/api/client'
import type { PermissionInfo, Role } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, Menu, PageHeader, Skeleton, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { cx } from '@/lib/cx'

const GROUPS: { label: string; hint: string; match: (p: string) => boolean }[] = [
  { label: 'Self-service', hint: 'Their own records.', match: (p) => p.startsWith('me.') },
  { label: 'People and HR work', hint: 'Everyone’s records and HR’s day-to-day work.', match: (p) => /^(dashboard|settings|employees|onboarding|offboarding|attendance|leave|timesheets|training)\./.test(p) },
  { label: 'Pay', hint: 'Salaries, payroll and payslips for everyone.', match: (p) => p.startsWith('payroll.') },
  { label: 'Administration', hint: 'Accounts, roles and the audit log.', match: (p) => /^(users|roles|audit)\./.test(p) },
]

function errText(e: unknown, fallback = 'That didn’t work.') {
  return e instanceof ApiError ? e.message : fallback
}

export function RolesPage() {
  const { can } = useAuth()
  const roles = useQuery({ queryKey: ['roles'], queryFn: adminApi.listRoles })
  const perms = useQuery({ queryKey: ['permissions'], queryFn: adminApi.listPermissions })
  const [editing, setEditing] = useState<Role | 'new' | null>(null)
  const [deleting, setDeleting] = useState<Role | null>(null)
  const canWrite = can('roles.write')

  if (roles.isPending || perms.isPending) {
    return (
      <>
        <PageHeader title="Roles" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((r) => <Skeleton key={r} className="h-32 rounded-2xl" />)}</div>
      </>
    )
  }
  if (roles.isError || perms.isError) {
    return <Banner kind="bad" title="Couldn’t load roles">{errText(roles.error ?? perms.error, 'Try again.')}</Banner>
  }
  const all = perms.data
  const list = roles.data
  return (
    <>
      <PageHeader title="Roles" description="What each role can do. The server checks these on every request, whatever the screen shows."
        actions={canWrite && <Button onClick={() => setEditing('new')}><Plus aria-hidden className="size-[18px]" /> New role</Button>} />

      <ul className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {list.map((r) => (
          <li key={r.code}>
            <Card className="flex h-full flex-col gap-2 p-5">
              <div className="flex items-start gap-2">
                <p className="min-w-0 flex-1 text-[16px] font-bold tracking-[-0.01em]">{r.name}</p>
                {r.built_in ? <Tag>Built-in</Tag> : canWrite && (
                  <Menu label={`${r.name} actions`} trigger={(t) => <Button size="icon" variant="ghost" {...t} aria-label={`Actions for ${r.name}`}><MoreHorizontal aria-hidden className="size-4" /></Button>}
                    items={[
                      { label: 'Edit', icon: Pencil, onSelect: () => setEditing(r) },
                      { label: 'Delete', icon: Trash2, tone: 'danger', onSelect: () => setDeleting(r) },
                    ]} />
                )}
              </div>
              <p className="text-[13.5px] text-ink-2">{r.description || 'No description.'}</p>
              <p className="tabular mt-auto pt-2 text-[13px] text-ink-3">
                <span className="font-semibold text-brand-ink">{r.permissions.length} permissions</span> · {r.user_count} {r.user_count === 1 ? 'person' : 'people'}
              </p>
            </Card>
          </li>
        ))}
      </ul>

      <HrApproverCard canWrite={canWrite} />

      <Card className="overflow-x-auto">
        <table className="w-full text-left text-[14px]" style={{ minWidth: 360 + list.length * 110 }}>
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="px-5 py-3.5 text-[12.5px] font-semibold text-ink-3">What they can do</th>
              {list.map((r) => <th key={r.code} scope="col" className="w-28 px-3 py-3.5 text-center text-[13px] font-bold">{r.name}</th>)}
            </tr>
          </thead>
          {GROUPS.map((group) => {
            const ps = all.filter((p) => group.match(p.code))
            if (!ps.length) return null
            return (
              <tbody key={group.label}>
                <tr><th scope="colgroup" colSpan={list.length + 1} className="bg-surface-2 px-5 py-2 text-[12.5px] font-bold text-ink-2">{group.label}</th></tr>
                {ps.map((p) => (
                  <tr key={p.code} className="border-t border-line">
                    <th scope="row" className="px-5 py-2.5 font-normal">{p.description}</th>
                    {list.map((r) => (
                      <td key={r.code} className="px-3 py-2.5 text-center">
                        {r.permissions.includes(p.code)
                          ? <span className="inline-flex size-6 items-center justify-center rounded-full bg-good-soft text-good"><Check aria-label="Allowed" className="size-3.5" strokeWidth={3} /></span>
                          : <span aria-label="Not allowed" className="text-line-2">—</span>}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            )
          })}
        </table>
      </Card>

      <RoleDialog role={editing} all={all} onClose={() => setEditing(null)} />
      <DeleteDialog role={deleting} onClose={() => setDeleting(null)} />
    </>
  )
}

/* ---------------------------------------------------------------- create / edit a custom role */

function RoleDialog({ role, all, onClose }: { role: Role | 'new' | null; all: PermissionInfo[]; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const editing = role && role !== 'new' ? role : null
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [chosen, setChosen] = useState<Set<string>>(new Set())
  const [errors, setErrors] = useState<Record<string, string>>({})
  useEffect(() => {
    if (!role) return
    setName(editing?.name ?? ''); setDescription(editing?.description ?? ''); setChosen(new Set(editing?.permissions ?? [])); setErrors({})
  }, [role, editing])
  const m = useMutation({
    mutationFn: () => {
      const body = { name, description: description.trim() || null, permissions: [...chosen] }
      return editing ? adminApi.updateRole(editing.code, body) : adminApi.createRole(body)
    },
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['roles'] }); toast('good', editing ? 'Role saved.' : 'Role created. Give it to people on the Users page.'); onClose() },
    onError: (e) => setErrors({ ...(e instanceof ApiError ? e.details ?? {} : {}), _: errText(e) }),
  })
  const toggle = (code: string) => setChosen((c) => { const n = new Set(c); if (n.has(code)) n.delete(code); else n.add(code); return n })
  return (
    <Dialog open={!!role} onClose={onClose} title={editing ? `Edit ${editing.name}` : 'New role'} width="max-w-2xl"
      description="For example CEO or CFO. Tick everything people with this role may see and do.">
      <form className="flex flex-col gap-5" onSubmit={(e) => { e.preventDefault(); setErrors({}); m.mutate() }}>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} required minLength={2} maxLength={100} placeholder="e.g. CEO" error={errors.name} />
          <TextField label="Description (optional)" value={description} onChange={(e) => setDescription(e.target.value)} maxLength={255} />
        </div>
        {GROUPS.map((g) => {
          const ps = all.filter((p) => g.match(p.code))
          const allOn = ps.every((p) => chosen.has(p.code))
          return (
            <fieldset key={g.label} className="rounded-xl border border-line p-4">
              <legend className="px-1 text-[14px] font-bold">{g.label}</legend>
              <div className="mb-2 flex items-center justify-between gap-3">
                <p className="text-[13px] text-ink-3">{g.hint}</p>
                <button type="button" className="text-[13px] font-semibold text-brand hover:underline" onClick={() => setChosen((c) => {
                  const n = new Set(c); ps.forEach((p) => (allOn ? n.delete(p.code) : n.add(p.code))); return n
                })}>{allOn ? 'Clear' : 'Select all'}</button>
              </div>
              <ul className="grid gap-1.5 sm:grid-cols-2">
                {ps.map((p) => (
                  <li key={p.code}>
                    <label className="flex cursor-pointer items-start gap-2.5 rounded-lg px-1.5 py-1 text-[13.5px] hover:bg-surface-2/60">
                      <input type="checkbox" checked={chosen.has(p.code)} onChange={() => toggle(p.code)} className="mt-0.5 size-4 flex-none accent-[var(--brand)]" />
                      {p.description}
                    </label>
                  </li>
                ))}
              </ul>
            </fieldset>
          )
        })}
        {chosen.has('users.write') || chosen.has('roles.write') ? (
          <Banner kind="attention">People with this role could manage accounts and roles, like a System Admin.</Banner>
        ) : null}
        {errors._ && !errors.name && <Banner kind="bad">{errors.permissions ? `${errors._} ${errors.permissions}` : errors._}</Banner>}
        <div className="flex items-center justify-end gap-2">
          <span className="mr-auto text-[13px] text-ink-3">{chosen.size} chosen</span>
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>{editing ? 'Save' : 'Create role'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

function DeleteDialog({ role, onClose }: { role: Role | null; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const m = useMutation({
    mutationFn: () => adminApi.deleteRole(role!.code),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['roles'] }); toast('good', 'Role deleted.'); onClose() },
    onError: (e) => { toast('bad', errText(e)); onClose() },
  })
  return (
    <Dialog open={!!role} onClose={onClose} title={`Delete ${role?.name ?? 'role'}?`}
      description={role?.user_count ? `${role.user_count} ${role.user_count === 1 ? 'person has' : 'people have'} this role. Take it off them on the Users page first.` : 'Nobody has this role. This can’t be undone.'}>
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="danger" busy={m.isPending} disabled={!!role?.user_count} onClick={() => m.mutate()}>Delete</Button>
      </div>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- who approves HR's own requests */

function HrApproverCard({ canWrite }: { canWrite: boolean }) {
  const q = useQuery({ queryKey: ['hr-approver'], queryFn: adminApi.getHrApprover })
  const [open, setOpen] = useState(false)
  const a = q.data
  return (
    <Card className="mb-6 p-5">
      <div className="flex flex-wrap items-start gap-4">
        <span className="flex size-10 flex-none items-center justify-center rounded-xl bg-brand-soft text-brand"><UserCheck aria-hidden className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <h2 className="text-[16px] font-bold">Who approves HR’s own requests</h2>
          <p className="text-[13.5px] text-ink-2">HR approves everyone’s leave, timesheets and attendance requests. HR’s own go to this person instead.</p>
          {q.isPending ? <Skeleton className="mt-3 h-8 w-56" /> : a && (
            <p className="mt-3 font-semibold">
              {a.is_default ? 'The System Admin (nobody else chosen yet)' : <>{a.full_name} <span className="tabular font-normal text-ink-3">{a.employee_id}</span></>}
            </p>
          )}
          {a?.problem && <div className="mt-3"><Banner kind="attention">{a.problem}</Banner></div>}
        </div>
        {canWrite && <Button variant="secondary" onClick={() => setOpen(true)}><ShieldCheck aria-hidden className="size-4" /> Change</Button>}
      </div>
      <ApproverDialog open={open} current={a?.user_id ?? null} onClose={() => setOpen(false)} />
    </Card>
  )
}

function ApproverDialog({ open, current, onClose }: { open: boolean; current: string | null; onClose: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [q, setQ] = useState('')
  const [chosen, setChosen] = useState<string | null>(current)
  const [error, setError] = useState('')
  useEffect(() => { if (open) { setChosen(current); setQ(''); setError('') } }, [open, current])
  const users = useQuery({ queryKey: ['users', 'pick', q], queryFn: () => adminApi.listUsers({ q: q.trim() || undefined, status: 'active', page_size: 8 }), enabled: open })
  const m = useMutation({
    mutationFn: () => adminApi.setHrApprover(chosen),
    onSuccess: async (r) => {
      qc.setQueryData(['hr-approver'], r)
      toast('good', r.is_default ? 'The System Admin will approve HR’s requests.' : `${r.full_name} will approve HR’s requests.`)
      onClose()
    },
    onError: (e) => setError(errText(e)),
  })
  return (
    <Dialog open={open} onClose={onClose} title="Who approves HR’s own requests?" width="max-w-lg"
      description="Choose one person, for example the CEO. They’ll see only HR’s requests, nothing else about other employees.">
      <div className="flex flex-col gap-4">
        <label className={cx('flex cursor-pointer items-center gap-3 rounded-xl border p-3', chosen === null ? 'border-brand bg-brand-soft/50' : 'border-line')}>
          <input type="radio" name="approver" checked={chosen === null} onChange={() => setChosen(null)} className="size-4 accent-[var(--brand)]" />
          <span><span className="block font-semibold">The System Admin</span><span className="block text-[13px] text-ink-3">The default</span></span>
        </label>
        <div className="relative">
          <label htmlFor="appr-q" className="sr-only">Search people</label>
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
          <input id="appr-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or Employee ID" autoComplete="off"
            className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
        </div>
        <ul className="max-h-64 divide-y divide-line overflow-y-auto rounded-xl border border-line" aria-label="People">
          {users.isPending ? <li className="p-3"><Skeleton className="h-8" /></li> : !users.data?.items.length ? (
            <li className="p-3 text-[13.5px] text-ink-3">No one matches.</li>
          ) : users.data.items.map((u) => (
            <li key={u.id}>
              <label className={cx('flex cursor-pointer items-center gap-3 px-3 py-2 hover:bg-surface-2/60', chosen === u.id && 'bg-brand-soft/50')}>
                <input type="radio" name="approver" checked={chosen === u.id} onChange={() => setChosen(u.id)} className="size-4 accent-[var(--brand)]" />
                <Avatar name={u.full_name} seed={u.employee_id} size={28} />
                <span className="min-w-0 text-[14px]"><span className="block font-medium">{u.full_name}</span>
                  <span className="block text-[12px] text-ink-3">{u.employee_id}</span></span>
              </label>
            </li>
          ))}
        </ul>
        {error && <Banner kind="bad">{error}</Banner>}
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button busy={m.isPending} onClick={() => { setError(''); m.mutate() }}>Save</Button>
        </div>
      </div>
    </Dialog>
  )
}
