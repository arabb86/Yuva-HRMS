import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Building2, MapPin, MoreHorizontal, Pencil, Plus, Power, PowerOff, Search, Tags, Users, type LucideIcon } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import * as empApi from '@/api/employees'
import { ApiError } from '@/api/client'
import type { OrgItem, OrgKind } from '@/api/types'
import { Banner, Button, Card, Dialog, EmptyState, Menu, PageHeader, Skeleton, StatusPill, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { NoAccess, NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { formatDate } from '@/lib/labels'
import { PersonCell } from './EmployeesPage'
import { ProfileSkeleton, ProfileView, type ProfileLinks } from './ProfileView'

function BackLink({ to, label }: { to: string; label: string }) {
  return (
    <Link to={to} className="-mb-2 inline-flex items-center gap-1.5 self-start text-[14px] font-semibold text-ink-2 hover:text-ink">
      <ArrowLeft aria-hidden className="size-4" /> {label}
    </Link>
  )
}

function LoadError({ error }: { error: unknown }) {
  if (error instanceof ApiError && error.status === 404) return <NotFound />
  if (error instanceof ApiError && error.status === 403) return <NoAccess />
  return <Banner kind="bad" title="Couldn’t load this profile">{error instanceof ApiError ? error.message : 'Try again.'}</Banner>
}

/* ---------------- HR: /hr/employees/:id ---------------- */

export function EmployeeProfilePage() {
  const { id = '' } = useParams()
  const q = useQuery({ queryKey: ['employee', id], queryFn: () => empApi.getEmployee(id) })
  const links: ProfileLinks = { person: (pid) => `/hr/employees/${pid}` }
  if (q.isPending) return <ProfileSkeleton />
  if (q.isError) return <LoadError error={q.error} />
  return <ProfileView emp={q.data} links={links} back={<BackLink to="/hr/employees" label="All employees" />} />
}

/* ---------------- Everyone: /me/profile ---------------- */

export function MyProfilePage() {
  const { can } = useAuth()
  const q = useQuery({ queryKey: ['me-profile'], queryFn: empApi.getMyProfile })
  const links: ProfileLinks = {
    person: (pid) => (can('employees.read') ? `/hr/employees/${pid}` : can('team.read') && q.data?.direct_reports.some((r) => r.id === pid) ? `/team/${pid}` : null),
  }
  if (q.isPending) return <ProfileSkeleton />
  if (q.isError) return <LoadError error={q.error} />
  return <ProfileView emp={q.data} links={links} />
}

/* ---------------- Managers: /team and /team/:id ---------------- */

export function TeamPage() {
  const [q, setQ] = useState('')
  const team = useQuery({ queryKey: ['team'], queryFn: () => empApi.listTeam() })
  const navigate = useNavigate()
  const people = (team.data?.items ?? []).filter((e) => {
    const s = q.trim().toLowerCase()
    return !s || e.full_name.toLowerCase().includes(s) || e.employee_id.toLowerCase().includes(s)
  })
  return (
    <>
      <PageHeader title="My team" description="People who report directly to you." />
      <Card>
        {(team.data?.items.length ?? 0) > 6 && (
          <div className="border-b border-line p-4">
            <div className="relative max-w-sm">
              <label htmlFor="team-search" className="sr-only">Search my team</label>
              <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
              <input id="team-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or Employee ID"
                className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" />
            </div>
          </div>
        )}
        {team.isPending ? (
          <div className="grid gap-3 p-5 sm:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-24 rounded-xl" />)}</div>
        ) : team.isError ? (
          <div className="p-5"><Banner kind="bad">{team.error instanceof ApiError ? team.error.message : 'Couldn’t load your team.'}</Banner></div>
        ) : people.length === 0 ? (
          <EmptyState icon={Users} title={q ? 'No one matches' : 'No one reports to you yet'}>
            {q ? 'Try another name.' : 'HR sets reporting managers on each employee’s profile.'}
          </EmptyState>
        ) : (
          <ul className="grid gap-3 p-5 sm:grid-cols-2 xl:grid-cols-3">
            {people.map((e) => (
              <li key={e.id}>
                <button onClick={() => navigate(`/team/${e.id}`)} className="w-full rounded-xl border border-line p-4 text-left transition-colors hover:border-line-2 hover:bg-surface-2">
                  <PersonCell e={e} />
                  <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 pl-12 text-[13px] text-ink-3">
                    <span className="tabular font-semibold text-ink-2">{e.employee_id}</span>
                    {e.date_of_exit ? <StatusPill tone="attention">Leaving {formatDate(e.date_of_exit)}</StatusPill>
                      : e.date_of_joining && <span>Joined {formatDate(e.date_of_joining)}</span>}
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  )
}

export function TeamMemberPage() {
  const { id = '' } = useParams()
  const q = useQuery({ queryKey: ['employee', id], queryFn: () => empApi.getEmployee(id) })
  const links: ProfileLinks = { person: (pid) => (pid === q.data?.manager?.id ? '/me/profile' : null) }
  if (q.isPending) return <ProfileSkeleton />
  if (q.isError) return <LoadError error={q.error} />
  return <ProfileView emp={q.data} links={links} back={<BackLink to="/team" label="My team" />} />
}

/* ---------------- HR: /hr/organisation ---------------- */

const ORG_META: Record<OrgKind, { title: string; singular: string; icon: LucideIcon; example: string; blurb: string }> = {
  departments: { title: 'Departments', singular: 'department', icon: Building2, example: 'e.g. Engineering', blurb: 'The teams people belong to.' },
  designations: { title: 'Designations', singular: 'designation', icon: Tags, example: 'e.g. Software Engineer', blurb: 'Job titles shown on profiles.' },
  locations: { title: 'Work locations', singular: 'location', icon: MapPin, example: 'e.g. Hyderabad office', blurb: 'Offices and other places people work from.' },
}

export function OrganisationPage() {
  return (
    <>
      <PageHeader title="Organisation" description="The lists used across employee records. Items in use can’t be deleted, only switched off so they stop appearing in new choices." />
      <div className="grid gap-6 xl:grid-cols-3">
        {(Object.keys(ORG_META) as OrgKind[]).map((k) => <OrgList key={k} kind={k} />)}
      </div>
    </>
  )
}

function OrgList({ kind }: { kind: OrgKind }) {
  const meta = ORG_META[kind]
  const qc = useQueryClient()
  const toast = useToast()
  const items = useQuery({ queryKey: ['org', kind, false], queryFn: () => empApi.listOrg(kind, true) })
  const [editing, setEditing] = useState<OrgItem | 'new' | null>(null)
  const toggle = useMutation({
    mutationFn: (i: OrgItem) => empApi.updateOrg(kind, i.id, { is_active: !i.is_active }),
    onSuccess: async (i) => {
      await qc.invalidateQueries({ queryKey: ['org'] })
      toast('good', i.is_active ? `${i.name} switched back on.` : `${i.name} switched off. It no longer appears in new choices.`)
    },
    onError: (e) => toast('bad', e instanceof ApiError ? e.message : 'That didn’t work.'),
  })
  const Icon = meta.icon
  return (
    <Card className="flex flex-col">
      <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-4">
        <div className="flex items-start gap-3">
          <span className="flex size-9 items-center justify-center rounded-lg bg-brand-soft text-brand-ink"><Icon aria-hidden className="size-[18px]" /></span>
          <div>
            <h2 className="text-[16px] font-bold">{meta.title}</h2>
            <p className="text-[13px] text-ink-3">{meta.blurb}</p>
          </div>
        </div>
        <Button size="sm" onClick={() => setEditing('new')}><Plus aria-hidden className="size-3.5" /> Add</Button>
      </div>
      {items.isPending ? (
        <div className="flex flex-col gap-2 p-5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-10" />)}</div>
      ) : items.isError ? (
        <div className="p-5"><Banner kind="bad">{items.error instanceof ApiError ? items.error.message : 'Couldn’t load.'}</Banner></div>
      ) : items.data.length === 0 ? (
        <EmptyState icon={Icon} title={`No ${meta.title.toLowerCase()} yet`} action={<Button variant="secondary" onClick={() => setEditing('new')}>Add the first {meta.singular}</Button>} />
      ) : (
        <ul className="divide-y divide-line">
          {items.data.map((i) => (
            <li key={i.id} className={cx('flex items-center gap-3 px-5 py-3', !i.is_active && 'opacity-60')}>
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold">{i.name}</p>
                <p className="text-[13px] text-ink-3">
                  {i.employee_count === 1 ? '1 person' : `${i.employee_count} people`}
                  {i.address && <>, {i.address}</>}
                </p>
              </div>
              {!i.is_active && <StatusPill tone="neutral">Off</StatusPill>}
              <Menu
                label={`Options for ${i.name}`}
                items={[
                  { label: 'Rename', icon: Pencil, onSelect: () => setEditing(i) },
                  i.is_active
                    ? { label: 'Switch off', icon: PowerOff, onSelect: () => toggle.mutate(i) }
                    : { label: 'Switch back on', icon: Power, onSelect: () => toggle.mutate(i) },
                ]}
                trigger={(props) => <Button {...props} variant="ghost" size="icon"><MoreHorizontal aria-hidden className="size-[18px]" /></Button>}
              />
            </li>
          ))}
        </ul>
      )}
      <OrgDialog kind={kind} value={editing} onClose={() => setEditing(null)} />
    </Card>
  )
}

function OrgDialog({ kind, value, onClose }: { kind: OrgKind; value: OrgItem | 'new' | null; onClose: () => void }) {
  if (value === null) return <Dialog open={false} onClose={onClose} title=""><span /></Dialog>
  return <OrgDialogOpen key={value === 'new' ? 'new' : value.id} kind={kind} value={value} onClose={onClose} />
}

function OrgDialogOpen({ kind, value, onClose }: { kind: OrgKind; value: OrgItem | 'new'; onClose: () => void }) {
  const meta = ORG_META[kind]
  const qc = useQueryClient()
  const toast = useToast()
  const isNew = value === 'new'
  const [name, setName] = useState(isNew ? '' : value.name)
  const [address, setAddress] = useState(isNew ? '' : value.address ?? '')
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => {
      const body = { name, ...(kind === 'locations' ? { address: address || null } : {}) }
      return isNew ? empApi.createOrg(kind, body) : empApi.updateOrg(kind, value.id, body)
    },
    onSuccess: async (i) => {
      await qc.invalidateQueries({ queryKey: ['org'] })
      await qc.invalidateQueries({ queryKey: ['employees'] })
      toast('good', isNew ? `${i.name} added.` : 'Saved.')
      onClose()
    },
    onError: (e) => setError(e instanceof ApiError ? (e.details.name ?? e.message) : 'Couldn’t save. Try again.'),
  })
  return (
    <Dialog open onClose={onClose} title={isNew ? `Add a ${meta.singular}` : `Rename ${value.name}`}
      description={!isNew && value.employee_count > 0 ? `The new name shows on all ${value.employee_count} profiles that use it.` : undefined}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (name.trim()) save.mutate(); else setError('Enter a name.') }}>
        <TextField label="Name" value={name} onChange={(e) => { setName(e.target.value); setError(null) }} placeholder={meta.example} error={error ?? undefined} autoFocus />
        {kind === 'locations' && <TextField label="Address (optional)" value={address} onChange={(e) => setAddress(e.target.value)} />}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={save.isPending}>{isNew ? 'Add' : 'Save'}</Button>
        </div>
      </form>
    </Dialog>
  )
}
