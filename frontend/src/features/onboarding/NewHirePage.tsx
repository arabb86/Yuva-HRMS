import { useRef, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Check, CheckCircle2, ChevronLeft, ChevronRight, Download, Eye, FileText, IdCard, Landmark, LogOut, MapPin, PartyPopper, Plus,
  ShieldAlert, Signature, Trash2, Upload, type LucideIcon,
} from 'lucide-react'

import * as onbApi from '@/api/onboarding'
import { ApiError } from '@/api/client'
import type { DocumentRequirement, EmergencyContact, Gender, OnboardingView } from '@/api/types'
import { Banner, Button, Card, Skeleton, StatusPill, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { LogoMark } from '@/features/shell/AppShell'
import { cx } from '@/lib/cx'
import { formatDateTime } from '@/lib/format'
import { GENDERS, formatBytes, formatDate } from '@/lib/labels'

type StepKey = 'personal' | 'address' | 'emergency' | 'bank' | 'documents' | 'review'
const STEPS: { key: StepKey; label: string; icon: LucideIcon; covers: string[] }[] = [
  { key: 'personal', label: 'Personal details', icon: IdCard, covers: ['personal'] },
  { key: 'address', label: 'Contact and address', icon: MapPin, covers: ['contact', 'address'] },
  { key: 'emergency', label: 'Emergency contact', icon: ShieldAlert, covers: ['emergency'] },
  { key: 'bank', label: 'Bank details', icon: Landmark, covers: ['bank'] },
  { key: 'documents', label: 'Documents', icon: FileText, covers: ['documents'] },
  { key: 'review', label: 'Review and submit', icon: CheckCircle2, covers: [] },
]

function Frame({ children }: { children: ReactNode }) {
  const { signOut } = useAuth()
  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-30 border-b border-line bg-canvas/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-[1120px] items-center gap-3 px-4 sm:px-8">
          <LogoMark />
          <span className="text-[15.5px] font-bold tracking-[-0.01em]">YUVA HRMS</span>
          <div className="ml-auto flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={() => signOut()}><LogOut aria-hidden className="size-4" /> Sign out</Button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-[1120px] px-4 py-8 sm:px-8">{children}</main>
    </div>
  )
}

export function NewHirePage() {
  const q = useQuery({ queryKey: ['onboarding', 'me'], queryFn: onbApi.getMine })
  if (q.isPending) {
    return <Frame><Skeleton className="mb-6 h-28 rounded-2xl" /><Skeleton className="h-96 rounded-2xl" /></Frame>
  }
  if (q.isError) {
    return <Frame><Banner kind="bad" title="Couldn’t load your onboarding">{q.error instanceof ApiError ? q.error.message : 'Refresh to try again.'}</Banner></Frame>
  }
  const st = q.data.status
  return (
    <Frame>
      {st === 'submitted' ? <Submitted view={q.data} />
        : st === 'offer_released' ? <OfferToSign view={q.data} />
          : st === 'offer_signed' ? <OfferSent view={q.data} />
            : <Wizard view={q.data} />}
    </Frame>
  )
}

/* ---------------------------------------------------------------- the stepper */

function stepDone(view: OnboardingView, key: StepKey) {
  const step = STEPS.find((s) => s.key === key)!
  if (key === 'review') return false
  return step.covers.every((c) => view.checklist.find((i) => i.key === c)?.done)
}

function Wizard({ view }: { view: OnboardingView }) {
  const firstOpen = STEPS.find((s) => !stepDone(view, s.key))?.key ?? 'review'
  const [step, setStep] = useState<StepKey>(firstOpen)
  const index = STEPS.findIndex((s) => s.key === step)
  const go = (delta: number) => {
    const next = STEPS[Math.min(Math.max(index + delta, 0), STEPS.length - 1)].key
    setStep(next)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }
  const emp = view.employee
  const pct = Math.round((view.progress_done / view.progress_total) * 100)

  return (
    <>
      <Card className="mb-6 p-6 sm:p-7">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-end">
          <div className="flex-1">
            <p className="text-[14px] font-medium text-ink-3">
              {emp.date_of_joining ? `Joining on ${formatDate(emp.date_of_joining)}` : 'Welcome to YUVA Intelli AI Solutions'}
              {emp.designation && ` as ${emp.designation.name}`}
            </p>
            <h1 className="mt-1 text-[28px] leading-tight font-bold tracking-[-0.02em]">
              {view.flagged_at ? 'Please update your details' : `Welcome, ${emp.full_name.split(' ')[0]}`}
            </h1>
            <p className="mt-2 max-w-xl text-ink-2">
              Fill in each step and upload your documents. You can stop and come back any time: everything you save is kept.
              When it’s all done, send it to HR to verify.
            </p>
          </div>
          <div className="w-full sm:w-56">
            <div className="flex justify-between text-[13.5px] font-semibold"><span>Progress</span><span className="tabular">{view.progress_done} of {view.progress_total}</span></div>
            <div className="mt-2 h-2 overflow-hidden rounded-full bg-surface-3" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Onboarding progress">
              <div className="h-full rounded-full bg-brand transition-[width]" style={{ width: `${pct}%` }} />
            </div>
          </div>
        </div>
        {view.note && (
          <div className="mt-5">
            <Banner kind={view.status === 'returned' ? 'attention' : 'info'} title={view.status === 'returned' ? 'HR sent this back for changes' : 'A note from HR'}>
              {view.note}
            </Banner>
          </div>
        )}
      </Card>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[260px_minmax(0,1fr)]">
        <nav aria-label="Onboarding steps" className="min-w-0 lg:sticky lg:top-24 lg:self-start">
          <ol className="relative flex gap-2 overflow-x-auto pb-1 lg:flex-col lg:gap-1 lg:overflow-visible">
            {STEPS.map((s, i) => {
              const done = stepDone(view, s.key)
              const current = s.key === step
              return (
                <li key={s.key} className="shrink-0">
                  <button
                    type="button"
                    onClick={() => setStep(s.key)}
                    aria-current={current ? 'step' : undefined}
                    className={cx(
                      'flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-[14.5px] font-medium whitespace-nowrap transition-colors',
                      current ? 'bg-surface text-ink shadow-card' : 'text-ink-2 hover:bg-surface-2 hover:text-ink',
                    )}
                  >
                    <span className={cx(
                      'flex size-7 shrink-0 items-center justify-center rounded-full text-[12.5px] font-bold',
                      done ? 'bg-good text-white' : current ? 'bg-brand text-on-brand' : 'bg-surface-3 text-ink-3',
                    )}>
                      {done ? <Check aria-hidden className="size-4" strokeWidth={3} /> : i + 1}
                    </span>
                    {s.label}
                    {done && <span className="sr-only">(done)</span>}
                  </button>
                </li>
              )
            })}
          </ol>
        </nav>

        <div>
          {step === 'personal' && <PersonalStep view={view} onNext={() => go(1)} />}
          {step === 'address' && <AddressStep view={view} onNext={() => go(1)} onBack={() => go(-1)} />}
          {step === 'emergency' && <EmergencyStep view={view} onNext={() => go(1)} onBack={() => go(-1)} />}
          {step === 'bank' && <BankStep view={view} onNext={() => go(1)} onBack={() => go(-1)} />}
          {step === 'documents' && <DocumentsStep view={view} onNext={() => go(1)} onBack={() => go(-1)} />}
          {step === 'review' && <ReviewStep view={view} onBack={() => go(-1)} goTo={setStep} />}
        </div>
      </div>
    </>
  )
}

function StepCard({ title, description, children, footer }: { title: string; description?: string; children: ReactNode; footer: ReactNode }) {
  return (
    <Card>
      <div className="border-b border-line px-6 py-5">
        <h2 className="text-[19px] font-bold tracking-[-0.01em]">{title}</h2>
        {description && <p className="mt-1 text-[14px] text-ink-2">{description}</p>}
      </div>
      <div className="flex flex-col gap-4 px-6 py-6">{children}</div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-6 py-4">{footer}</div>
    </Card>
  )
}

const BackButton = ({ onBack }: { onBack?: () => void }) =>
  onBack ? <Button variant="ghost" onClick={onBack}><ChevronLeft aria-hidden className="size-4" /> Back</Button> : <span />

/** Shared save logic: send only changed fields, show field errors, move on when saved. */
function useStepForm(view: OnboardingView, initial: Record<string, string>, onNext: () => void) {
  const qc = useQueryClient()
  const [values, setValues] = useState(initial)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = {}
      for (const [k, v] of Object.entries(values)) if (v !== initial[k]) body[k] = v === '' ? null : v
      return Object.keys(body).length ? onbApi.saveMine(body) : Promise.resolve(view)
    },
    onMutate: () => { setErrors({}); setFormError(null) },
    onSuccess: (v) => { qc.setQueryData(['onboarding', 'me'], v); onNext() },
    onError: (e) => {
      if (e instanceof ApiError && Object.keys(e.details).length) setErrors(e.details)
      else setFormError(e instanceof ApiError ? e.message : 'Couldn’t save. Check your connection and try again.')
    },
  })
  const bind = (k: string) => ({
    value: values[k] ?? '',
    onChange: (e: { target: { value: string } }) => setValues((v) => ({ ...v, [k]: e.target.value })),
    error: errors[k],
  })
  return { values, setValues, bind, save, formError }
}

function PersonalStep({ view, onNext }: { view: OnboardingView; onNext: () => void }) {
  const e = view.employee
  const f = useStepForm(view, { date_of_birth: e.date_of_birth ?? '', gender: e.gender ?? '', pan: '' }, onNext)
  return (
    <StepCard title="Personal details" description="As they appear on your official documents."
      footer={<><span /><Button busy={f.save.isPending} onClick={() => f.save.mutate()}>Save and continue <ChevronRight aria-hidden className="size-4" /></Button></>}>
      {f.formError && <Banner kind="bad">{f.formError}</Banner>}
      <div className="rounded-xl bg-surface-2 px-4 py-3 text-[14px]">
        <p className="text-ink-3">Name on your record</p>
        <p className="font-semibold">{e.full_name}</p>
        <p className="mt-1 text-[13px] text-ink-3">If this is spelled wrong, tell HR.</p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Date of birth" type="date" autoFocus {...f.bind('date_of_birth')} />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="nh-gender" className="text-[13.5px] font-semibold">Gender (optional)</label>
          <select id="nh-gender" {...f.bind('gender')} className="h-11 rounded-[10px] border border-line-2 bg-surface px-3 text-[14.5px] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15">
            <option value="">Prefer not to say yet</option>
            {(Object.entries(GENDERS) as [Gender, string][]).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </div>
      </div>
      <TextField
        label={e.pan_masked ? `PAN (saved as ${e.pan_masked})` : 'PAN (optional)'}
        placeholder="ABCDE1234F" autoComplete="off" inputClassName="tabular uppercase tracking-[0.06em]"
        hint={e.pan_masked ? 'Leave empty to keep it. Type a new one to replace it.' : 'Stored encrypted. Only HR and you can see it.'}
        {...f.bind('pan')}
      />
    </StepCard>
  )
}

function AddressStep({ view, onNext, onBack }: { view: OnboardingView; onNext: () => void; onBack: () => void }) {
  const e = view.employee
  const a = e.address
  const f = useStepForm(view, {
    mobile: e.mobile ?? '', address_line1: a?.address_line1 ?? '', address_line2: a?.address_line2 ?? '', city: a?.city ?? '',
    state: a?.state ?? '', postal_code: a?.postal_code ?? '', country: a?.country ?? 'India',
  }, onNext)
  return (
    <StepCard title="Contact and address" description="Where you live now. HR uses this for official letters."
      footer={<><BackButton onBack={onBack} /><Button busy={f.save.isPending} onClick={() => f.save.mutate()}>Save and continue <ChevronRight aria-hidden className="size-4" /></Button></>}>
      {f.formError && <Banner kind="bad">{f.formError}</Banner>}
      <TextField label="Mobile number" type="tel" autoComplete="tel" autoFocus {...f.bind('mobile')} />
      <TextField label="Address line 1" autoComplete="address-line1" placeholder="House or flat number, street" {...f.bind('address_line1')} />
      <TextField label="Address line 2 (optional)" autoComplete="address-line2" placeholder="Area, landmark" {...f.bind('address_line2')} />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="City" autoComplete="address-level2" {...f.bind('city')} />
        <TextField label="State" autoComplete="address-level1" {...f.bind('state')} />
        <TextField label="PIN code" inputMode="numeric" autoComplete="postal-code" {...f.bind('postal_code')} />
        <TextField label="Country" autoComplete="country-name" {...f.bind('country')} />
      </div>
    </StepCard>
  )
}

function EmergencyStep({ view, onNext, onBack }: { view: OnboardingView; onNext: () => void; onBack: () => void }) {
  const qc = useQueryClient()
  const existing = view.employee.emergency_contacts ?? []
  const [contacts, setContacts] = useState<EmergencyContact[]>(existing.length ? existing : [{ name: '', relationship: '', phone: '' }])
  const [errors, setErrors] = useState<Record<string, string>>({})
  const save = useMutation({
    mutationFn: () => onbApi.saveMyContacts(contacts.filter((c) => c.name.trim() || c.phone.trim() || c.relationship.trim())),
    onMutate: () => setErrors({}),
    onSuccess: (v) => { qc.setQueryData(['onboarding', 'me'], v); onNext() },
    onError: (e) => setErrors(e instanceof ApiError ? e.details : {}),
  })
  const edit = (i: number, k: keyof EmergencyContact) => (e: { target: { value: string } }) =>
    setContacts((cs) => cs.map((c, j) => (j === i ? { ...c, [k]: e.target.value } : c)))
  return (
    <StepCard title="Emergency contact" description="Someone HR can call if something happens at work. Add up to three."
      footer={<><BackButton onBack={onBack} /><Button busy={save.isPending} onClick={() => save.mutate()}>Save and continue <ChevronRight aria-hidden className="size-4" /></Button></>}>
      {contacts.map((c, i) => (
        <fieldset key={i} className="flex flex-col gap-3 rounded-xl border border-line p-4">
          <div className="flex items-center justify-between">
            <legend className="text-[13.5px] font-bold">Contact {i + 1}</legend>
            {contacts.length > 1 && (
              <Button variant="danger-ghost" size="sm" onClick={() => setContacts((cs) => cs.filter((_, j) => j !== i))} aria-label={`Remove contact ${i + 1}`}>
                <Trash2 aria-hidden className="size-3.5" /> Remove
              </Button>
            )}
          </div>
          <TextField label="Name" value={c.name} onChange={edit(i, 'name')} error={errors[`contacts.${i}.name`]} />
          <div className="grid gap-3 sm:grid-cols-2">
            <TextField label="Relationship" placeholder="e.g. Mother" value={c.relationship} onChange={edit(i, 'relationship')} error={errors[`contacts.${i}.relationship`]} />
            <TextField label="Phone" type="tel" value={c.phone} onChange={edit(i, 'phone')} error={errors[`contacts.${i}.phone`]} />
          </div>
        </fieldset>
      ))}
      {contacts.length < 3 && (
        <Button variant="secondary" className="self-start" onClick={() => setContacts((cs) => [...cs, { name: '', relationship: '', phone: '' }])}>
          <Plus aria-hidden className="size-4" /> Add another contact
        </Button>
      )}
    </StepCard>
  )
}

function BankStep({ view, onNext, onBack }: { view: OnboardingView; onNext: () => void; onBack: () => void }) {
  const e = view.employee
  const f = useStepForm(view, { bank_account_number: '', bank_ifsc: e.bank_ifsc ?? '', bank_name: e.bank_name ?? '' }, onNext)
  return (
    <StepCard title="Bank details" description="The account your salary is paid into. It should be in your own name."
      footer={<><BackButton onBack={onBack} /><Button busy={f.save.isPending} onClick={() => f.save.mutate()}>Save and continue <ChevronRight aria-hidden className="size-4" /></Button></>}>
      {f.formError && <Banner kind="bad">{f.formError}</Banner>}
      <TextField
        label={e.bank_account_masked ? `Account number (saved as ${e.bank_account_masked})` : 'Account number'}
        inputMode="numeric" autoComplete="off" inputClassName="tabular" autoFocus
        hint={e.bank_account_masked ? 'Leave empty to keep it. Type a new one to replace it.' : 'Stored encrypted. Only HR and you can see it.'}
        {...f.bind('bank_account_number')}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="IFSC" placeholder="HDFC0001234" inputClassName="tabular uppercase" hint="11 characters, printed on your cheque book or passbook." {...f.bind('bank_ifsc')} />
        <TextField label="Bank name" placeholder="e.g. HDFC Bank" {...f.bind('bank_name')} />
      </div>
    </StepCard>
  )
}

/* ---------------------------------------------------------------- documents */

const REQ_PILL: Record<DocumentRequirement['status'], ReactNode> = {
  missing: null,
  pending: <StatusPill tone="attention">Awaiting review</StatusPill>,
  verified: <StatusPill tone="good">Verified</StatusPill>,
  rejected: <StatusPill tone="bad">Needs a new file</StatusPill>,
}

export function DocumentRow({ req, editable, onUpload, onRemove, onDownload, onView, busy }: {
  req: DocumentRequirement
  editable: boolean
  onUpload?: (file: File) => void
  onRemove?: (docId: string) => void
  onDownload: (docId: string) => void
  /** HR's review: open the file inside the page (19 Nov 2026). */
  onView?: (docId: string) => void
  busy?: boolean
}) {
  const input = useRef<HTMLInputElement>(null)
  const latestRejected = req.documents.find((d) => d.review_status === 'rejected')
  return (
    <li className="rounded-xl border border-line p-4">
      <div className="flex flex-wrap items-start gap-3">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-surface-2 text-ink-2"><FileText aria-hidden className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-2 font-semibold">
            {req.type.name}
            {req.type.is_mandatory ? <Tag>Required</Tag> : <span className="text-[13px] font-medium text-ink-3">Optional</span>}
            {REQ_PILL[req.status]}
          </p>
          {req.type.description && <p className="mt-0.5 text-[13.5px] text-ink-2">{req.type.description}</p>}
          {req.status === 'rejected' && latestRejected?.review_note && (
            <p className="mt-1.5 text-[13.5px] font-medium text-bad">HR: {latestRejected.review_note}</p>
          )}
        </div>
        {editable && onUpload && (
          <>
            <input ref={input} type="file" className="sr-only" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
              aria-label={`Upload ${req.type.name}`}
              onChange={(e) => { const file = e.target.files?.[0]; if (file) onUpload(file); e.target.value = '' }} />
            <Button size="sm" variant={req.status === 'missing' || req.status === 'rejected' ? 'primary' : 'secondary'} busy={busy}
              onClick={() => input.current?.click()}>
              <Upload aria-hidden className="size-3.5" /> {req.documents.length ? 'Upload another' : 'Upload'}
            </Button>
          </>
        )}
      </div>
      {req.documents.length > 0 && (
        <ul className="mt-3 flex flex-col gap-1.5 border-t border-line pt-3">
          {req.documents.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-2 text-[13.5px]">
              <span className={cx('min-w-0 flex-1 truncate', d.review_status === 'rejected' && 'text-ink-3 line-through')}>{d.original_filename}</span>
              <span className="text-ink-3">{formatBytes(d.size_bytes)}</span>
              {onView && <Button variant="ghost" size="sm" onClick={() => onView(d.id)}><Eye aria-hidden className="size-3.5" /> View</Button>}
              <Button variant="ghost" size="sm" onClick={() => onDownload(d.id)} aria-label={`Download ${d.original_filename}`}><Download aria-hidden className="size-3.5" /></Button>
              {editable && onRemove && d.review_status !== 'verified' && (
                <Button variant="danger-ghost" size="sm" onClick={() => onRemove(d.id)} aria-label={`Remove ${d.original_filename}`}><Trash2 aria-hidden className="size-3.5" /></Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}

function DocumentsStep({ view, onNext, onBack }: { view: OnboardingView; onNext: () => void; onBack: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [busyType, setBusyType] = useState<string | null>(null)
  const set = (v: OnboardingView) => qc.setQueryData(['onboarding', 'me'], v)
  const upload = useMutation({
    mutationFn: ({ file, typeId }: { file: File; typeId: string }) => { setBusyType(typeId); return onbApi.uploadMine(file, typeId) },
    onSuccess: (v) => { set(v); toast('good', 'Uploaded. HR will check it.') },
    onError: (e) => toast('bad', e instanceof ApiError ? (e.details.file ?? e.message) : 'Upload failed.'),
    onSettled: () => setBusyType(null),
  })
  const remove = useMutation({ mutationFn: onbApi.removeMine, onSuccess: (v) => { set(v); toast('good', 'Removed.') } })
  const all = view.requirements.flatMap((r) => r.documents)
  const download = async (id: string) => {
    const doc = all.find((d) => d.id === id)
    if (doc) try { await onbApi.downloadMine(doc) } catch { toast('bad', 'Download failed.') }
  }
  const required = view.requirements.filter((r) => r.type.is_mandatory)
  return (
    <StepCard
      title="Documents"
      description={`PDF, JPG or PNG, up to 10 MB each. ${required.length ? 'Required ones are marked; the rest help HR but are optional.' : 'All optional, but they help HR complete your record.'}`}
      footer={<><BackButton onBack={onBack} /><Button onClick={onNext}>Continue <ChevronRight aria-hidden className="size-4" /></Button></>}
    >
      {view.requirements.length === 0 ? (
        <p className="text-ink-2">HR hasn’t asked for any documents. You can continue.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {view.requirements.map((r) => (
            <DocumentRow key={r.type.id} req={r} editable={view.editable} busy={busyType === r.type.id}
              onUpload={(file) => upload.mutate({ file, typeId: r.type.id })} onRemove={(id) => remove.mutate(id)} onDownload={download} />
          ))}
        </ul>
      )}
    </StepCard>
  )
}

/* ---------------------------------------------------------------- review and submitted */

function ReviewStep({ view, onBack, goTo }: { view: OnboardingView; onBack: () => void; goTo: (s: StepKey) => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const submit = useMutation({
    mutationFn: onbApi.submitMine,
    onSuccess: (v) => { qc.setQueryData(['onboarding', 'me'], v); toast('good', 'Sent to HR. You’ll get an email when they’ve checked it.'); window.scrollTo({ top: 0 }) },
    onError: (e) => toast('bad', e instanceof ApiError ? e.message : 'Couldn’t submit.'),
  })
  const stepFor = (key: string): StepKey => (STEPS.find((s) => s.covers.includes(key))?.key ?? 'review')
  return (
    <StepCard title="Review and submit" description="Check everything is complete, then send it to HR. You can’t edit while HR is reviewing."
      footer={<><BackButton onBack={onBack} /><Button busy={submit.isPending} disabled={!view.can_submit} onClick={() => submit.mutate()}>Submit to HR</Button></>}>
      <ul className="flex flex-col divide-y divide-line rounded-xl border border-line">
        {view.checklist.map((i) => (
          <li key={i.key} className="flex items-start gap-3 px-4 py-3">
            {i.done
              ? <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-good" />
              : <span aria-hidden className="mt-0.5 size-5 shrink-0 rounded-full border-2 border-line-2" />}
            <div className="min-w-0 flex-1">
              <p className="font-semibold">{i.label}<span className="sr-only">{i.done ? ': done' : ': not done'}</span></p>
              {!i.done && <p className="text-[13.5px] text-ink-2">Still needed: {i.missing.join(', ')}</p>}
            </div>
            {!i.done && <Button size="sm" variant="secondary" onClick={() => goTo(stepFor(i.key))}>Fix</Button>}
          </li>
        ))}
      </ul>
      {!view.can_submit && <p className="text-[13.5px] text-ink-3">The Submit button turns on once everything above is ticked.</p>}
    </StepCard>
  )
}

function Submitted({ view }: { view: OnboardingView }) {
  const toast = useToast()
  const all = view.requirements.flatMap((r) => r.documents)
  return (
    <Card className="mx-auto max-w-2xl p-8 text-center sm:p-10">
      <span className="mx-auto flex size-16 items-center justify-center rounded-2xl bg-good-soft text-good"><PartyPopper aria-hidden className="size-8" /></span>
      <h1 className="mt-5 text-[26px] font-bold tracking-[-0.02em]">Thanks, it’s with HR now</h1>
      <p className="mx-auto mt-2 max-w-md text-ink-2">
        You sent your onboarding {view.submitted_at ? `on ${formatDateTime(view.submitted_at)}` : ''}. HR will check your details and documents.
        If everything is in order, HR will email you your offer letter. If anything needs changing, you’ll get an email about that instead.
      </p>
      {view.requirements.some((r) => r.documents.length) && (
        <ul className="mt-6 flex flex-col gap-3 text-left">
          {view.requirements.filter((r) => r.documents.length).map((r) => (
            <DocumentRow key={r.type.id} req={r} editable={false} onDownload={async (id) => {
              const doc = all.find((d) => d.id === id)
              if (doc) try { await onbApi.downloadMine(doc) } catch { toast('bad', 'Download failed.') }
            }} />
          ))}
        </ul>
      )}
    </Card>
  )
}

/* ---------------------------------------------------------------- the offer letter (19 Nov 2026) */

function OfferSteps({ at }: { at: 1 | 2 | 3 | 4 }) {
  const steps = ['Download your offer letter', 'Sign it digitally', 'Upload the signed copy']
  return (
    <ol className="mt-6 grid gap-3 text-left sm:grid-cols-3">
      {steps.map((label, i) => {
        const n = i + 1
        return (
          <li key={label} className={cx('flex items-center gap-3 rounded-xl border px-4 py-3',
            n < at ? 'border-good/30 bg-good-soft/50' : n === at ? 'border-brand/30 bg-brand-soft' : 'border-line')}>
            <span className={cx('flex size-7 flex-none items-center justify-center rounded-full text-[13px] font-bold',
              n < at ? 'bg-good text-white' : n === at ? 'bg-brand text-white' : 'bg-surface-2 text-ink-3')}>
              {n < at ? <Check aria-hidden className="size-4" strokeWidth={3} /> : n}
            </span>
            <span className="text-[14px] font-semibold">{label}</span>
          </li>
        )
      })}
    </ol>
  )
}

function OfferToSign({ view }: { view: OnboardingView }) {
  const qc = useQueryClient()
  const toast = useToast()
  const input = useRef<HTMLInputElement>(null)
  const [downloaded, setDownloaded] = useState(false)
  const offer = view.offer!
  const first = view.employee.full_name.split(' ')[0]
  const upload = useMutation({
    mutationFn: onbApi.uploadSignedOffer,
    onSuccess: (v) => { qc.setQueryData(['onboarding', 'me'], v); toast('good', 'Sent to HR. You’ll get an email once they’ve approved it.'); window.scrollTo({ top: 0 }) },
    onError: (e) => toast('bad', e instanceof ApiError ? (e.details.file ?? e.message) : 'Upload failed.'),
  })
  const download = async () => {
    try { await onbApi.downloadMyFile(offer.letter_id, `Offer letter - ${view.employee.full_name}.pdf`); setDownloaded(true) } catch { toast('bad', 'Download failed.') }
  }
  return (
    <Card className="mx-auto max-w-3xl p-8 text-center sm:p-10">
      <span className="mx-auto flex size-16 items-center justify-center rounded-2xl bg-accent-soft text-accent-ink"><PartyPopper aria-hidden className="size-8" /></span>
      <h1 className="mt-5 text-[26px] font-bold tracking-[-0.02em]">Congratulations, {first}! Your offer letter is here</h1>
      <p className="mx-auto mt-2 max-w-lg text-ink-2">
        HR has checked your details and documents{offer.released_at ? ` and sent your offer letter on ${formatDateTime(offer.released_at)}` : ''}.
        It’s also in your email. If you accept, sign it digitally and upload the signed copy here.
      </p>
      {view.note && <div className="mt-6 text-left"><Banner kind="attention" title="HR asked you to upload it again">{view.note}</Banner></div>}
      <OfferSteps at={downloaded ? 2 : 1} />
      <div className="mt-6 flex flex-col justify-center gap-3 sm:flex-row">
        <Button variant={downloaded ? 'secondary' : 'primary'} onClick={download}><Download aria-hidden className="size-4" /> Download offer letter</Button>
        <input ref={input} type="file" accept="application/pdf,.pdf" className="sr-only" aria-label="Signed offer letter (PDF)"
          onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = '' }} />
        <Button variant={downloaded ? 'primary' : 'secondary'} busy={upload.isPending} onClick={() => input.current?.click()}>
          <Upload aria-hidden className="size-4" /> Upload signed copy
        </Button>
      </div>
      <p className="mt-4 text-[13px] text-ink-3">
        <Signature aria-hidden className="mr-1 inline size-4 align-[-3px]" />
        Upload the signed letter as a PDF, up to 10 MB. You can sign it in any PDF app, such as Adobe Acrobat Reader (Fill &amp; Sign).
        Your details can’t be changed at this stage.
      </p>
    </Card>
  )
}

function OfferSent({ view }: { view: OnboardingView }) {
  const toast = useToast()
  const offer = view.offer!
  return (
    <Card className="mx-auto max-w-3xl p-8 text-center sm:p-10">
      <span className="mx-auto flex size-16 items-center justify-center rounded-2xl bg-good-soft text-good"><CheckCircle2 aria-hidden className="size-8" /></span>
      <h1 className="mt-5 text-[26px] font-bold tracking-[-0.02em]">Thanks, HR has your signed offer letter</h1>
      <p className="mx-auto mt-2 max-w-lg text-ink-2">
        You sent it {offer.signed_at ? `on ${formatDateTime(offer.signed_at)}` : ''}. Once HR approves it, your account becomes fully active
        and you’ll get a welcome email.
      </p>
      <OfferSteps at={4} />
      {offer.signed_id && (
        <div className="mt-6">
          <Button variant="secondary" onClick={async () => {
            try { await onbApi.downloadMyFile(offer.signed_id!, offer.signed_filename ?? 'Signed offer letter.pdf') } catch { toast('bad', 'Download failed.') }
          }}><Download aria-hidden className="size-4" /> Your signed copy</Button>
        </div>
      )}
    </Card>
  )
}
