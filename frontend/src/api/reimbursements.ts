import { api } from './client'
import type { ReimbursementClaim } from './types'

export const myClaims = () => api<ReimbursementClaim[]>('/me/reimbursements')
export const submitClaim = (body: FormData) => api<ReimbursementClaim>('/me/reimbursements', { method: 'POST', body })
export const updateClaim = (id: string, body: FormData) => api<ReimbursementClaim>(`/me/reimbursements/${id}`, { method: 'PUT', body })
export const withdrawClaim = (id: string) => api<ReimbursementClaim>(`/me/reimbursements/${id}/withdraw`, { method: 'POST' })
export const receiptPath = (claimId: string, receiptId: string) => `/reimbursements/${claimId}/receipts/${receiptId}`

export const teamClaims = () => api<ReimbursementClaim[]>('/team/reimbursements')
export const managerApprove = (id: string, note?: string) => api<ReimbursementClaim>(`/reimbursements/${id}/approve`, { method: 'POST', body: { note: note || null } })
export const managerReturn = (id: string, note: string) => api<ReimbursementClaim>(`/reimbursements/${id}/return`, { method: 'POST', body: { note } })
export const managerReject = (id: string, note: string) => api<ReimbursementClaim>(`/reimbursements/${id}/reject`, { method: 'POST', body: { note } })

export const financeClaims = () => api<ReimbursementClaim[]>('/finance/reimbursements')
export const financeVerify = (
  id: string,
  body: {
    payout_mode: 'payroll' | 'separate'
    payroll_month?: string
    payroll_component_id?: string
    payment_date?: string
    bank_reference?: string
    note?: string
  },
) => api<ReimbursementClaim>(`/finance/reimbursements/${id}/verify`, { method: 'POST', body })
export const financeReturn = (id: string, note: string) => api<ReimbursementClaim>(`/finance/reimbursements/${id}/return`, { method: 'POST', body: { note } })
export const financeReject = (id: string, note: string) => api<ReimbursementClaim>(`/finance/reimbursements/${id}/reject`, { method: 'POST', body: { note } })

export const hrClaims = () => api<ReimbursementClaim[]>('/hr/reimbursements')
export const hrExportPath = () => '/hr/reimbursements/export.csv'
