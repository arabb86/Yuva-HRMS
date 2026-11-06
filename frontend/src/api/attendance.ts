import { api } from './client'
import type {
  AttendanceCounts, AttendanceMonth, AttendanceRequest, AttendanceToday, Holiday, NetworksView, OfficeNetwork, RegisterRow,
  ReportRow, RequestKind, RequestStatus, Shift, ShiftDay,
} from './types'

export type Scope = 'all' | 'team'

/* The employee */
export const today = () => api<AttendanceToday>('/me/attendance/today')
export const checkIn = () => api<AttendanceToday>('/me/attendance/check-in', { method: 'POST' })
export const checkOut = () => api<AttendanceToday>('/me/attendance/check-out', { method: 'POST' })
export const myMonth = (month: string) => api<AttendanceMonth>('/me/attendance', { query: { month } })
export const myRequests = () => api<AttendanceRequest[]>('/me/attendance/requests')
export type RequestBody = { kind: RequestKind; start_date: string; end_date?: string | null; check_in_time?: string | null; check_out_time?: string | null; reason: string }
export const createRequest = (body: RequestBody) => api<AttendanceRequest>('/me/attendance/requests', { method: 'POST', body })
export const cancelRequest = (id: string) => api<AttendanceRequest>(`/me/attendance/requests/${id}/cancel`, { method: 'POST' })

/* Managers and HR */
export const counts = (scope: Scope) => api<AttendanceCounts>('/attendance/summary', { query: { scope } })
export const register = (day: string, scope: Scope) => api<RegisterRow[]>('/attendance/register', { query: { day, scope } })
export const report = (month: string, scope: Scope) => api<ReportRow[]>('/attendance/report', { query: { month, scope } })
export const reportCsvPath = (month: string, scope: Scope) => `/attendance/report.csv?month=${month}&scope=${scope}`
export const employeeMonth = (id: string, month: string) => api<AttendanceMonth>(`/attendance/employees/${id}`, { query: { month } })
export const editDay = (id: string, day: string, body: { check_in_time: string | null; check_out_time: string | null; note: string }) =>
  api<void>(`/attendance/employees/${id}/days/${day}`, { method: 'PUT', body })
export const requests = (status: RequestStatus, scope: Scope) => api<AttendanceRequest[]>('/attendance/requests', { query: { status, scope } })
export const approve = (id: string, note: string | null) => api<AttendanceRequest>(`/attendance/requests/${id}/approve`, { method: 'POST', body: { note } })
export const reject = (id: string, note: string) => api<AttendanceRequest>(`/attendance/requests/${id}/reject`, { method: 'POST', body: { note } })

/* Settings */
export const networks = () => api<NetworksView>('/attendance/networks')
export const addNetwork = (body: { name: string; cidr: string }) => api<OfficeNetwork>('/attendance/networks', { method: 'POST', body })
export const patchNetwork = (id: string, body: { name?: string; is_active?: boolean }) => api<OfficeNetwork>(`/attendance/networks/${id}`, { method: 'PATCH', body })
export const removeNetwork = (id: string) => api<void>(`/attendance/networks/${id}`, { method: 'DELETE' })
export const shifts = () => api<Shift[]>('/attendance/shifts')
export type ShiftBody = { name: string; grace_minutes: number; early_leave_minutes: number; days: ShiftDay[] }
export const addShift = (body: ShiftBody) => api<Shift>('/attendance/shifts', { method: 'POST', body })
export const patchShift = (id: string, body: Partial<ShiftBody> & { is_active?: boolean; is_default?: true }) =>
  api<Shift>(`/attendance/shifts/${id}`, { method: 'PATCH', body })
export const holidays = (year: number) => api<Holiday[]>('/attendance/holidays', { query: { year } })
export const addHoliday = (body: { date: string; name: string }) => api<Holiday>('/attendance/holidays', { method: 'POST', body })
export const removeHoliday = (id: string) => api<void>(`/attendance/holidays/${id}`, { method: 'DELETE' })
export const rules = () => api<{ left_early_enabled: boolean }>('/attendance/rules')
export const putRules = (body: { left_early_enabled: boolean }) => api<{ left_early_enabled: boolean }>('/attendance/rules', { method: 'PUT', body })
