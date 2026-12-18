import { api } from './client'
import type {
  CalendarRow, EmployeeLeave, HalfDay, LeaveBalance, LeavePreview, LeaveReportRow, LeaveRequest, LeaveStatus, LeaveType,
  LedgerLine, MyLeave,
} from './types'

export type ApplyBody = { leave_type_id: string; start_date: string; end_date: string; half_day: HalfDay | null; reason: string }

/* The employee */
export const mine = () => api<MyLeave>('/me/leave')
export const myRequests = () => api<LeaveRequest[]>('/me/leave/requests')
export const myLedger = () => api<LedgerLine[]>('/me/leave/ledger')
export const preview = (body: ApplyBody) => api<LeavePreview>('/me/leave/preview', { method: 'POST', body })
export const apply = (body: ApplyBody) => api<LeaveRequest>('/me/leave/requests', { method: 'POST', body })
export const attach = (id: string, file: File) => {
  const form = new FormData()
  form.append('file', file)
  return api<LeaveRequest>(`/me/leave/requests/${id}/document`, { method: 'POST', body: form })
}
export const documentPath = (id: string) => `/leave/requests/${id}/document`

/* Deciding and cancelling */
export const approve = (id: string, note: string | null) => api<LeaveRequest>(`/leave/requests/${id}/approve`, { method: 'POST', body: { note } })
export const reject = (id: string, note: string) => api<LeaveRequest>(`/leave/requests/${id}/reject`, { method: 'POST', body: { note } })
export const cancel = (id: string, body: { note?: string | null; from_date?: string | null }) =>
  api<LeaveRequest>(`/leave/requests/${id}/cancel`, { method: 'POST', body })

/* Managers and HR */
export const requests = (status: LeaveStatus, q = '', hrOnly = false) =>
  api<LeaveRequest[]>('/leave/requests', { query: { status, q, hr_only: hrOnly ? 'true' : undefined } })
export const summary = () => api<{ pending: number; on_leave_today: number }>('/leave/summary')
export const calendar = (month: string) => api<CalendarRow[]>('/leave/calendar', { query: { month } })
export const employee = (id: string, year?: number) => api<EmployeeLeave>(`/leave/employees/${id}`, { query: { year } })
export const adjust = (id: string, body: { leave_type_id: string; days: number; note: string }) =>
  api<void>(`/leave/employees/${id}/adjust`, { method: 'POST', body })
export const report = (year?: number) => api<LeaveReportRow[]>('/leave/report', { query: { year } })
export const reportCsvPath = () => '/leave/report.csv'

/* Policy */
export const types = () => api<LeaveType[]>('/leave/types')
export type TypeBody = Omit<LeaveType, 'id' | 'in_use' | 'code' | 'annual_days' | 'carry_forward_cap' | 'document_after_days'> & {
  annual_days: number | null; carry_forward_cap: number | null; document_after_days: number | null; credit_method_from_next_year?: boolean
}
export const addType = (body: Omit<TypeBody, 'is_active'>) => api<LeaveType>('/leave/types', { method: 'POST', body })
export const updateType = (id: string, body: TypeBody) => api<LeaveType>(`/leave/types/${id}`, { method: 'PUT', body })
export const settings = () => api<{ year_start_month: number; can_change_year: boolean }>('/leave/settings')
export const putSettings = (year_start_month: number) =>
  api<{ year_start_month: number; can_change_year: boolean }>('/leave/settings', { method: 'PUT', body: { year_start_month } })

export type { LeaveBalance }
