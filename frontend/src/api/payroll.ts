import { api } from './client'
import type { Override, PayPreview, Payslip, PayslipSummary, RunDetail, RunSummary, SalaryComponent, SalaryDetail, SalaryRow, Slab } from './types'

/* Payslips (the employee) */
export const myPayslips = () => api<PayslipSummary[]>('/me/payslips')
export const myPayslip = (month: string) => api<Payslip>(`/me/payslips/${month}`)
export const myPdfPath = (month: string) => `/me/payslips/${month}/pdf`
export const employeePdfPath = (employeeId: string, month: string) => `/payroll/payslips/${employeeId}/${month}/pdf`

/* Components */
export type ComponentBody = Omit<SalaryComponent, 'id' | 'basis' | 'position' | 'is_active' | 'value' | 'base_cap' | 'gross_limit' | 'slabs'> & {
  value: number | null; base_cap: number | null; gross_limit: number | null; slabs: Slab[] | null
}
export const components = () => api<SalaryComponent[]>('/payroll/components')
export const addComponent = (body: ComponentBody) => api<SalaryComponent>('/payroll/components', { method: 'POST', body })
export const editComponent = (id: string, body: ComponentBody & { is_active: boolean }) => api<SalaryComponent>(`/payroll/components/${id}`, { method: 'PUT', body })
export const applyTemplate = () => api<SalaryComponent[]>('/payroll/components/template', { method: 'POST' })
export const reorder = (ids: string[]) => api<SalaryComponent[]>('/payroll/components/order', { method: 'PUT', body: { ids } })
export const preview = (annual_ctc: number, overrides: Record<string, Override>) => api<PayPreview>('/payroll/preview', { method: 'POST', body: { annual_ctc, overrides } })
export const settings = () => api<{ lop_basis: 'calendar' | 'working'; absent_as_unpaid: boolean }>('/payroll/settings')
export const putSettings = (body: { lop_basis: 'calendar' | 'working'; absent_as_unpaid: boolean }) => api<typeof body>('/payroll/settings', { method: 'PUT', body })

/* Salaries */
export const salaries = () => api<SalaryRow[]>('/payroll/salaries')
export const salary = (employeeId: string) => api<SalaryDetail>(`/payroll/salaries/${employeeId}`)
export const addSalary = (employeeId: string, body: { annual_ctc: number; effective_from: string; overrides: Record<string, Override>; note: string | null }) =>
  api<SalaryDetail>(`/payroll/salaries/${employeeId}`, { method: 'POST', body })
export const approveSalary = (employeeId: string, salaryId: string) =>
  api<SalaryDetail>(`/payroll/salaries/${employeeId}/${salaryId}/approve`, { method: 'POST' })
export const returnSalary = (employeeId: string, salaryId: string, note: string) =>
  api<SalaryDetail>(`/payroll/salaries/${employeeId}/${salaryId}/return`, { method: 'POST', body: { note } })
export const setNotPaid = (employeeId: string, not_paid_through_payroll: boolean) =>
  api<SalaryDetail>(`/payroll/salaries/${employeeId}/not-paid`, { method: 'PUT', body: { not_paid_through_payroll } })
export const deleteSalary = (employeeId: string, salaryId: string) => api<SalaryDetail>(`/payroll/salaries/${employeeId}/${salaryId}`, { method: 'DELETE' })

/* Runs */
export const runs = () => api<RunSummary[]>('/payroll/runs')
export const run = (month: string) => api<RunDetail>(`/payroll/runs/${month}`)
export const startRun = (month: string) => api<RunDetail>(`/payroll/runs/${month}`, { method: 'POST' })
export const deleteRun = (month: string) => api<void>(`/payroll/runs/${month}`, { method: 'DELETE' })
export const recalculate = (month: string) => api<RunDetail>(`/payroll/runs/${month}/recalculate`, { method: 'POST' })
export const updateLine = (month: string, lineId: string, body: { manual: Record<string, number>; extra_unpaid_days: number; on_hold: boolean; note: string | null }) =>
  api<RunDetail>(`/payroll/runs/${month}/lines/${lineId}`, { method: 'PUT', body })
export const removeAutoUnpaid = (month: string, lineId: string, body: { days?: number | null; reason: string }) =>
  api<RunDetail>(`/payroll/runs/${month}/lines/${lineId}/remove-auto-unpaid`, { method: 'POST', body })
export const submit = (month: string) => api<RunDetail>(`/payroll/runs/${month}/submit`, { method: 'POST' })
export const verify = (month: string) => api<RunDetail>(`/payroll/runs/${month}/verify`, { method: 'POST' })
export const approve = (month: string) => api<RunDetail>(`/payroll/runs/${month}/approve`, { method: 'POST' })
export const pay = (month: string, body: { transfer_date: string; bank_reference: string }) =>
  api<RunDetail>(`/payroll/runs/${month}/pay`, { method: 'POST', body })
export const returnRun = (month: string, note: string) =>
  api<RunDetail>(`/payroll/runs/${month}/return`, { method: 'POST', body: { note } })
export const askReopen = (month: string, reason: string) => api<RunDetail>(`/payroll/runs/${month}/reopen-request`, { method: 'POST', body: { reason } })
export const approveReopen = (month: string, note?: string) => api<RunDetail>(`/payroll/runs/${month}/reopen-approve`, { method: 'POST', body: { note: note || null } })
export const refuseReopen = (month: string, note: string) => api<RunDetail>(`/payroll/runs/${month}/reopen-refuse`, { method: 'POST', body: { note } })
export const registerPath = (month: string) => `/payroll/runs/${month}/register.csv`
export const bankPath = (month: string) => `/payroll/runs/${month}/bank.csv`
export const settleByHandList = () => api<import('./types').PayrollAdjustment[]>('/payroll/adjustments/settle-by-hand')
export const settleByHand = (adjId: string, note?: string) =>
  api<import('./types').PayrollAdjustment>(`/payroll/adjustments/${adjId}/settle-by-hand`, { method: 'POST', body: { note: note || null } })
