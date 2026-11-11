import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Building2, MapPin, MoreHorizontal, Pencil, Plus, Power, PowerOff, Tags, type LucideIcon } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'

import * as empApi from '@/api/employees'
import { ApiError } from '@/api/client'
import type { OrgItem, OrgKind } from '@/api/types'
import { Banner, Button, Card, Dialog, EmptyState, Menu, PageHeader, Skeleton, StatusPill, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { NoAccess, NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { ProfileSkeleton, ProfileView } from './ProfileView'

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
  if (q.isPending) return <ProfileSkeleton />
  if (q.isError) return <LoadError error={q.error} />
  return <ProfileView emp={q.data} back={<BackLink to="/hr/employees" label="All employees" />} />
}

/* ---------------- Everyone: /me/profile ---------------- */

export function MyProfilePage() {
  const q = useQuery({ queryKey: ['me-profile'], queryFn: empApi.getMyProfile })
  if (q.isPending) return <ProfileSkeleton />
  if (q.isError) return <LoadError error={q.error} />
  return <ProfileView emp={q.data} />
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
