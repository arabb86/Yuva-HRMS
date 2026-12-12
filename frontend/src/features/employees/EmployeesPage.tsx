import { useState } from 'react'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { Building2, Search, UserPlus, Users } from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { z } from 'zod'

import * as empApi from '@/api/employees'
import { ApiError } from '@/api/client'
import type { EmployeeDetail, EmployeeListItem, EmploymentType, OrgItem } from '@/api/types'
import { Avatar, Banner, Button, Card, Drawer, EmptyState, PageHeader, Select, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { RolePicker, useAssignableRoles } from '@/features/onboarding/RolePicker'
import { applyServerErrors, formatMobileInput } from '@/lib/forms'
import { EMPLOYMENT_TYPES, formatDate } from '@/lib/labels'
import { cx } from '@/lib/cx'

const PAGE_SIZE = 25

export function useOrgLists(activeOnly = false) {
  const opts = (kind: 'departments' | 'designations') => ({
    queryKey: ['org', kind, activeOnly],
    queryFn: () => empApi.listOrg(kind, !activeOnly),
    staleTime: 60_000,
  })
  const departments = useQuery(opts('departments'))
  const designations = useQuery(opts('designations'))
  return { departments: departments.data ?? [], designations: designations.data ?? [] }
}

/** People-first row content shared by the directory and My team. */
export function PersonCell({ e }: { e: EmployeeListItem }) {
  return (
    <div className="flex items-center gap-3">
      <Avatar name={e.full_name} seed={e.employee_id} />
      <div className="min-w-0">
        <p className="truncate font-semibold">{e.full_name}</p>
        <p className="truncate text-[13px] text-ink-3">{e.designation?.name ?? 'No designation yet'}</p>
      </div>
    </div>
  )
}

export function EmployeesPage() {
  const { can } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const canWrite = can('employees.write')
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState(params.get('q') ?? '')
  const [creating, setCreating] = useState(false)
  const org = useOrgLists()
  const managers = useQuery({ queryKey: ['employees', 'managers'], queryFn: empApi.listManagers })

  const filters = {
    q: params.get('q') ?? '',
    department_id: params.get('department') ?? '',
    employment_type: params.get('type') ?? '',
    manager_id: params.get('manager') ?? '',
    status: (params.get('status') ?? 'active') as 'active' | 'exited' | 'all',
    sort: (params.get('sort') ?? 'name') as 'id' | 'name' | 'joining',
    page: Number(params.get('page') ?? 1),
  }
  const setFilter = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'page') next.delete('page')
    setParams(next, { replace: true })
  }

  const employees = useQuery({
    queryKey: ['employees', filters],
    queryFn: () => empApi.listEmployees({ ...filters, page_size: PAGE_SIZE }),
    placeholderData: keepPreviousData,
  })
  const anyFilter = !!(filters.q || filters.department_id || filters.employment_type || filters.manager_id || filters.status !== 'active')
  const totalPages = employees.data ? Math.max(1, Math.ceil(employees.data.total / PAGE_SIZE)) : 1
  const noOrgYet = org.departments.length === 0 && org.designations.length === 0

  return (
    <>
      <PageHeader
        title="Employees"
        description="Everyone at YUVA Intelli AI Solutions: their job, department and how to reach them."
        actions={canWrite && <Button onClick={() => setCreating(true)}><UserPlus aria-hidden className="size-[18px]" /> Add employee</Button>}
      />

      {canWrite && can('settings.manage') && noOrgYet && (
        <div className="mb-5">
          <Banner kind="info" title="Set up your organisation first">
            Add departments and designations so you can place people in them.{' '}
            <Link to="/hr/organisation" className="font-semibold text-brand underline">Open Organisation</Link>
          </Banner>
        </div>
      )}

      <Card>
        <div className="flex flex-col gap-3 border-b border-line p-4 xl:flex-row xl:items-center">
          <form role="search" className="relative min-w-0 flex-1" onSubmit={(e) => { e.preventDefault(); setFilter('q', q.trim()) }}>
            <label htmlFor="emp-search" className="sr-only">Search employees</label>
            <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
            <input
              id="emp-search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onBlur={() => { if (q.trim() !== filters.q) setFilter('q', q.trim()) }}
              placeholder="Search by name, Employee ID or email"
              className="h-10 w-full rounded-[10px] border border-line-2 bg-surface pr-3 pl-9 text-[14px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15"
            />
          </form>
          <div className="grid grid-cols-2 gap-2 sm:flex">
            <Select label="Department" value={filters.department_id} onChange={(e) => setFilter('department', e.target.value)} className="sm:w-44">
              <option value="">All departments</option>
              {org.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </Select>
            <Select label="Employment type" value={filters.employment_type} onChange={(e) => setFilter('type', e.target.value)} className="sm:w-36">
              <option value="">All types</option>
              {Object.entries(EMPLOYMENT_TYPES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
            <Select label="Manager" value={filters.manager_id} onChange={(e) => setFilter('manager', e.target.value)} className="sm:w-40">
              <option value="">All managers</option>
              {managers.data?.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}
            </Select>
            <Select label="Status" value={filters.status} onChange={(e) => setFilter('status', e.target.value === 'active' ? '' : e.target.value)} className="sm:w-32">
              <option value="active">Current</option>
              <option value="exited">Exited</option>
              <option value="all">Everyone</option>
            </Select>
          </div>
        </div>

        {employees.isPending ? (
          <div className="divide-y divide-line">
            {[0, 1, 2, 3, 4].map((i) => (
              <div key={i} className="flex items-center gap-4 px-5 py-4">
                <Skeleton className="size-9 rounded-full" />
                <div className="flex-1 space-y-2"><Skeleton className="h-3.5 w-44" /><Skeleton className="h-3 w-28" /></div>
                <Skeleton className="hidden h-3.5 w-24 md:block" />
              </div>
            ))}
          </div>
        ) : employees.isError ? (
          <div className="p-5">
            <Banner kind="bad" title="Couldn’t load employees">{employees.error instanceof ApiError ? employees.error.message : 'Try again.'}</Banner>
          </div>
        ) : employees.data.items.length === 0 ? (
          <EmptyState
            icon={Users}
            title={anyFilter ? 'No one matches' : 'No employees yet'}
            action={anyFilter ? (
              <Button variant="secondary" onClick={() => { setQ(''); setParams({}, { replace: true }) }}>Clear filters</Button>
            ) : canWrite ? <Button onClick={() => setCreating(true)}>Add the first employee</Button> : undefined}
          >
            {anyFilter ? 'Try a different search or filter.' : 'Add the first employee to get started.'}
          </EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[14.5px] md:min-w-[720px]">
              <thead>
                <tr className="text-[12.5px] font-semibold text-ink-3">
                  <th scope="col" className="px-5 pt-4 pb-2 font-semibold">
                    <SortButton label="Person" active={filters.sort === 'name'} onClick={() => setFilter('sort', 'name')} />
                  </th>
                  <th scope="col" className="hidden px-3 pt-4 pb-2 md:table-cell">
                    <SortButton label="Employee ID" active={filters.sort === 'id'} onClick={() => setFilter('sort', 'id')} />
                  </th>
                  <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold lg:table-cell">Department</th>
                  <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold xl:table-cell">Manager</th>
                  <th scope="col" className="hidden px-3 pt-4 pb-2 font-semibold md:table-cell">Type</th>
                  <th scope="col" className="hidden px-3 pt-4 pb-2 md:table-cell">
                    <SortButton label="Joined" active={filters.sort === 'joining'} onClick={() => setFilter('sort', 'joining')} />
                  </th>
                </tr>
              </thead>
              <tbody>
                {employees.data.items.map((e) => (
                  <tr
                    key={e.id}
                    onClick={() => navigate(`/hr/employees/${e.id}`)}
                    className={cx('cursor-pointer border-t border-line transition-colors hover:bg-surface-2/60', e.employment_status === 'exited' && 'opacity-60')}
                  >
                    <td className="px-5 py-3.5">
                      <Link to={`/hr/employees/${e.id}`} onClick={(ev) => ev.stopPropagation()} className="block rounded-lg outline-offset-4">
                        <PersonCell e={e} />
                      </Link>
                      <p className="tabular mt-1.5 ml-12 text-[13px] font-semibold text-ink-2 md:hidden">{e.employee_id}</p>
                    </td>
                    <td className="tabular hidden px-3 py-3.5 font-semibold tracking-[0.03em] text-ink-2 md:table-cell">{e.employee_id}</td>
                    <td className="hidden px-3 py-3.5 lg:table-cell">{e.department?.name ?? <span className="text-ink-3">—</span>}</td>
                    <td className="hidden px-3 py-3.5 text-[13.5px] text-ink-2 xl:table-cell">{e.reporting_manager?.full_name ?? <span className="text-ink-3">—</span>}</td>
                    <td className="hidden px-3 py-3.5 md:table-cell">
                      {e.employment_status === 'exited' ? <StatusPill tone="neutral">Exited</StatusPill> : e.employment_type ? <Tag>{EMPLOYMENT_TYPES[e.employment_type]}</Tag> : <span className="text-ink-3">—</span>}
                    </td>
                    <td className="hidden px-3 py-3.5 text-[13.5px] whitespace-nowrap text-ink-2 md:table-cell">{formatDate(e.date_of_joining)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {employees.data && employees.data.total > 0 && (
          <div className="flex items-center justify-between border-t border-line px-5 py-3 text-[13.5px] text-ink-3">
            <span className="tabular">
              {(filters.page - 1) * PAGE_SIZE + 1}–{Math.min(filters.page * PAGE_SIZE, employees.data.total)} of {employees.data.total}
            </span>
            {employees.data.total > PAGE_SIZE && (
              <span className="flex gap-2">
                <Button size="sm" variant="secondary" disabled={filters.page <= 1} onClick={() => setFilter('page', String(filters.page - 1))}>Previous</Button>
                <Button size="sm" variant="secondary" disabled={filters.page >= totalPages} onClick={() => setFilter('page', String(filters.page + 1))}>Next</Button>
              </span>
            )}
          </div>
        )}
      </Card>

      <AddEmployeeDrawer
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(e) => {
          setCreating(false)
          toast('good', `${e.full_name} added as ${e.employee_id}. Their invite is on its way to ${e.personal_email}.`)
          navigate(e.onboarding_status === 'active' || !can('onboarding.manage') ? `/hr/employees/${e.id}` : `/hr/onboarding/${e.id}`)
        }}
      />
    </>
  )
}

function SortButton({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={active} className={cx('font-semibold hover:text-ink', active && 'text-ink')}>
      {label}
      {active && <span aria-hidden> ↓</span>}
    </button>
  )
}

/* ---------------- Add employee ---------------- */

const createSchema = z.object({
  full_name: z.string().trim().min(2, 'Enter the full name.'),
  personal_email: z.string().trim().email('Enter a valid email address.'),
  work_email: z.union([z.literal(''), z.string().trim().email('Enter a valid email address.')]),
  mobile: z.string().trim().min(1, 'Enter the mobile number.').refine(
    (v) => /^[6-9]\d{9}$/.test(formatMobileInput(v)),
    'Enter a 10-digit mobile number starting with 6, 7, 8 or 9.'
  ),
  date_of_joining: z.string().min(1, 'Choose the joining date.'),
  employment_type: z.string().min(1, 'Choose the employment type.'),
  department_id: z.string(),
  designation_id: z.string(),
  reporting_manager_id: z.string(),
})
type CreateValues = z.infer<typeof createSchema>

export function OrgSelect({ label, items, error, ...rest }: { label: string; items: OrgItem[]; error?: string } & React.SelectHTMLAttributes<HTMLSelectElement>) {
  const id = `sel-${label.replace(/\s+/g, '-').toLowerCase()}`
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-[13.5px] font-semibold">{label}</label>
      <select
        id={id}
        aria-invalid={!!error || undefined}
        className={cx('h-11 w-full cursor-pointer rounded-[10px] border bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15', error ? 'border-bad' : 'border-line-2 hover:border-ink-3')}
        {...rest}
      >
        <option value="">Not set</option>
        {items.filter((i) => i.is_active).map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
      </select>
      {error && <p className="text-[13px] font-medium text-bad">{error}</p>}
    </div>
  )
}

function localDatePlusDays(days: number): string {
  const d = new Date()
  d.setDate(d.getDate() + days)
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

export function AddEmployeeDrawer({ open, onClose, onCreated, newHire = false }: { open: boolean; onClose: () => void; onCreated: (e: EmployeeDetail) => void; newHire?: boolean }) {
  const queryClient = useQueryClient()
  const org = useOrgLists(true)
  const [formError, setFormError] = useState<string | null>(null)
  const [existing, setExisting] = useState(false)
  const [isRehire, setIsRehire] = useState(false)
  const [prevEmpId, setPrevEmpId] = useState('')
  const [isFresher, setIsFresher] = useState(false)
  const [expYears, setExpYears] = useState('0')
  const [expMonths, setExpMonths] = useState('0')
  // Roles they start with (23 Nov 2026): HR's choice, Employee by default. Afterwards only the System Admin changes them.
  const roleChoices = useAssignableRoles(open)
  const managers = useQuery({ queryKey: ['employees', 'managers'], queryFn: empApi.listManagers, enabled: open })
  const former = useQuery({ queryKey: ['employees', 'former-for-rehire'], queryFn: empApi.listFormerForRehire, enabled: open && isRehire })
  const [roles, setRoles] = useState<string[]>(['employee'])
  const [rolesError, setRolesError] = useState<string | undefined>()
  const minJoiningDate = localDatePlusDays(3)
  const blank: CreateValues = { full_name: '', personal_email: '', work_email: '', mobile: '', date_of_joining: minJoiningDate, employment_type: 'full_time', department_id: '', designation_id: '', reporting_manager_id: '' }
  const { register, handleSubmit, setError, setValue, reset, formState } = useForm<CreateValues>({ resolver: zodResolver(createSchema), defaultValues: blank })
  const close = () => {
    reset(blank); setFormError(null); setExisting(false); setIsRehire(false); setPrevEmpId(''); setIsFresher(false); setExpYears('0'); setExpMonths('0')
    setRoles(['employee']); setRolesError(undefined); onClose()
  }
  const pickedFormer = (former.data ?? []).find((f) => f.id === prevEmpId) ?? null

  const onSubmit = handleSubmit(async (v) => {
    setFormError(null)
    setRolesError(undefined)
    if (roles.length === 0) { setRolesError('Choose at least one role.'); return }
    try {
      const emp = await empApi.createEmployee({
        full_name: v.full_name,
        personal_email: v.personal_email,
        work_email: v.work_email || null,
        mobile: v.mobile,
        date_of_joining: v.date_of_joining,
        employment_type: v.employment_type as EmploymentType,
        department_id: v.department_id || null,
        designation_id: v.designation_id || null,
        reporting_manager_id: v.reporting_manager_id || null,
        is_fresher: isFresher,
        experience_years: isFresher ? null : Number(expYears || 0),
        experience_months: isFresher ? null : Number(expMonths || 0),
        skip_onboarding: !newHire && !isRehire && existing,
        roles,
        previous_employee_id: isRehire && prevEmpId ? prevEmpId : null,
      })
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['employees'] }),
        queryClient.invalidateQueries({ queryKey: ['users'] }),
        queryClient.invalidateQueries({ queryKey: ['summary'] }),
        queryClient.invalidateQueries({ queryKey: ['org'] }),
        queryClient.invalidateQueries({ queryKey: ['onboarding'] }),
      ])
      reset(blank)
      setExisting(false)
      setIsFresher(false)
      setExpYears('0')
      setExpMonths('0')
      setRoles(['employee'])
      onCreated(emp)
    } catch (err) {
      if (err instanceof ApiError && err.details.roles) setRolesError(err.details.roles)
      setFormError(applyServerErrors(err, setError, {
        full_name: 'full_name', personal_email: 'personal_email', work_email: 'work_email', mobile: 'mobile',
        date_of_joining: 'date_of_joining', employment_type: 'employment_type', department_id: 'department_id',
        designation_id: 'designation_id', reporting_manager_id: 'reporting_manager_id',
      }))
    }
  })

  return (
    <Drawer
      open={open}
      onClose={close}
      title={newHire ? 'Add new hire' : 'Add employee'}
      description={existing
        ? 'Creates their record and sign-in with full access. They’ll get an email with their Employee ID and a temporary password.'
        : 'They’ll get an email with their Employee ID and a temporary password, then complete onboarding for you to verify.'}
      footer={<><Button variant="secondary" onClick={close}>Cancel</Button><Button type="submit" form="add-employee" busy={formState.isSubmitting}>{newHire || !existing ? 'Add and send invite' : 'Add employee and send invite'}</Button></>}
    >
      <form id="add-employee" onSubmit={onSubmit} noValidate className="flex flex-col gap-5">
        {formError && <Banner kind="bad">{formError}</Banner>}
        {!newHire && (
          <div className="flex flex-col gap-3">
            <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-line-2 px-3.5 py-3 hover:bg-surface-2 has-[:checked]:border-brand has-[:checked]:bg-brand-soft">
              <input type="checkbox" checked={existing} disabled={isRehire} onChange={(e) => setExisting(e.target.checked)} className="mt-0.5 size-[18px] accent-[var(--brand)]" />
              <span>
                <span className="block font-semibold">Already works here</span>
                <span className="block text-[13.5px] text-ink-2">Skip onboarding. Use this when entering current staff into the system.</span>
              </span>
            </label>
            <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-line-2 px-3.5 py-3 hover:bg-surface-2 has-[:checked]:border-brand has-[:checked]:bg-brand-soft">
              <input type="checkbox" checked={isRehire} onChange={(e) => { setIsRehire(e.target.checked); if (e.target.checked) setExisting(false); else setPrevEmpId('') }} className="mt-0.5 size-[18px] accent-[var(--brand)]" />
              <span>
                <span className="block font-semibold">Rehire of a former employee</span>
                <span className="block text-[13.5px] text-ink-2">Gets a new Employee ID and goes through onboarding, linked to their previous record.</span>
              </span>
            </label>
            {isRehire && (
              <div className="flex flex-col gap-2 rounded-xl border border-line bg-surface-2/60 p-3.5">
                <label htmlFor="rehire-select" className="text-[13.5px] font-semibold">Previous employee record</label>
                <select id="rehire-select" value={prevEmpId} onChange={(e) => {
                  const id = e.target.value
                  setPrevEmpId(id)
                  const f = (former.data ?? []).find((x) => x.id === id)
                  if (f) {
                    setValue('full_name', f.full_name)
                    setValue('personal_email', f.personal_email)
                    if (f.mobile) setValue('mobile', f.mobile)
                  }
                }} className="h-11 w-full cursor-pointer rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none hover:border-ink-3 focus:border-brand focus:ring-4 focus:ring-brand/15">
                  <option value="">Choose a former employee</option>
                  {(former.data ?? []).map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.full_name} ({f.employee_id}){f.eligible ? '' : ' — Not eligible'}
                    </option>
                  ))}
                </select>
                {pickedFormer && !pickedFormer.eligible && (
                  <Banner kind="bad">{pickedFormer.ineligible_reason}</Banner>
                )}
              </div>
            )}
          </div>
        )}
        <section className="flex flex-col gap-4">
          <h3 className="text-[13px] font-bold text-ink-3">Person</h3>
          <TextField label="Full name" autoFocus error={formState.errors.full_name?.message} {...register('full_name')} />
          <TextField label="Personal email" type="email" hint="The invite is sent here." error={formState.errors.personal_email?.message} {...register('personal_email')} />
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField label="Work email (optional)" type="email" error={formState.errors.work_email?.message} {...register('work_email')} />
            <TextField label="Mobile" type="tel" maxLength={17} error={formState.errors.mobile?.message}
              {...register('mobile', { onChange: (e) => { e.target.value = formatMobileInput(e.target.value) } })} />
          </div>
        </section>
        <section className="flex flex-col gap-4 border-t border-line pt-5">
          <h3 className="text-[13px] font-bold text-ink-3">Employment</h3>
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField
              label="Joining date"
              type="date"
              min={newHire || !existing ? minJoiningDate : undefined}
              hint={newHire || !existing ? 'At least 3 days after today.' : undefined}
              error={formState.errors.date_of_joining?.message}
              {...register('date_of_joining')}
            />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="sel-type" className="text-[13.5px] font-semibold">Employment type</label>
              <select id="sel-type" className="h-11 rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15" {...register('employment_type')}>
                {Object.entries(EMPLOYMENT_TYPES).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </div>
          </div>
          <OrgSelect label="Department" items={org.departments} error={formState.errors.department_id?.message} {...register('department_id')} />
          <OrgSelect label="Designation" items={org.designations} error={formState.errors.designation_id?.message} {...register('designation_id')} />
          <div className="flex flex-col gap-1.5">
            <label htmlFor="sel-reporting-manager" className="text-[13.5px] font-semibold">Reporting manager</label>
            <select
              id="sel-reporting-manager"
              className={cx('h-11 w-full cursor-pointer rounded-[10px] border bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15',
                formState.errors.reporting_manager_id ? 'border-bad' : 'border-line-2 hover:border-ink-3')}
              {...register('reporting_manager_id')}
            >
              <option value="">Not set yet (required before activation)</option>
              {managers.data?.map((m) => {
                const desig = typeof m.designation === 'string' ? m.designation : (m.designation as OrgItem | null)?.name
                return <option key={m.id} value={m.id}>{m.full_name} ({m.employee_id}){desig ? ` — ${desig}` : ''}</option>
              })}
            </select>
            {formState.errors.reporting_manager_id && <p className="text-[13px] font-medium text-bad">{formState.errors.reporting_manager_id.message}</p>}
          </div>
          <div className="flex flex-col gap-2">
            <span className="text-[13.5px] font-semibold">Experience</span>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setIsFresher(true)}
                className={cx(
                  'h-10 rounded-[10px] border text-[14px] font-semibold transition-colors',
                  isFresher ? 'border-brand bg-brand-soft text-brand-ink' : 'border-line-2 bg-surface text-ink-2 hover:bg-surface-2',
                )}
              >
                Fresher
              </button>
              <button
                type="button"
                onClick={() => setIsFresher(false)}
                className={cx(
                  'h-10 rounded-[10px] border text-[14px] font-semibold transition-colors',
                  !isFresher ? 'border-brand bg-brand-soft text-brand-ink' : 'border-line-2 bg-surface text-ink-2 hover:bg-surface-2',
                )}
              >
                Experienced
              </button>
            </div>
            {!isFresher && (
              <div className="mt-1 grid grid-cols-2 gap-3">
                <TextField label="Years" type="number" min={0} max={50} value={expYears} onChange={(e) => setExpYears(e.target.value)} inputClassName="tabular" />
                <TextField label="Months" type="number" min={0} max={11} value={expMonths} onChange={(e) => setExpMonths(e.target.value)} inputClassName="tabular" />
              </div>
            )}
          </div>
          {org.departments.length === 0 && (
            <p className="flex items-start gap-2 rounded-xl bg-surface-2 px-3.5 py-3 text-[13.5px] text-ink-2">
              <Building2 aria-hidden className="mt-0.5 size-4 shrink-0" />
              Departments and designations come from the Organisation page.
            </p>
          )}
        </section>
        {roleChoices.data && (
          <section className="flex flex-col gap-3 border-t border-line pt-5">
            <div>
              <h3 className="text-[13px] font-bold text-ink-3">Role</h3>
              <p className="mt-1 text-[13.5px] text-ink-2">
                {existing
                  ? 'What they can see and do. Only the System Admin can change this after you add them.'
                  : 'What they can see and do once they’re active. You can change it until onboarding is complete; after that, only the System Admin can.'}
              </p>
            </div>
            <RolePicker roles={roleChoices.data} value={roles} onChange={(r) => { setRoles(r); setRolesError(undefined) }} error={rolesError} />
          </section>
        )}
      </form>
    </Drawer>
  )
}
