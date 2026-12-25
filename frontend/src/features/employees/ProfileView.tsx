import { useRef, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Briefcase, Check, ChevronDown, ClipboardCheck, Clock, Download, Eye, EyeOff, FileText, History, IdCard, ImageIcon, Landmark, Mail, MapPin, Pencil, Phone, Plus,
  ShieldAlert, Trash2, Upload, UserRound,
} from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'

import * as empApi from '@/api/employees'
import { ApiError, downloadFile } from '@/api/client'
import * as onbApi from '@/api/onboarding'
import type { DocumentRequest, EmergencyContact, EmployeeDetail, EmployeeDocument, Gender } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, Drawer, EmployeeIdBadge, EmptyState, Listbox, Menu, Segmented, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { FileViewer, type ViewedFile } from '@/components/FileViewer'
import { ExitPanel, useExitActions } from '@/features/offboarding/Offboarding'
import { useToast } from '@/components/toast'
import { formatMobileInput, validateMobile } from '@/lib/forms'
import { timeAgo } from '@/lib/format'
import { DOCUMENT_CATEGORIES, EMPLOYMENT_TYPES, GENDERS, ONBOARDING_STATUS, formatBytes, formatDate } from '@/lib/labels'
import { OrgSelect, useOrgLists } from './EmployeesPage'
import { InviteActions, InviteStatus } from '@/features/onboarding/InviteActions'
import { ShiftSelect } from '@/features/attendance/ShiftSelect'

type Tab = 'overview' | 'documents' | 'history'
type Section = 'employment' | 'contact' | 'personal' | 'address' | 'emergency' | 'bank'


export function ProfileSkeleton() {
  return (
    <div className="flex flex-col gap-6">
      <Skeleton className="h-40 rounded-2xl" />
      <div className="grid gap-6 lg:grid-cols-2">
        <Skeleton className="h-56 rounded-2xl" />
        <Skeleton className="h-56 rounded-2xl" />
      </div>
    </div>
  )
}

export function ProfileView({ emp, back }: { emp: EmployeeDetail; back?: ReactNode }) {
  const v = emp.viewer
  const [params] = useSearchParams()
  const [tab, setTab] = useState<Tab>(params.get('tab') === 'documents' && v.can_view_documents ? 'documents' : 'overview')
  const [editing, setEditing] = useState<Section | null>(null)
  const isSelf = v.relation === 'self'
  const exit = useExitActions(emp)
  const actions = [...exit.items]
  const tabs: { value: Tab; label: string }[] = [{ value: 'overview', label: 'Overview' }]
  if (v.can_view_documents) tabs.push({ value: 'documents', label: 'Documents' })
  if (v.can_view_history) tabs.push({ value: 'history', label: 'Change history' })

  return (
    <div className="flex flex-col gap-6">
      {back}
      <Card className="p-6 sm:p-7">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
          <Avatar name={emp.full_name} seed={emp.employee_id} size={76} self={isSelf} />
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-[26px] leading-tight font-bold tracking-[-0.02em]">{emp.full_name}</h1>
              {emp.employment_status === 'exited' ? <StatusPill tone="neutral">Left{emp.date_of_exit ? ` ${formatDate(emp.date_of_exit)}` : ''}</StatusPill>
                : emp.date_of_exit ? <StatusPill tone="attention">Leaving {formatDate(emp.date_of_exit)}</StatusPill> : <StatusPill tone="good">Active</StatusPill>}
              {isSelf && <Tag>You</Tag>}
            </div>
            <p className="mt-1 text-[15px] text-ink-2">
              {[emp.designation?.name, emp.department?.name].filter(Boolean).join(' in ') || 'No designation or department yet'}
            </p>
            <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[14px] text-ink-2">
              {(emp.work_email ?? emp.personal_email) && <span className="flex items-center gap-1.5"><Mail aria-hidden className="size-4 text-ink-3" />{emp.work_email ?? emp.personal_email}</span>}
              {emp.mobile && <span className="tabular flex items-center gap-1.5"><Phone aria-hidden className="size-4 text-ink-3" />{emp.mobile}</span>}
            </div>
          </div>
          <div className="flex items-center gap-3 sm:flex-col sm:items-end">
            <EmployeeIdBadge id={emp.employee_id} />
            {actions.length > 0 && (
              <Menu label="Actions" items={actions} trigger={(props) => (
                <Button {...props} variant="secondary" size="sm">Actions <ChevronDown aria-hidden className="size-4" /></Button>
              )} />
            )}
          </div>
        </div>
        {tabs.length > 1 && (
          <div className="mt-6 border-t border-line pt-5">
            <Segmented<Tab> label="Profile sections" value={tab} onChange={setTab} options={tabs} />
          </div>
        )}
      </Card>

      {v.relation === 'hr' && <OnboardingStrip emp={emp} />}
      {v.relation === 'hr' && <InviteStrip emp={emp} />}
      <ExitPanel emp={emp} />

      {tab === 'overview' && <Overview emp={emp} onEdit={setEditing} />}
      {tab === 'documents' && <DocumentsTab emp={emp} />}
      {tab === 'history' && <HistoryTab emp={emp} />}

      <EditDrawer emp={emp} section={editing} onClose={() => setEditing(null)} />
      {exit.dialogs}
    </div>
  )
}

/* ---------------------------------------------------------------- overview */

function InfoCard({ icon: Icon, title, onEdit, children, note }: { icon: typeof Briefcase; title: string; onEdit?: () => void; children: ReactNode; note?: string }) {
  return (
    <Card className="p-6">
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="flex items-center gap-2.5 text-[16px] font-bold tracking-[-0.01em]">
          <span className="flex size-8 items-center justify-center rounded-lg bg-brand-soft text-brand-ink"><Icon aria-hidden className="size-4" /></span>
          {title}
        </h2>
        {onEdit && <Button variant="ghost" size="sm" onClick={onEdit}><Pencil aria-hidden className="size-3.5" /> Edit</Button>}
      </div>
      {children}
      {note && <p className="mt-4 text-[13px] text-ink-3">{note}</p>}
    </Card>
  )
}

function Fields({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid gap-x-6 gap-y-3.5 sm:grid-cols-2">
      {rows.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-[13px] font-medium text-ink-3">{label}</dt>
          <dd className="mt-0.5 truncate font-medium">{value ?? <span className="text-ink-3">Not added</span>}</dd>
        </div>
      ))}
    </dl>
  )
}

/** A masked value (PAN, bank account) with an optional, logged "show full value" button. */
function SecretValue({ masked, canReveal, reveal, what }: { masked: string; canReveal: boolean; reveal: () => Promise<string | null>; what: string }) {
  const [shown, setShown] = useState<string | null>(null)
  const run = useMutation({ mutationFn: reveal, onSuccess: (v) => setShown(v) })
  return (
    <span className="flex items-center gap-2">
      <span className="tabular tracking-[0.06em]">{shown ?? masked}</span>
      {canReveal && (
        <button
          type="button"
          onClick={() => (shown ? setShown(null) : run.mutate())}
          className="rounded-md p-1 text-ink-3 hover:bg-surface-2 hover:text-ink"
          aria-label={shown ? `Hide ${what}` : `Show full ${what} (this is logged)`}
          title={shown ? `Hide ${what}` : `Show full ${what}. This is recorded in the change history.`}
        >
          {shown ? <EyeOff aria-hidden className="size-4" /> : <Eye aria-hidden className="size-4" />}
        </button>
      )}
    </span>
  )
}

function Overview({ emp, onEdit }: { emp: EmployeeDetail; onEdit: (s: Section) => void }) {
  const v = emp.viewer
  const isSelf = v.relation === 'self'
  const a = emp.address
  const hasAddress = !!a && !!(a.address_line1 || a.address_line2 || a.city || a.state || a.postal_code)
  const addressText = hasAddress
    ? [a.address_line1, a.address_line2, [a.city, a.state].filter(Boolean).join(', '), [a.postal_code, a.country].filter(Boolean).join(', ')]
        .filter(Boolean).join('\n')
    : null

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <InfoCard icon={Briefcase} title="Employment" onEdit={v.can_edit_employment ? () => onEdit('employment') : undefined}
        note={isSelf ? 'To change these, contact HR.' : undefined}>
        <Fields rows={[
          ['Designation', emp.designation?.name],
          ['Department', emp.department?.name],
          ['Employment type', emp.employment_type ? EMPLOYMENT_TYPES[emp.employment_type] : null],
          ['Reporting manager', emp.reporting_manager ? `${emp.reporting_manager.full_name} (${emp.reporting_manager.employee_id})` : 'None'],
          // "Joining" until the date arrives (20 Nov 2026); compared as YYYY-MM-DD in local time.
          [emp.date_of_joining && emp.date_of_joining > new Date().toLocaleDateString('en-CA') ? 'Joining' : 'Joined',
            emp.date_of_joining ? formatDate(emp.date_of_joining) : null],
          emp.previous_employee ? ['Previously employed', (
            <Link to={`/hr/employees/${emp.previous_employee.id}`} className="font-semibold text-brand hover:underline">
              {emp.previous_employee.employee_id} ({emp.previous_employee.date_of_joining ? formatDate(emp.previous_employee.date_of_joining) : '—'} – {emp.previous_employee.date_of_exit ? formatDate(emp.previous_employee.date_of_exit) : '—'})
            </Link>
          )] : ['Previously employed', null],
          ['Probation ends', emp.probation_end_date ? formatDate(emp.probation_end_date) : null],
          ['Experience', emp.is_fresher ? 'Fresher' : (emp.experience_years != null || emp.experience_months != null)
            ? `${emp.experience_years ?? 0} yr ${emp.experience_months ?? 0} mo`
            : null],
          ['Shift', emp.shift ? emp.shift.name : 'Default shift'],
        ]} />
      </InfoCard>

      <InfoCard icon={Mail} title="Contact" onEdit={v.can_edit_contact ? () => onEdit('contact') : undefined}>
        <Fields rows={[
          ['Work email', emp.work_email],
          // Not sent to managers and others (25 Nov 2026), so the row is left out rather than shown as "not added".
          ...(emp.personal_email !== null ? [['Personal email', emp.personal_email] as [string, ReactNode]] : []),
          ['Mobile', emp.mobile ? <span className="tabular">{emp.mobile}</span> : null],
        ]} />
      </InfoCard>

      {(
        <InfoCard icon={IdCard} title="Personal details" onEdit={v.can_edit_personal ? () => onEdit('personal') : undefined}
          note={isSelf && !v.can_edit_personal ? 'Something wrong here? Ask HR to correct it.' : undefined}>
          <Fields rows={[
            ['Date of birth', emp.date_of_birth ? formatDate(emp.date_of_birth) : null],
            ['Gender', emp.gender ? GENDERS[emp.gender] : null],
            ['PAN', emp.pan_masked ? <SecretValue masked={emp.pan_masked} canReveal={v.can_reveal_pan} what="PAN" reveal={async () => (await empApi.revealPan(emp.id)).pan} /> : null],
          ]} />
        </InfoCard>
      )}

      {(
        <InfoCard icon={Landmark} title="Bank details" onEdit={v.can_edit_personal ? () => onEdit('bank') : undefined}
          note={isSelf ? 'Used for your salary. To change it, contact HR.' : undefined}>
          <Fields rows={[
            ['Account number', emp.bank_account_masked
              ? <SecretValue masked={emp.bank_account_masked} canReveal={v.can_reveal_bank} what="account number" reveal={async () => (await empApi.revealBankAccount(emp.id)).account_number} />
              : null],
            ['IFSC', emp.bank_ifsc ? <span className="tabular">{emp.bank_ifsc}</span> : null],
            ['Bank', emp.bank_name],
          ]} />
        </InfoCard>
      )}

      {(
        <InfoCard icon={MapPin} title="Address" onEdit={v.can_edit_contact ? () => onEdit('address') : undefined}>
          {addressText ? <p className="font-medium whitespace-pre-line">{addressText}</p> : <p className="text-ink-3">No address added yet.</p>}
        </InfoCard>
      )}

      {(
        <InfoCard icon={ShieldAlert} title="Emergency contacts" onEdit={v.can_edit_emergency ? () => onEdit('emergency') : undefined}>
          {emp.emergency_contacts?.length ? (
            <ul className="flex flex-col gap-3">
              {emp.emergency_contacts.map((c, i) => (
                <li key={i} className="flex items-center gap-3">
                  <Avatar name={c.name} size={32} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">{c.name}</p>
                    <p className="text-[13px] text-ink-3">{c.relationship}</p>
                  </div>
                  <a href={`tel:${c.phone}`} className="tabular text-[14px] font-medium text-brand hover:underline">{c.phone}</a>
                </li>
              ))}
            </ul>
          ) : <p className="text-ink-3">{isSelf ? 'Add someone HR can call in an emergency.' : 'None added yet.'}</p>}
        </InfoCard>
      )}

    </div>
  )
}

/* ---------------------------------------------------------------- editing */

function useSave(emp: EmployeeDetail) {
  const qc = useQueryClient()
  return async (updated: EmployeeDetail) => {
    qc.setQueryData(['employee', emp.id], updated)
    if (emp.viewer.relation === 'self') qc.setQueryData(['me-profile'], updated)
    await qc.invalidateQueries({ queryKey: ['employees'] })
    await qc.invalidateQueries({ queryKey: ['org'] })
  }
}

const SECTION_TITLES: Record<Section, string> = {
  employment: 'Edit employment',
  contact: 'Edit contact details',
  personal: 'Edit personal details',
  address: 'Edit address',
  emergency: 'Edit emergency contacts',
  bank: 'Edit bank details',
}

function EditDrawer({ emp, section, onClose }: { emp: EmployeeDetail; section: Section | null; onClose: () => void }) {
  if (!section) return <Drawer open={false} onClose={onClose} title=""><span /></Drawer>
  return <EditDrawerOpen key={section} emp={emp} section={section} onClose={onClose} />
}

function EditDrawerOpen({ emp, section, onClose }: { emp: EmployeeDetail; section: Section; onClose: () => void }) {
  const toast = useToast()
  const save = useSave(emp)
  const isSelf = emp.viewer.relation === 'self'
  const hrEdit = emp.viewer.can_edit_personal // HR with write access
  const org = useOrgLists(true)
  const managers = useQuery({ queryKey: ['employees', 'managers'], queryFn: empApi.listManagers, enabled: section === 'employment' })
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const initial: Record<string, string> = {
    department_id: emp.department?.id ?? '', designation_id: emp.designation?.id ?? '',
    shift_id: emp.shift?.id ?? '', employment_type: emp.employment_type ?? 'full_time', date_of_joining: emp.date_of_joining ?? '',
    reporting_manager_id: emp.reporting_manager?.id ?? '',
    full_name: emp.full_name, personal_email: emp.personal_email ?? '', work_email: emp.work_email ?? '', mobile: emp.mobile ?? '',
    date_of_birth: emp.date_of_birth ?? '', gender: emp.gender ?? '', pan: '',
    address_line1: emp.address?.address_line1 ?? '', address_line2: emp.address?.address_line2 ?? '', city: emp.address?.city ?? '',
    state: emp.address?.state ?? '', postal_code: emp.address?.postal_code ?? '', country: emp.address?.country ?? 'India',
    bank_account_number: '', bank_ifsc: emp.bank_ifsc ?? '', bank_name: emp.bank_name ?? '',
  }
  const [values, setValues] = useState(initial)
  const [contacts, setContacts] = useState<EmergencyContact[]>(emp.emergency_contacts?.length ? emp.emergency_contacts : [{ name: '', relationship: '', phone: '' }])
  const set = (k: string) => (e: { target: { value: string } }) => {
    const val = k === 'mobile' ? formatMobileInput(e.target.value) : e.target.value
    setValues((v) => ({ ...v, [k]: val }))
  }
  const field = (k: string, label: string, props: Omit<React.ComponentProps<typeof TextField>, 'label' | 'value' | 'onChange'> = {}) => (
    <TextField label={label} value={values[k]} onChange={set(k)} error={errors[k]} {...props} />
  )

  const FIELDS: Record<Exclude<Section, 'emergency'>, string[]> = {
    employment: ['designation_id', 'department_id', 'shift_id', 'employment_type', 'date_of_joining', 'reporting_manager_id'],
    contact: isSelf && !hrEdit ? ['mobile'] : ['work_email', 'personal_email', 'mobile'],
    personal: ['full_name', 'date_of_birth', 'gender', 'pan'],
    address: ['address_line1', 'address_line2', 'city', 'state', 'postal_code', 'country'],
    bank: ['bank_account_number', 'bank_ifsc', 'bank_name'],
  }

  const submit = async () => {
    setErrors({})
    setFormError(null)
    if (section === 'contact' && values.mobile) {
      const err = validateMobile(values.mobile, false)
      if (err) { setErrors({ mobile: err }); return }
    }
    if (section === 'emergency') {
      const fieldErrors: Record<string, string> = {}
      contacts.forEach((c, i) => {
        if (c.phone) {
          const err = validateMobile(c.phone, false)
          if (err) fieldErrors[`contacts.${i}.phone`] = err
        }
      })
      if (Object.keys(fieldErrors).length) { setErrors(fieldErrors); return }
    }
    setBusy(true)
    try {
      let updated: EmployeeDetail
      if (section === 'emergency') {
        const filled = contacts.filter((c) => c.name.trim() || c.phone.trim() || c.relationship.trim())
        updated = await empApi.setEmergencyContacts(emp.id, filled)
      } else {
        const body: Record<string, unknown> = {}
        for (const k of FIELDS[section]) {
          if ((k === 'pan' || k === 'bank_account_number') && !values[k].trim()) continue // blank means "keep the current value"
          if (values[k] !== initial[k]) body[k] = values[k] === '' ? null : values[k]
        }
        if (Object.keys(body).length === 0) { onClose(); return }
        updated = isSelf && !hrEdit ? await empApi.updateMyProfile(body) : await empApi.updateEmployee(emp.id, body)
      }
      await save(updated)
      toast('good', 'Saved.')
      onClose()
    } catch (err) {
      if (err instanceof ApiError) {
        const details = { ...err.details }
        // Emergency contact errors come back as contacts.0.phone etc.
        setErrors(details)
        const placed = Object.keys(details).some((k) => FIELDS[section as keyof typeof FIELDS]?.includes(k) || k.startsWith('contacts'))
        setFormError(placed ? null : err.message)
      } else setFormError('Something went wrong. Try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Drawer
      open
      onClose={onClose}
      title={SECTION_TITLES[section]}
      description={`${emp.full_name} (${emp.employee_id})`}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button busy={busy} onClick={submit}>Save changes</Button></>}
    >
      <form onSubmit={(e) => { e.preventDefault(); submit() }} noValidate className="flex flex-col gap-4">
        {formError && <Banner kind="bad">{formError}</Banner>}

        {section === 'employment' && (
          <>
            <OrgSelect label="Designation" items={org.designations} value={values.designation_id} onChange={set('designation_id')} error={errors.designation_id} />
            <OrgSelect label="Department" items={org.departments} value={values.department_id} onChange={set('department_id')} error={errors.department_id} />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="ed-manager" className="text-[13.5px] font-semibold">Reporting manager</label>
              <Listbox
                id="ed-manager"
                label="Reporting manager"
                value={values.reporting_manager_id}
                onChange={(val) => setValues((v) => ({ ...v, reporting_manager_id: val }))}
                options={[
                  { value: '', label: 'No manager (HR decides alone)' },
                  ...(managers.data?.filter((m) => m.id !== emp.id).map((m) => ({
                    value: m.id,
                    label: `${m.full_name} (${m.employee_id})${m.designation ? ` - ${m.designation}` : ''}`,
                  })) ?? []),
                ]}
              />
              <p className="text-[12.5px] text-ink-3">Managers approve leave, timesheets, and attendance requests first.</p>
            </div>
            <ShiftSelect value={values.shift_id} onChange={set('shift_id')} error={errors.shift_id} />
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="flex flex-col gap-1.5">
                <label htmlFor="ed-type" className="text-[13.5px] font-semibold">Employment type</label>
                <select id="ed-type" value={values.employment_type} onChange={set('employment_type')} className="h-11 rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
                  {Object.entries(EMPLOYMENT_TYPES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
              </div>
              {field('date_of_joining', 'Joining date', { type: 'date' })}
            </div>
          </>
        )}

        {section === 'contact' && (
          <>
            {FIELDS.contact.includes('work_email') && field('work_email', 'Work email', { type: 'email' })}
            {FIELDS.contact.includes('personal_email') && field('personal_email', 'Personal email', { type: 'email', hint: 'Sign-in emails and password resets go here.' })}
            {field('mobile', 'Mobile', {
              type: 'tel', autoFocus: true, maxLength: 17,
            })}
            {isSelf && !hrEdit && <p className="text-[13.5px] text-ink-3">To change your email addresses, contact HR.</p>}
          </>
        )}

        {section === 'personal' && (
          <>
            {field('full_name', 'Full name')}
            <div className="grid gap-4 sm:grid-cols-2">
              {field('date_of_birth', 'Date of birth', { type: 'date' })}
              <div className="flex flex-col gap-1.5">
                <label htmlFor="ed-gender" className="text-[13.5px] font-semibold">Gender</label>
                <select id="ed-gender" value={values.gender} onChange={set('gender')} className="h-11 rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
                  <option value="">Not set</option>
                  {(Object.entries(GENDERS) as [Gender, string][]).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
              </div>
            </div>
            {field('pan', emp.pan_masked ? `PAN (current ${emp.pan_masked})` : 'PAN', {
              placeholder: 'ABCDE1234F', autoComplete: 'off', inputClassName: 'tabular uppercase tracking-[0.06em]',
              hint: emp.pan_masked ? 'Leave empty to keep the current PAN. Stored encrypted.' : 'Stored encrypted. Only HR and the employee can see it.',
            })}
          </>
        )}

        {section === 'address' && (
          <>
            {field('address_line1', 'Address line 1', { autoFocus: true, autoComplete: 'address-line1' })}
            {field('address_line2', 'Address line 2 (optional)', { autoComplete: 'address-line2' })}
            <div className="grid gap-4 sm:grid-cols-2">
              {field('city', 'City', { autoComplete: 'address-level2' })}
              {field('state', 'State', { autoComplete: 'address-level1' })}
              {field('postal_code', 'PIN code', { inputMode: 'numeric', autoComplete: 'postal-code' })}
              {field('country', 'Country', { autoComplete: 'country-name' })}
            </div>
          </>
        )}

        {section === 'bank' && (
          <>
            {field('bank_account_number', emp.bank_account_masked ? `Account number (current ${emp.bank_account_masked})` : 'Account number', {
              inputMode: 'numeric', autoComplete: 'off', inputClassName: 'tabular',
              hint: emp.bank_account_masked ? 'Leave empty to keep the current number. Stored encrypted.' : 'Stored encrypted.',
            })}
            <div className="grid gap-4 sm:grid-cols-2">
              {field('bank_ifsc', 'IFSC', { placeholder: 'HDFC0001234', inputClassName: 'tabular uppercase' })}
              {field('bank_name', 'Bank name')}
            </div>
          </>
        )}

        {section === 'emergency' && (
          <>
            <p className="text-[14px] text-ink-2">Up to three people HR can contact in an emergency.</p>
            {contacts.map((c, i) => (
              <fieldset key={i} className="flex flex-col gap-3 rounded-xl border border-line p-4">
                <div className="flex items-center justify-between">
                  <legend className="text-[13.5px] font-bold">Contact {i + 1}</legend>
                  <Button variant="danger-ghost" size="sm" onClick={() => setContacts((cs) => cs.filter((_, j) => j !== i))} aria-label={`Remove contact ${i + 1}`}>
                    <Trash2 aria-hidden className="size-3.5" /> Remove
                  </Button>
                </div>
                <TextField label="Name" value={c.name} error={errors[`contacts.${i}.name`]}
                  onChange={(e) => setContacts((cs) => cs.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
                <div className="grid gap-3 sm:grid-cols-2">
                  <TextField label="Relationship" placeholder="e.g. Mother" value={c.relationship} error={errors[`contacts.${i}.relationship`]}
                    onChange={(e) => setContacts((cs) => cs.map((x, j) => (j === i ? { ...x, relationship: e.target.value } : x)))} />
                  <TextField label="Phone" type="tel" maxLength={17} value={c.phone} error={errors[`contacts.${i}.phone`]}
                    onChange={(e) => setContacts((cs) => cs.map((x, j) => (j === i ? { ...x, phone: formatMobileInput(e.target.value) } : x)))} />
                </div>
              </fieldset>
            ))}
            {contacts.length < 3 && (
              <Button variant="secondary" onClick={() => setContacts((cs) => [...cs, { name: '', relationship: '', phone: '' }])}>
                <Plus aria-hidden className="size-4" /> Add a contact
              </Button>
            )}
          </>
        )}
        <button type="submit" hidden />
      </form>
    </Drawer>
  )
}

/* ---------------------------------------------------------------- documents */

function DocIcon({ type }: { type: string }) {
  const Icon = type.startsWith('image/') ? ImageIcon : FileText
  return <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-surface-2 text-ink-2"><Icon aria-hidden className="size-5" /></span>
}

/**
 * Documents (15 Dec 2026). HR views but never downloads, and doesn't upload for the employee: to replace a document HR
 * deletes it (with a reason) and the employee is asked for a new one; HR can also ask for one never uploaded. The
 * employee uploads against HR's request and can view and download their own files. Letters issued by the company
 * (offer letter, signed offer, relieving letter) can't be deleted.
 */
export function DocumentsTab({ emp }: { emp: EmployeeDetail }) {
  const toast = useToast()
  const qc = useQueryClient()
  const isHr = emp.viewer.can_manage_documents
  const isSelf = emp.viewer.relation === 'self'
  const first = emp.full_name.split(' ')[0]
  const docs = useQuery({ queryKey: ['documents', emp.id], queryFn: () => empApi.listDocuments(emp.id) })
  const reqs = useQuery({ queryKey: ['doc-requests', emp.id], queryFn: () => empApi.listRequests(emp.id) })
  const [viewing, setViewing] = useState<ViewedFile | null>(null)
  const [removing, setRemoving] = useState<EmployeeDocument | null>(null)
  const [reason, setReason] = useState('')
  const [asking, setAsking] = useState(false)
  const [rejecting, setRejecting] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const refresh = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ['documents', emp.id] }),
      qc.invalidateQueries({ queryKey: ['doc-requests'] }),
      qc.invalidateQueries({ queryKey: ['dashboard'] }),
    ])
  }
  const fail = (e: unknown) => toast('bad', e instanceof ApiError ? e.message : 'That didn’t work. Try again.')
  const remove = useMutation({
    mutationFn: (d: EmployeeDocument) => empApi.removeDocument(emp.id, d.id, reason.trim()),
    onSuccess: async () => { await refresh(); setRemoving(null); setReason(''); toast('good', `Deleted. ${first} has been asked to upload a new one.`) },
    onError: fail,
  })
  const cancel = useMutation({
    mutationFn: (rid: string) => empApi.cancelRequest(emp.id, rid),
    onSuccess: async () => { await refresh(); toast('good', 'Request cancelled.') },
    onError: fail,
  })
  const review = useMutation({
    mutationFn: ({ rid, status }: { rid: string; status: 'verified' | 'rejected' }) => empApi.reviewUpload(emp.id, rid, status, note.trim()),
    onSuccess: async (_, v) => {
      await refresh()
      setRejecting(null)
      setNote('')
      toast('good', v.status === 'verified' ? 'Verified.' : `Rejected. ${first} has been asked to upload it again.`)
    },
    onError: fail,
  })
  const view = (d: EmployeeDocument) =>
    setViewing({ title: d.title, filename: d.original_filename, path: empApi.viewDocumentPath(emp.id, d.id), canDownload: isSelf })
  const open = reqs.data ?? []

  return (
    <Card>
      <div className="flex items-center justify-between gap-3 border-b border-line px-6 py-4">
        <div>
          <h2 className="text-[16px] font-bold">Documents</h2>
          <p className="text-[13.5px] text-ink-3">
            {isHr ? `Only HR and ${first} can open them. To replace one, delete it and ${first} will be asked for a new one.`
              : 'Your documents on file. When HR asks for one, upload it here.'}
          </p>
        </div>
        {isHr && <Button onClick={() => setAsking(true)}><Plus aria-hidden className="size-4" /> Request a document</Button>}
      </div>

      {open.length > 0 && (
        <ul className="divide-y divide-line border-b border-line bg-attention-soft/40">
          {open.map((r) => isSelf
            ? <MyRequestRow key={r.id} req={r} onDone={refresh} />
            : (
              <li key={r.id} className="flex flex-wrap items-center gap-3 px-6 py-3.5">
                <Clock aria-hidden className="size-5 text-attention" />
                <div className="min-w-0 flex-1">
                  <p className="font-semibold">{r.status === 'open' ? `Waiting for ${first}: ${r.title}` : `${first} uploaded a new ${r.title}. Verify or reject it below.`}</p>
                  <p className="text-[13px] text-ink-3">Reason: {r.reason}. Asked {timeAgo(r.requested_at)}.</p>
                </div>
                {isHr && r.status === 'open' && (
                  <Button size="sm" variant="secondary" busy={cancel.isPending && cancel.variables === r.id} onClick={() => cancel.mutate(r.id)}>Cancel request</Button>
                )}
              </li>
            ))}
        </ul>
      )}

      {docs.isPending ? (
        <div className="flex flex-col gap-3 p-6">{[0, 1].map((i) => <Skeleton key={i} className="h-14" />)}</div>
      ) : docs.isError ? (
        <div className="p-6"><Banner kind="bad">{docs.error instanceof ApiError ? docs.error.message : 'Couldn’t load documents.'}</Banner></div>
      ) : docs.data.length === 0 ? (
        <EmptyState icon={FileText} title="No documents yet" action={isHr && <Button variant="secondary" onClick={() => setAsking(true)}>Request a document</Button>}>
          ID proof, certificates and letters appear here.
        </EmptyState>
      ) : (
        <ul className="divide-y divide-line">
          {docs.data.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-4 px-6 py-4">
              <DocIcon type={d.content_type} />
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 font-semibold">
                  <span className="truncate">{d.title}</span>
                  {d.review_status === 'pending' && <StatusPill tone="attention">Awaiting review</StatusPill>}
                  {d.review_status === 'verified' && <StatusPill tone="good">Verified</StatusPill>}
                  {d.review_status === 'rejected' && <StatusPill tone="bad">Rejected</StatusPill>}
                </p>
                {d.review_status === 'rejected' && d.review_note && <p className="text-[13px] text-bad">{d.review_note}</p>}
                <p className="text-[13px] text-ink-3">
                  {DOCUMENT_CATEGORIES[d.category]}, {formatBytes(d.size_bytes)}, added {timeAgo(d.uploaded_at)}{d.uploaded_by ? ` by ${d.uploaded_by}` : ''}
                </p>
              </div>
              <div className="flex flex-wrap gap-1">
                <Button variant="secondary" size="sm" onClick={() => view(d)}><Eye aria-hidden className="size-3.5" /> View</Button>
                {isSelf && (
                  <Button variant="secondary" size="sm" aria-label={`Download ${d.title}`}
                    onClick={() => downloadFile(empApi.downloadDocumentPath(emp.id, d.id), d.original_filename).catch(fail)}>
                    <Download aria-hidden className="size-3.5" /> Download
                  </Button>
                )}
                {isHr && d.request_id && (
                  <>
                    <Button size="sm" busy={review.isPending && review.variables?.status === 'verified'}
                      onClick={() => review.mutate({ rid: d.request_id!, status: 'verified' })}><Check aria-hidden className="size-3.5" /> Verify</Button>
                    <Button size="sm" variant="secondary" onClick={() => setRejecting(d.request_id)}>Reject</Button>
                  </>
                )}
                {isHr && !d.request_id && !d.system_letter && (
                  <Button variant="danger-ghost" size="icon" onClick={() => setRemoving(d)} aria-label={`Delete ${d.title}`}><Trash2 aria-hidden className="size-4" /></Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      <FileViewer file={viewing} onClose={() => setViewing(null)} />
      {isHr && <RequestDocumentDialog emp={emp} open={asking} onClose={() => setAsking(false)} onDone={refresh} />}
      <Dialog open={!!removing} onClose={() => { setRemoving(null); setReason('') }} title={`Delete ${removing?.title ?? 'this document'}?`}
        description={removing ? `This permanently deletes ${first}’s ${removing.title}. It can’t be recovered. ${first} will be emailed and asked to upload a new one.` : undefined}>
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (removing && reason.trim().length >= 3) remove.mutate(removing) }}>
          <TextField label={`Reason (${first} will see this)`} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500}
            placeholder="e.g. The scan is blurry" autoFocus />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => { setRemoving(null); setReason('') }}>Cancel</Button>
            <Button type="submit" variant="danger" busy={remove.isPending} disabled={reason.trim().length < 3}>OK, delete</Button>
          </div>
        </form>
      </Dialog>
      <Dialog open={!!rejecting} onClose={() => { setRejecting(null); setNote('') }} title="Reject this upload?"
        description={`The file is deleted and ${first} is asked to upload it again with your reason.`}>
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (rejecting && note.trim().length >= 3) review.mutate({ rid: rejecting, status: 'rejected' }) }}>
          <TextField label={`Reason (${first} will see this)`} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500}
            placeholder="e.g. This is the wrong card" autoFocus />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => { setRejecting(null); setNote('') }}>Cancel</Button>
            <Button type="submit" variant="danger" busy={review.isPending} disabled={note.trim().length < 3}>Reject</Button>
          </div>
        </form>
      </Dialog>
    </Card>
  )
}

/** HR asks for a document the employee never uploaded (15 Dec 2026). */
function RequestDocumentDialog({ emp, open, onClose, onDone }: { emp: EmployeeDetail; open: boolean; onClose: () => void; onDone: () => Promise<void> }) {
  const toast = useToast()
  const first = emp.full_name.split(' ')[0]
  const types = useQuery({ queryKey: ['document-types'], queryFn: onbApi.listTypes, enabled: open })
  const [typeId, setTypeId] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const choices = (types.data ?? []).filter((t) => t.is_active && t.category !== 'offer_letter' && t.category !== 'exit_letter')
  const close = () => { setTypeId(''); setReason(''); setError(null); onClose() }
  const ask = useMutation({
    mutationFn: () => empApi.requestDocument(emp.id, typeId, reason.trim()),
    onSuccess: async () => { await onDone(); toast('good', `${first} has been asked. They’ll get an email.`); close() },
    onError: (e) => setError(e instanceof ApiError ? e.message : 'That didn’t work. Try again.'),
  })
  return (
    <Dialog open={open} onClose={close} title="Request a document" description={`${first} gets an email and uploads it from their profile.`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => {
        e.preventDefault()
        if (!typeId) setError('Choose a document.')
        else if (reason.trim().length < 3) setError('Add a short reason.')
        else ask.mutate()
      }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <div className="flex flex-col gap-1.5">
          <label htmlFor="req-type" className="text-[13.5px] font-semibold">Document</label>
          <select id="req-type" value={typeId} onChange={(e) => { setTypeId(e.target.value); setError(null) }}
            className="h-11 rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
            <option value="">{types.isPending ? 'Loading…' : 'Choose a document'}</option>
            {choices.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </div>
        <TextField label={`Reason (${first} will see this)`} value={reason} onChange={(e) => { setReason(e.target.value); setError(null) }} maxLength={500}
          placeholder="e.g. We need it for payroll" />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={close}>Cancel</Button>
          <Button type="submit" busy={ask.isPending}>Send request</Button>
        </div>
      </form>
    </Dialog>
  )
}

/** The employee's side of a request: HR's reason and an Upload button (15 Dec 2026). */
export function MyRequestRow({ req, onDone }: { req: DocumentRequest; onDone: () => Promise<void> }) {
  const toast = useToast()
  const input = useRef<HTMLInputElement>(null)
  const upload = useMutation({
    mutationFn: (file: File) => empApi.uploadRequested(req.id, file),
    onSuccess: async () => { await onDone(); toast('good', 'Uploaded. HR will check it.') },
    onError: (e) => toast('bad', e instanceof ApiError ? (e.details.file ?? e.message) : 'Upload failed. Try again.'),
  })
  return (
    <li className="flex flex-wrap items-center gap-3 px-6 py-3.5">
      <Upload aria-hidden className="size-5 text-attention" />
      <div className="min-w-0 flex-1">
        <p className="font-semibold">{req.status === 'open' ? `HR asked you to upload your ${req.title}` : `${req.title} uploaded, waiting for HR to check`}</p>
        {req.status === 'open' && <p className="text-[13px] text-ink-3">HR’s reason: {req.reason}. PDF, JPG or PNG, up to 10 MB.</p>}
      </div>
      {req.status === 'open' && (
        <>
          <input ref={input} type="file" className="sr-only" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
            aria-label={`Upload ${req.title}`}
            onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = '' }} />
          <Button size="sm" busy={upload.isPending} onClick={() => input.current?.click()}><Upload aria-hidden className="size-3.5" /> Upload</Button>
        </>
      )}
    </li>
  )
}

/* ---------------------------------------------------------------- history */

const showValue = (v: string | null) => (v === null ? 'empty' : /^\d{4}-\d{2}-\d{2}$/.test(v) ? formatDate(v) : v)

function HistoryTab({ emp }: { emp: EmployeeDetail }) {
  const hist = useQuery({ queryKey: ['history', emp.id], queryFn: () => empApi.getHistory(emp.id) })
  return (
    <Card className="p-6">
      <h2 className="text-[16px] font-bold">Change history</h2>
      <p className="mb-4 text-[13.5px] text-ink-3">Every change to this record, who made it and when. Newest first.</p>
      {hist.isPending ? (
        <div className="flex flex-col gap-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}</div>
      ) : hist.isError ? (
        <Banner kind="bad">{hist.error instanceof ApiError ? hist.error.message : 'Couldn’t load the history.'}</Banner>
      ) : hist.data.items.length === 0 ? (
        <EmptyState icon={History} title="No changes recorded yet" />
      ) : (
        <ol className="relative ml-4 border-l border-line">
          {hist.data.items.map((h) => (
            <li key={h.id} className="relative py-3 pl-7">
              <span className="absolute top-3.5 -left-[13px] flex size-6 items-center justify-center rounded-full bg-surface-2 ring-4 ring-surface">
                <UserRound aria-hidden className="size-3.5 text-ink-2" />
              </span>
              <p className="text-[14.5px]">
                <span className="font-semibold">{h.note ?? (h.changes.length ? 'Updated' : h.action)}</span>
                <span className="text-ink-3"> by {h.actor_name ?? 'the system'}, {timeAgo(h.occurred_at)}</span>
              </p>
              {h.changes.length > 0 && (
                <ul className="mt-2 flex flex-col gap-1 rounded-xl bg-surface-2 px-3.5 py-2.5 text-[13.5px]">
                  {h.changes.map((c, i) => (
                    <li key={i} className="flex flex-wrap gap-x-2">
                      <span className="font-semibold">{c.field}</span>
                      <span className="text-ink-3 line-through">{showValue(c.before)}</span>
                      <span aria-hidden className="text-ink-3">to</span>
                      <span className="font-medium">{showValue(c.after)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ol>
      )}
    </Card>
  )
}

/* ---------------------------------------------------------------- onboarding (HR) */

/** Invite actions for someone who hasn't signed in yet, including staff added with "Already works here" (HR only, 5 Dec 2026). */
function InviteStrip({ emp }: { emp: EmployeeDetail }) {
  const qc = useQueryClient()
  const invite = emp.invite
  if (!invite || invite.signed_in || !invite.is_active || emp.employment_status !== 'active') return null
  if (emp.onboarding_status === 'cancelled') return null
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-surface-2 px-5 py-3.5">
      <Mail aria-hidden className="size-5 text-ink-2" />
      <p className="flex flex-1 flex-wrap items-center gap-2 font-medium">Hasn’t signed in yet <InviteStatus invite={invite} /></p>
      <InviteActions employeeId={emp.id} name={emp.full_name} email={emp.personal_email} invite={invite}
        onDone={async (v) => {
          qc.setQueryData(['employee', emp.id], v.employee)
          await qc.invalidateQueries({ queryKey: ['dashboard', 'hr'] })
        }} />
    </div>
  )
}

/** Onboarding status on a profile while it isn't finished (HR only). */
function OnboardingStrip({ emp }: { emp: EmployeeDetail }) {
  const status = ONBOARDING_STATUS[emp.onboarding_status]
  if (emp.onboarding_status === 'active') return null
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-2xl bg-brand-soft px-5 py-3.5">
      <ClipboardCheck aria-hidden className="size-5 text-brand-ink" />
      <p className="flex-1 font-medium">Onboarding: <span className="font-bold">{status.label}</span></p>
      {emp.viewer.can_manage_onboarding && (
        <Link to={`/hr/onboarding/${emp.id}`}><Button size="sm" variant="secondary">Open onboarding</Button></Link>
      )}
    </div>
  )
}
