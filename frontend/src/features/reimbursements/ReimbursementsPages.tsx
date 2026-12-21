import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, FileText, Plus, Receipt } from 'lucide-react'

import * as payApi from '@/api/payroll'
import * as reimbApi from '@/api/reimbursements'
import { ApiError, downloadFile } from '@/api/client'
import type { ReimbursementClaim, ReimbursementStatus, ReimbursementType } from '@/api/types'
import { Button, Card, Dialog, EmptyState, Skeleton, StatusPill, TextField } from '@/components/ui'
import { useToast } from '@/components/toast'
import { formatDate } from '@/lib/labels'

const TYPE_LABELS: Record<ReimbursementType, string> = {
  mobile_internet: 'Mobile and internet',
  business_travel: 'Business travel',
  client_meeting: 'Client meeting',
  other_pre_approved: 'Other pre-approved expense',
}

const STATUS_META: Record<ReimbursementStatus, { label: string; tone: 'neutral' | 'attention' | 'good' | 'bad' }> = {
  submitted: { label: 'Submitted', tone: 'attention' },
  manager_approved: { label: 'Manager approved', tone: 'attention' },
  returned: { label: 'Returned', tone: 'attention' },
  rejected: { label: 'Rejected', tone: 'bad' },
  verified: { label: 'Verified (in payroll)', tone: 'good' },
  paid: { label: 'Paid', tone: 'good' },
  withdrawn: { label: 'Withdrawn', tone: 'neutral' },
}

const money = (v: string | number) => `₹${Number(v).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
const errText = (e: unknown) => (e instanceof ApiError ? e.message : 'That didn’t work.')

function ReceiptChips({ claim }: { claim: ReimbursementClaim }) {
  const toast = useToast()
  return (
    <div className="mt-2 flex flex-wrap gap-2">
      {claim.receipts.map((r) => (
        <button
          key={r.id}
          type="button"
          onClick={async () => {
            try { await downloadFile(reimbApi.receiptPath(claim.id, r.id), r.file_name) } catch { toast('bad', 'Couldn’t download receipt.') }
          }}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface-2 px-2.5 py-1 text-[12.5px] font-medium hover:bg-surface"
        >
          <FileText aria-hidden className="size-3.5" />
          <span className="max-w-[180px] truncate">{r.file_name}</span>
        </button>
      ))}
    </div>
  )
}

/* ---------------------------------------------------------------- My Claims */

export function MyClaimsPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['reimbursements', 'me'], queryFn: reimbApi.myClaims })
  const [editing, setEditing] = useState<ReimbursementClaim | 'new' | null>(null)
  const withdrawMut = useMutation({
    mutationFn: (id: string) => reimbApi.withdrawClaim(id),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['reimbursements'] }); toast('good', 'Claim withdrawn.') },
    onError: (e) => toast('bad', errText(e)),
  })

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-[24px] font-bold tracking-[-0.02em]">My claims</h1>
          <p className="text-[14px] text-ink-3">Submit company expense bills for manager approval and Finance payout.</p>
        </div>
        <Button onClick={() => setEditing('new')}><Plus aria-hidden className="size-4" /> New claim</Button>
      </div>

      <Card>
        {q.isPending ? <div className="p-5"><Skeleton className="h-32" /></div> : !q.data?.length ? (
          <EmptyState icon={Receipt} title="No claims yet">Submit a claim with your receipt when you have a work expense.</EmptyState>
        ) : (
          <ul className="divide-y divide-line">
            {q.data.map((c) => (
              <li key={c.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-start sm:justify-between sm:p-5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{TYPE_LABELS[c.claim_type]}</span>
                    <StatusPill tone={STATUS_META[c.status].tone}>{STATUS_META[c.status].label}</StatusPill>
                    <span className="tabular font-bold">{money(c.amount)}</span>
                  </div>
                  <p className="mt-1 text-[13.5px] text-ink-2">{formatDate(c.expense_date)} · {c.project_client} · {c.business_purpose}</p>
                  {c.manager_note && <p className="mt-1 text-[12.5px] text-ink-3">Manager: {c.manager_note}</p>}
                  {c.finance_note && <p className="mt-1 text-[12.5px] text-ink-3">Finance: {c.finance_note}</p>}
                  {c.payout_mode === 'payroll' && c.payroll_month && (
                    <p className="mt-1 text-[12.5px] text-ink-3">Payroll: {c.payroll_month.slice(0, 7)} ({c.payroll_component_name ?? 'Reimbursement'})</p>
                  )}
                  {c.payout_mode === 'separate' && c.bank_reference && (
                    <p className="mt-1 text-[12.5px] text-ink-3">Paid separately on {c.payment_date} · Ref {c.bank_reference}</p>
                  )}
                  <ReceiptChips claim={c} />
                </div>
                <div className="flex flex-wrap gap-2">
                  {c.can_edit && <Button size="sm" variant="secondary" onClick={() => setEditing(c)}>Edit</Button>}
                  {c.can_withdraw && <Button size="sm" variant="ghost" busy={withdrawMut.isPending} onClick={() => withdrawMut.mutate(c.id)}>Withdraw</Button>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {editing && (
        <ClaimFormDialog
          claim={editing === 'new' ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={async () => { await qc.invalidateQueries({ queryKey: ['reimbursements'] }); setEditing(null); toast('good', 'Claim saved.') }}
        />
      )}
    </div>
  )
}

function ClaimFormDialog({ claim, onClose, onSaved }: { claim: ReimbursementClaim | null; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const today = new Date().toISOString().slice(0, 10)
  const [type, setType] = useState<ReimbursementType>(claim?.claim_type ?? 'business_travel')
  const [expenseDate, setExpenseDate] = useState(claim?.expense_date ?? today)
  const [amount, setAmount] = useState(claim ? String(Number(claim.amount)) : '')
  const [purpose, setPurpose] = useState(claim?.business_purpose ?? '')
  const [project, setProject] = useState(claim?.project_client ?? '')
  const [preBy, setPreBy] = useState(claim?.pre_approved_by ?? '')
  const [preOn, setPreOn] = useState(claim?.pre_approved_on ?? '')
  const [files, setFiles] = useState<FileList | null>(null)

  const m = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      fd.append('claim_type', type)
      fd.append('expense_date', expenseDate)
      fd.append('amount', amount)
      fd.append('business_purpose', purpose.trim())
      fd.append('project_client', project.trim())
      if (type === 'other_pre_approved') {
        fd.append('pre_approved_by', preBy.trim())
        fd.append('pre_approved_on', preOn)
      }
      if (files) {
        for (const f of Array.from(files)) fd.append('receipts', f)
      }
      return claim ? reimbApi.updateClaim(claim.id, fd) : reimbApi.submitClaim(fd)
    },
    onSuccess: onSaved,
    onError: (e) => toast('bad', errText(e)),
  })

  return (
    <Dialog open onClose={onClose} title={claim ? 'Edit reimbursement claim' : 'New reimbursement claim'} description="Attach PDF, JPG or PNG receipts (up to 10 MB each).">
      <form className="flex flex-col gap-3.5" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        <label className="flex flex-col gap-1 text-[13.5px] font-medium">
          <span>Type</span>
          <select value={type} onChange={(e) => setType(e.target.value as ReimbursementType)}
            className="h-10 rounded-[10px] border border-line-2 bg-surface px-3 text-[14px]">
            {Object.entries(TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <TextField label="Expense date" type="date" max={today} value={expenseDate} onChange={(e) => setExpenseDate(e.target.value)} required />
        <TextField label="Amount (₹)" type="number" min={1} step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} required />
        <TextField label="Project or client" value={project} onChange={(e) => setProject(e.target.value)} required />
        <TextField label="Business purpose" value={purpose} onChange={(e) => setPurpose(e.target.value)} required />
        {type === 'other_pre_approved' && (
          <>
            <TextField label="Who approved it beforehand" value={preBy} onChange={(e) => setPreBy(e.target.value)} required />
            <TextField label="When was it approved" type="date" max={today} value={preOn} onChange={(e) => setPreOn(e.target.value)} required />
          </>
        )}
        <label className="flex flex-col gap-1 text-[13.5px] font-medium">
          <span>{claim ? 'Add more receipts (optional)' : 'Bills / receipts (PDF, JPG, PNG)'}</span>
          <input type="file" multiple accept=".pdf,.jpg,.jpeg,.png" required={!claim} onChange={(e) => setFiles(e.target.files)}
            className="text-[13.5px]" />
        </label>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>{claim ? 'Save & resend' : 'Submit claim'}</Button>
        </div>
      </form>
    </Dialog>
  )
}

/* ---------------------------------------------------------------- Manager / HR / Finance */

function NoteActionDialog({ title, label, onClose, onConfirm, busy }: {
  title: string; label: string; onClose: () => void; onConfirm: (note: string) => void; busy: boolean
}) {
  const [note, setNote] = useState('')
  return (
    <Dialog open onClose={onClose} title={title}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (note.trim().length >= 3) onConfirm(note.trim()) }}>
        <TextField label={label} value={note} onChange={(e) => setNote(e.target.value)} autoFocus required />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="danger" busy={busy} disabled={note.trim().length < 3}>Confirm</Button>
        </div>
      </form>
    </Dialog>
  )
}

export function TeamClaimsPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['reimbursements', 'team'], queryFn: reimbApi.teamClaims })
  const [noteDlg, setNoteDlg] = useState<{ id: string; action: 'return' | 'reject' } | null>(null)
  const appMut = useMutation({
    mutationFn: (id: string) => reimbApi.managerApprove(id),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['reimbursements'] }); toast('good', 'Approved and sent to Finance.') },
    onError: (e) => toast('bad', errText(e)),
  })
  const noteMut = useMutation({
    mutationFn: (note: string) => noteDlg!.action === 'return' ? reimbApi.managerReturn(noteDlg!.id, note) : reimbApi.managerReject(noteDlg!.id, note),
    onSuccess: async () => { setNoteDlg(null); await qc.invalidateQueries({ queryKey: ['reimbursements'] }); toast('good', 'Updated.') },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <div className="flex flex-col gap-5">
      <h1 className="text-[24px] font-bold tracking-[-0.02em]">Team claims</h1>
      <Card>
        {q.isPending ? <div className="p-5"><Skeleton className="h-32" /></div> : !q.data?.length ? (
          <EmptyState icon={Receipt} title="No team claims">Direct reports’ reimbursement claims will appear here.</EmptyState>
        ) : (
          <ul className="divide-y divide-line">
            {q.data.map((c) => (
              <li key={c.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-start sm:justify-between sm:p-5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{c.employee.full_name} ({c.employee.employee_id})</span>
                    <StatusPill tone={STATUS_META[c.status].tone}>{STATUS_META[c.status].label}</StatusPill>
                    <span className="tabular font-bold">{money(c.amount)}</span>
                  </div>
                  <p className="mt-1 text-[13.5px] text-ink-2">{TYPE_LABELS[c.claim_type]} · {formatDate(c.expense_date)} · {c.project_client} · {c.business_purpose}</p>
                  <ReceiptChips claim={c} />
                </div>
                {c.can_manager_act && (
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" busy={appMut.isPending} onClick={() => appMut.mutate(c.id)}>Approve</Button>
                    <Button size="sm" variant="secondary" onClick={() => setNoteDlg({ id: c.id, action: 'return' })}>Return</Button>
                    <Button size="sm" variant="ghost" onClick={() => setNoteDlg({ id: c.id, action: 'reject' })}>Reject</Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
      {noteDlg && (
        <NoteActionDialog
          title={noteDlg.action === 'return' ? 'Return claim to employee' : 'Reject claim'}
          label="Note"
          busy={noteMut.isPending}
          onClose={() => setNoteDlg(null)}
          onConfirm={(n) => noteMut.mutate(n)}
        />
      )}
    </div>
  )
}

export function FinanceClaimsPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['reimbursements', 'finance'], queryFn: reimbApi.financeClaims })
  const [verifying, setVerifying] = useState<ReimbursementClaim | null>(null)
  const [noteDlg, setNoteDlg] = useState<{ id: string; action: 'return' | 'reject' } | null>(null)
  const noteMut = useMutation({
    mutationFn: (note: string) => noteDlg!.action === 'return' ? reimbApi.financeReturn(noteDlg!.id, note) : reimbApi.financeReject(noteDlg!.id, note),
    onSuccess: async () => { setNoteDlg(null); await qc.invalidateQueries({ queryKey: ['reimbursements'] }); toast('good', 'Updated.') },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <div className="flex flex-col gap-5">
      <h1 className="text-[24px] font-bold tracking-[-0.02em]">Claims to verify</h1>
      <Card>
        {q.isPending ? <div className="p-5"><Skeleton className="h-32" /></div> : !q.data?.length ? (
          <EmptyState icon={Receipt} title="No claims to verify">Manager-approved claims appear here for verification and payout.</EmptyState>
        ) : (
          <ul className="divide-y divide-line">
            {q.data.map((c) => (
              <li key={c.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-start sm:justify-between sm:p-5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{c.employee.full_name} ({c.employee.employee_id})</span>
                    <StatusPill tone={STATUS_META[c.status].tone}>{STATUS_META[c.status].label}</StatusPill>
                    <span className="tabular font-bold">{money(c.amount)}</span>
                  </div>
                  <p className="mt-1 text-[13.5px] text-ink-2">{TYPE_LABELS[c.claim_type]} · {formatDate(c.expense_date)} · {c.project_client} · {c.business_purpose}</p>
                  <ReceiptChips claim={c} />
                </div>
                {c.can_finance_act && (
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" onClick={() => setVerifying(c)}>Verify & pay</Button>
                    <Button size="sm" variant="secondary" onClick={() => setNoteDlg({ id: c.id, action: 'return' })}>Return</Button>
                    <Button size="sm" variant="ghost" onClick={() => setNoteDlg({ id: c.id, action: 'reject' })}>Reject</Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
      {verifying && <FinanceVerifyDialog claim={verifying} onClose={() => setVerifying(null)} onDone={async () => { setVerifying(null); await qc.invalidateQueries({ queryKey: ['reimbursements'] }); toast('good', 'Claim verified.') }} />}
      {noteDlg && (
        <NoteActionDialog
          title={noteDlg.action === 'return' ? 'Return claim to employee' : 'Reject claim'}
          label="Note"
          busy={noteMut.isPending}
          onClose={() => setNoteDlg(null)}
          onConfirm={(n) => noteMut.mutate(n)}
        />
      )}
    </div>
  )
}

function FinanceVerifyDialog({ claim, onClose, onDone }: { claim: ReimbursementClaim; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const compsQ = useQuery({ queryKey: ['payroll', 'components'], queryFn: payApi.components })
  const manualComps = (compsQ.data ?? []).filter((c) => c.method === 'manual' && c.is_active)
  const [mode, setMode] = useState<'payroll' | 'separate'>('payroll')
  const [month, setMonth] = useState(new Date().toISOString().slice(0, 7))
  const [compId, setCompId] = useState('')
  const today = new Date().toISOString().slice(0, 10)
  const [payDate, setPayDate] = useState(today)
  const [bankRef, setBankRef] = useState('')

  const m = useMutation({
    mutationFn: () => reimbApi.financeVerify(
      claim.id,
      mode === 'payroll'
        ? { payout_mode: 'payroll', payroll_month: month, payroll_component_id: compId || manualComps[0]?.id }
        : { payout_mode: 'separate', payment_date: payDate, bank_reference: bankRef.trim() },
    ),
    onSuccess: onDone,
    onError: (e) => toast('bad', errText(e)),
  })

  return (
    <Dialog open onClose={onClose} title={`Verify ${claim.employee.full_name}’s claim (${money(claim.amount)})`}>
      <form className="flex flex-col gap-3.5" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        <div className="flex gap-2">
          <Button type="button" size="sm" variant={mode === 'payroll' ? 'primary' : 'secondary'} onClick={() => setMode('payroll')}>Through payroll</Button>
          <Button type="button" size="sm" variant={mode === 'separate' ? 'primary' : 'secondary'} onClick={() => setMode('separate')}>Paid separately</Button>
        </div>
        {mode === 'payroll' ? (
          <>
            <TextField label="Payroll month" type="month" value={month} onChange={(e) => setMonth(e.target.value)} required />
            <label className="flex flex-col gap-1 text-[13.5px] font-medium">
              <span>Manual salary component</span>
              <select value={compId || manualComps[0]?.id || ''} onChange={(e) => setCompId(e.target.value)} required
                className="h-10 rounded-[10px] border border-line-2 bg-surface px-3 text-[14px]">
                {manualComps.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.code})</option>)}
              </select>
            </label>
          </>
        ) : (
          <>
            <TextField label="Payment date" type="date" max={today} value={payDate} onChange={(e) => setPayDate(e.target.value)} required />
            <TextField label="Bank reference" value={bankRef} onChange={(e) => setBankRef(e.target.value)} required placeholder="e.g. UTR-20270110" />
          </>
        )}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={m.isPending}>Confirm</Button>
        </div>
      </form>
    </Dialog>
  )
}

export function HrClaimsPage() {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['reimbursements', 'hr'], queryFn: reimbApi.hrClaims })
  const [noteDlg, setNoteDlg] = useState<{ id: string; action: 'return' | 'reject' } | null>(null)
  const appMut = useMutation({
    mutationFn: (id: string) => reimbApi.managerApprove(id),
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['reimbursements'] }); toast('good', 'Approved and sent to Finance.') },
    onError: (e) => toast('bad', errText(e)),
  })
  const noteMut = useMutation({
    mutationFn: (note: string) => noteDlg!.action === 'return' ? reimbApi.managerReturn(noteDlg!.id, note) : reimbApi.managerReject(noteDlg!.id, note),
    onSuccess: async () => { setNoteDlg(null); await qc.invalidateQueries({ queryKey: ['reimbursements'] }); toast('good', 'Updated.') },
    onError: (e) => toast('bad', errText(e)),
  })
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-[24px] font-bold tracking-[-0.02em]">All reimbursement claims</h1>
        <Button variant="secondary" onClick={async () => { try { await downloadFile(reimbApi.hrExportPath(), 'reimbursements.csv') } catch { toast('bad', 'Export failed.') } }}>
          <Download aria-hidden className="size-4" /> Export CSV
        </Button>
      </div>
      <Card>
        {q.isPending ? <div className="p-5"><Skeleton className="h-32" /></div> : !q.data?.length ? (
          <EmptyState icon={Receipt} title="No claims yet" />
        ) : (
          <ul className="divide-y divide-line">
            {q.data.map((c) => (
              <li key={c.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-start sm:justify-between sm:p-5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{c.employee.full_name} ({c.employee.employee_id})</span>
                    <StatusPill tone={STATUS_META[c.status].tone}>{STATUS_META[c.status].label}</StatusPill>
                    <span className="tabular font-bold">{money(c.amount)}</span>
                  </div>
                  <p className="mt-1 text-[13.5px] text-ink-2">{TYPE_LABELS[c.claim_type]} · {formatDate(c.expense_date)} · {c.project_client} · {c.business_purpose}</p>
                  <ReceiptChips claim={c} />
                </div>
                {c.can_manager_act && (
                  <div className="flex flex-wrap gap-2">
                    <Button size="sm" busy={appMut.isPending} onClick={() => appMut.mutate(c.id)}>Approve</Button>
                    <Button size="sm" variant="secondary" onClick={() => setNoteDlg({ id: c.id, action: 'return' })}>Return</Button>
                    <Button size="sm" variant="ghost" onClick={() => setNoteDlg({ id: c.id, action: 'reject' })}>Reject</Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
      {noteDlg && (
        <NoteActionDialog
          title={noteDlg.action === 'return' ? 'Return claim to employee' : 'Reject claim'}
          label="Note"
          busy={noteMut.isPending}
          onClose={() => setNoteDlg(null)}
          onConfirm={(n) => noteMut.mutate(n)}
        />
      )}
    </div>
  )
}
