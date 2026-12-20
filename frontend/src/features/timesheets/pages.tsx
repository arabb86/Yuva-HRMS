import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Download, FolderKanban, MoreHorizontal, Pencil, Plus, Power, PowerOff } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import * as tsApi from '@/api/timesheets'
import { ApiError, downloadFile } from '@/api/client'
import type { Project, TaskCategory, Timesheet } from '@/api/types'
import { Avatar, Banner, Button, Card, Dialog, EmptyState, Figure, Menu, PageHeader, Segmented, Skeleton, Tag, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { MonthNav, localDate, thisMonth } from '@/features/attendance/shared'
import { NotFound } from '@/features/shell/StatusPages'
import { cx } from '@/lib/cx'
import { DayDrawer, MonthList, ReviewQueue, errText, hm } from './shared'
import { MonthlyReviewPanel, MonthlySheetBody } from './MonthlyView'

function useParam(name: string, fallback: string): [string, (v: string) => void] {
  const [params, setParams] = useSearchParams()
  const value = params.get(name) || fallback
  return [value, (v) => { const n = new URLSearchParams(params); if (v && v !== fallback) n.set(name, v); else n.delete(name); setParams(n, { replace: true }) }]
}

/* ---------------------------------------------------------------- My timesheets */

export function MyTimesheetsPage() {
  const [month, setMonth] = useParam('month', thisMonth())
  const isMonthly = month >= '2027-01'
  const q = useQuery({ queryKey: ['timesheets', 'mine', month], queryFn: () => tsApi.myMonth(month), enabled: !isMonthly })
  const mq = useQuery({ queryKey: ['timesheets', 'monthly', 'mine', month], queryFn: () => tsApi.myMonthly(month), enabled: isMonthly })
  const [open, setOpen] = useState<string | null>(null)
  return (
    <>
      <PageHeader
        title="My timesheets"
        description={isMonthly
          ? 'Log your daily activities and submit your monthly timesheet by the 3rd working day of the next month.'
          : 'Log what you worked on each day and send it to HR for approval. You can fill in up to 30 days back.'}
        actions={<Button onClick={() => setOpen(localDate())}><Plus aria-hidden className="size-[18px]" /> {isMonthly ? 'Add activity today' : 'Fill in today'}</Button>}
      />
      <Card className="p-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-[17px] font-bold">{isMonthly ? 'Monthly timesheet' : 'Days'}</h2>
          <MonthNav month={month} onChange={setMonth} />
        </div>
        {isMonthly ? (
          mq.isPending ? <Skeleton className="h-80" /> : mq.isError ? <Banner kind="bad">{errText(mq.error, 'Couldn’t load.')}</Banner> : (
            <MonthlySheetBody data={mq.data} onOpenDay={setOpen} />
          )
        ) : (
          q.isPending ? <Skeleton className="h-80" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner> : <MonthList data={q.data} onOpen={setOpen} />
        )}
      </Card>
      <DayDrawer day={open} onClose={() => setOpen(null)} />
    </>
  )
}

/* ---------------------------------------------------------------- review, report */

export function TimesheetReview({ hrOnly = false }: { hrOnly?: boolean }) {
  const [mode, setMode] = useState<'monthly' | 'daily'>(thisMonth() >= '2027-01' ? 'monthly' : 'daily')
  const [status, setStatus] = useParam('status', 'submitted')
  const q = useQuery({ queryKey: ['timesheets', 'queue', status, hrOnly], queryFn: () => tsApi.queue(status as 'submitted', undefined, hrOnly), enabled: mode === 'daily' })
  const [open, setOpen] = useState<Timesheet | null>(null)
  return (
    <Card className="p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Segmented label="View" value={mode} onChange={(v) => setMode(v as 'monthly' | 'daily')} options={[
          { value: 'monthly', label: 'Monthly (2027+)' },
          { value: 'daily', label: 'Daily (pre-2027)' },
        ]} />
      </div>
      {mode === 'monthly' ? (
        <MonthlyReviewPanel />
      ) : (
        <>
          <div className="mb-4">
            <Segmented label="Status" value={status} onChange={setStatus} options={[
              { value: 'submitted', label: 'Waiting' }, { value: 'approved', label: 'Approved' }, { value: 'rejected', label: 'Sent back' },
            ]} />
          </div>
          {q.isPending ? <Skeleton className="h-40" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner>
            : !q.data.length && status === 'submitted' ? <p className="py-6 text-center text-[14px] text-ink-3">Nothing waiting for you.</p>
              : <ReviewQueue items={q.data} onOpen={setOpen} />}
          <DayDrawer day={open?.work_date ?? null} employeeId={open?.employee.id} onClose={() => setOpen(null)} />
        </>
      )}
    </Card>
  )
}

function Report({ base }: { base: string }) {
  const [month, setMonth] = useParam('month', thisMonth())
  const navigate = useNavigate()
  const toast = useToast()
  const q = useQuery({ queryKey: ['timesheets', 'report', month], queryFn: () => tsApi.report(month) })
  const [busy, setBusy] = useState(false)
  const r = q.data
  return (
    <div className="flex flex-col gap-6">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4">
          <MonthNav month={month} onChange={setMonth} />
          <Button variant="secondary" busy={busy} onClick={async () => {
            setBusy(true)
            try { await downloadFile(tsApi.csvPath(month), `timesheets-${month}.csv`) } catch { toast('bad', 'Couldn’t download.') } finally { setBusy(false) }
          }}><Download aria-hidden className="size-4" /> Download entries (CSV)</Button>
        </div>
        {q.isPending ? <div className="p-5"><Skeleton className="h-40" /></div> : !r?.by_person.length ? <EmptyState icon={FolderKanban} title="No one to show" /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-[14px]">
              <thead>
                <tr className="text-[12.5px] font-semibold text-ink-3">
                  {['Person', 'Hours sent', 'Approved', 'In office', 'Days sent', 'Not sent', 'Flagged'].map((c, i) => (
                    <th key={c} scope="col" className={cx('pt-4 pb-2 font-semibold', i ? 'px-3 text-right' : 'px-5')}>{c}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {r.by_person.map((p) => (
                  <tr key={p.employee.id} onClick={() => navigate(`${base}/${p.employee.id}?month=${month}`)} className="cursor-pointer border-t border-line hover:bg-surface-2/60">
                    <td className="px-5 py-3"><span className="block font-semibold">{p.employee.full_name}</span><span className="tabular block text-[12.5px] text-ink-3">{p.employee.employee_id}</span></td>
                    <td className="tabular px-3 py-3 text-right font-semibold"><Figure value={p.logged_minutes}>{hm(p.logged_minutes)}</Figure></td>
                    <td className="tabular px-3 py-3 text-right"><Figure value={p.approved_minutes}>{hm(p.approved_minutes)}</Figure></td>
                    <td className="tabular px-3 py-3 text-right"><Figure value={p.office_minutes}>{hm(p.office_minutes)}</Figure></td>
                    <td className="tabular px-3 py-3 text-right"><Figure value={p.submitted_days} /></td>
                    <td className={cx('tabular px-3 py-3 text-right', p.missing_days > 0 && 'font-semibold text-attention')}><Figure value={p.missing_days} /></td>
                    <td className={cx('tabular px-3 py-3 text-right', p.flagged_days > 0 && 'font-semibold text-attention')}><Figure value={p.flagged_days} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      {r && (r.by_project.length > 0 || r.by_category.length > 0) && (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-2">
          {([['By project', r.by_project], ['By category', r.by_category]] as const).map(([title, rows]) => {
            const max = Math.max(1, ...rows.map((x) => x.minutes))
            return (
              <Card key={title} className="p-5">
                <h2 className="mb-3 text-[16px] font-bold">{title}</h2>
                <ul className="flex flex-col gap-3">
                  {rows.map((x) => (
                    <li key={x.project}>
                      <div className="flex items-baseline justify-between gap-3 text-[14px]">
                        <span className="min-w-0 truncate font-semibold">{x.project}{x.client && <span className="font-normal text-ink-3"> · {x.client}</span>}</span>
                        <span className="tabular shrink-0 font-semibold">{hm(x.minutes)} <span className="font-normal text-ink-3">· {x.people} {x.people === 1 ? 'person' : 'people'}</span></span>
                      </div>
                      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-3"><div className="h-full rounded-full bg-brand" style={{ width: `${(x.minutes / max) * 100}%` }} /></div>
                    </li>
                  ))}
                </ul>
                <p className="mt-3 text-[12.5px] text-ink-3">Days waiting for approval and approved days.</p>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}

export function HrTimesheetsPage() {
  const [tab, setTab] = useParam('view', 'review')
  const s = useQuery({ queryKey: ['timesheets', 'summary'], queryFn: () => tsApi.summary() })
  return (
    <>
      <PageHeader title="Timesheets" description="Everyone’s timesheets, where time goes by project, and the projects and categories people log against." />
      <div className="mb-5">
        <Segmented label="View" value={tab} onChange={setTab} options={[
          { value: 'review', label: 'Review', count: s.data?.pending }, { value: 'report', label: 'Report' }, { value: 'setup', label: 'Projects and categories' },
        ]} />
      </div>
      {tab === 'report' ? <Report base="/hr/timesheets" /> : tab === 'setup' ? <Setup /> : <TimesheetReview />}
    </>
  )
}

export function EmployeeTimesheetsPage({ back }: { back: { to: string; label: string } }) {
  const { id = '' } = useParams()
  const [month, setMonth] = useParam('month', thisMonth())
  const q = useQuery({ queryKey: ['timesheets', 'employee', id, month], queryFn: () => tsApi.employeeMonth(id, month) })
  const [open, setOpen] = useState<string | null>(null)
  if (q.isError && q.error instanceof ApiError && q.error.status === 404) return <NotFound />
  const e = q.data?.employee
  return (
    <div className="flex flex-col gap-6">
      <Link to={back.to} className="-mb-2 inline-flex items-center gap-1.5 self-start text-[14px] font-semibold text-ink-2 hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> {back.label}
      </Link>
      <Card className="p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
          {e ? <Avatar name={e.full_name} seed={e.employee_id} size={56} /> : <Skeleton className="size-14 rounded-full" />}
          <div className="flex-1">
            <h1 className="text-[24px] leading-tight font-bold tracking-[-0.02em]">{e?.full_name ?? '…'}</h1>
            <p className="tabular font-semibold text-ink-2">{e?.employee_id}</p>
          </div>
          <MonthNav month={month} onChange={setMonth} />
        </div>
      </Card>
      <Card className="p-6">
        {q.isPending ? <Skeleton className="h-80" /> : q.isError ? <Banner kind="bad">{errText(q.error, 'Couldn’t load.')}</Banner> : <MonthList data={q.data} onOpen={setOpen} />}
      </Card>
      <DayDrawer day={open} employeeId={id} onClose={() => setOpen(null)} />
    </div>
  )
}

/* ---------------------------------------------------------------- setup (HR) */

function Setup() {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-2">
      <Projects />
      <div className="flex flex-col gap-6"><Categories /><Threshold /></div>
    </div>
  )
}

function Section({ title, description, action, children }: { title: string; description: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <Card className="self-start">
      <div className="flex items-start justify-between gap-3 border-b border-line px-6 py-4">
        <div><h2 className="text-[16px] font-bold">{title}</h2><p className="text-[13.5px] text-ink-3">{description}</p></div>
        {action}
      </div>
      {children}
    </Card>
  )
}

function Projects() {
  const q = useQuery({ queryKey: ['timesheets', 'projects'], queryFn: tsApi.projects })
  const [editing, setEditing] = useState<Project | 'new' | null>(null)
  return (
    <Section title="Projects" description="Optional on each entry. Switched-off projects stay in old timesheets."
      action={<Button size="sm" onClick={() => setEditing('new')}><Plus aria-hidden className="size-3.5" /> Add</Button>}>
      {q.isPending ? <div className="p-6"><Skeleton className="h-24" /></div> : !q.data?.length ? (
        <p className="px-6 py-5 text-[14px] text-ink-3">No projects yet. People can still log time against a category without one.</p>
      ) : (
        <ul className="divide-y divide-line">
          {q.data.map((p) => (
            <li key={p.id} className={cx('flex items-center gap-3 px-6 py-3.5', !p.is_active && 'opacity-60')}>
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-2 font-semibold">{p.name}{!p.is_active && <Tag>Off</Tag>}</p>
                {(p.client || p.description) && <p className="truncate text-[13px] text-ink-3">{[p.client, p.description].filter(Boolean).join(' · ')}</p>}
              </div>
              <Button variant="ghost" size="icon" aria-label={`Edit ${p.name}`} onClick={() => setEditing(p)}><Pencil aria-hidden className="size-4" /></Button>
            </li>
          ))}
        </ul>
      )}
      {editing && <ProjectDialog value={editing} onClose={() => setEditing(null)} />}
    </Section>
  )
}

function ProjectDialog({ value, onClose }: { value: Project | 'new'; onClose: () => void }) {
  const qc = useQueryClient()
  const isNew = value === 'new'
  const [name, setName] = useState(isNew ? '' : value.name)
  const [client, setClient] = useState(isNew ? '' : value.client ?? '')
  const [description, setDescription] = useState(isNew ? '' : value.description ?? '')
  const [active, setActive] = useState(isNew ? true : value.is_active)
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({
    mutationFn: () => {
      const body = { name: name.trim(), client: client.trim() || null, description: description.trim() || null }
      return isNew ? tsApi.addProject(body) : tsApi.editProject(value.id, { ...body, is_active: active })
    },
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['timesheets'] }); onClose() },
    onError: (e) => setError(errText(e, 'Couldn’t save.')),
  })
  return (
    <Dialog open onClose={onClose} title={isNew ? 'Add a project' : `Edit ${value.name}`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (name.trim().length < 2) setError('Name the project.'); else m.mutate() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} autoFocus placeholder="e.g. Client X website" />
        <TextField label="Client (optional)" value={client} onChange={(e) => setClient(e.target.value)} />
        <TextField label="Description (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
        {!isNew && (
          <label className="flex cursor-pointer items-center gap-2.5 text-[14.5px] font-semibold">
            <input type="checkbox" className="size-[18px] accent-[var(--brand)]" checked={active} onChange={(e) => setActive(e.target.checked)} /> In use
          </label>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>{isNew ? 'Add' : 'Save'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

function Categories() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['timesheets', 'categories'], queryFn: tsApi.categories })
  const [name, setName] = useState('')
  const [renaming, setRenaming] = useState<TaskCategory | null>(null)
  const done = () => qc.invalidateQueries({ queryKey: ['timesheets'] })
  const add = useMutation({ mutationFn: () => tsApi.addCategory(name.trim()), onSuccess: async () => { setName(''); await done() }, onError: (e) => toast('bad', errText(e)) })
  const toggle = useMutation({ mutationFn: (c: TaskCategory) => tsApi.editCategory(c.id, { name: c.name, is_active: !c.is_active }), onSuccess: done, onError: (e) => toast('bad', errText(e)) })
  return (
    <Section title="Task categories" description="Every entry has one. People can’t fill in timesheets until there’s at least one.">
      <form className="flex items-end gap-2 border-b border-line px-6 py-4" onSubmit={(e) => { e.preventDefault(); if (name.trim().length >= 2) add.mutate() }}>
        <div className="flex-1"><TextField label="New category" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Development, Meeting, Training" /></div>
        <Button type="submit" busy={add.isPending} disabled={name.trim().length < 2}>Add</Button>
      </form>
      {q.isPending ? <div className="p-6"><Skeleton className="h-24" /></div> : !q.data?.length ? <p className="px-6 py-5 text-[14px] text-ink-3">No categories yet.</p> : (
        <ul className="divide-y divide-line">
          {q.data.map((c) => (
            <li key={c.id} className={cx('flex items-center gap-3 px-6 py-3', !c.is_active && 'opacity-60')}>
              <span className="flex-1 font-semibold">{c.name} {!c.is_active && <Tag>Off</Tag>}</span>
              <Menu label={`Options for ${c.name}`} items={[
                { label: 'Rename', icon: Pencil, onSelect: () => setRenaming(c) },
                c.is_active ? { label: 'Switch off', icon: PowerOff, onSelect: () => toggle.mutate(c) } : { label: 'Switch on', icon: Power, onSelect: () => toggle.mutate(c) },
              ]} trigger={(p) => <Button {...p} variant="ghost" size="icon"><MoreHorizontal aria-hidden className="size-[18px]" /></Button>} />
            </li>
          ))}
        </ul>
      )}
      {renaming && <RenameDialog c={renaming} onClose={() => setRenaming(null)} />}
    </Section>
  )
}

function RenameDialog({ c, onClose }: { c: TaskCategory; onClose: () => void }) {
  const qc = useQueryClient()
  const [name, setName] = useState(c.name)
  const [error, setError] = useState<string | null>(null)
  const m = useMutation({ mutationFn: () => tsApi.editCategory(c.id, { name: name.trim(), is_active: c.is_active }),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['timesheets'] }); onClose() }, onError: (e) => setError(errText(e)) })
  return (
    <Dialog open onClose={onClose} title={`Rename ${c.name}`}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (name.trim().length >= 2) m.mutate() }}>
        {error && <Banner kind="bad">{error}</Banner>}
        <TextField label="Name" value={name} onChange={(e) => setName(e.target.value)} autoFocus />
        <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={m.isPending}>Save</Button></div>
      </form>
    </Dialog>
  )
}

function Threshold() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['timesheets', 'settings'], queryFn: tsApi.settings })
  const [value, setValue] = useState<string | null>(null)
  const current = value ?? (q.data ? String(q.data.discrepancy_minutes) : '')
  const m = useMutation({
    mutationFn: () => tsApi.putSettings(Number(current)),
    onSuccess: async () => { setValue(null); await qc.invalidateQueries({ queryKey: ['timesheets'] }); toast('good', 'Saved.') },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <Section title="Matching attendance" description="Flags a day for the reviewer; it never stops anyone sending it.">
      <form className="flex items-end gap-2 px-6 py-4" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        <div className="flex-1">
          <TextField label="Flag a day when logged hours and office time differ by more than (minutes)" type="number" min={0} max={720} step={15}
            value={current} onChange={(e) => setValue(e.target.value)} />
        </div>
        <Button type="submit" busy={m.isPending} disabled={value === null}>Save</Button>
      </form>
    </Section>
  )
}
