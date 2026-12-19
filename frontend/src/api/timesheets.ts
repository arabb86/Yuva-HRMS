import { api } from './client'
import type { LateTimesheetItem, MonthlyQueueItem, MonthlyTimesheet, Project, TaskCategory, Timesheet, TsMonth, TsReport } from './types'

export type EntryBody = { project_id: string | null; category_id: string; minutes: number; description: string }

/* The employee */
export const options = () => api<{ projects: Project[]; categories: TaskCategory[] }>('/me/timesheets/options')
export const myMonth = (month: string) => api<TsMonth>('/me/timesheets', { query: { month } })
export const myDay = (day: string) => api<Timesheet>(`/me/timesheets/${day}`)
export const save = (day: string, entries: EntryBody[]) => api<Timesheet>(`/me/timesheets/${day}`, { method: 'PUT', body: { entries } })
export const submit = (day: string) => api<Timesheet>(`/me/timesheets/${day}/submit`, { method: 'POST' })
export const recall = (day: string) => api<Timesheet>(`/me/timesheets/${day}/recall`, { method: 'POST' })

/* Review */
export const queue = (status: 'submitted' | 'approved' | 'rejected' | 'all', month?: string, hrOnly = false) =>
  api<Timesheet[]>('/timesheets', { query: { status, month, hr_only: hrOnly ? 'true' : undefined } })
export const summary = () => api<{ pending: number }>('/timesheets/summary')
export const approve = (id: string, note: string | null) => api<Timesheet>(`/timesheets/${id}/approve`, { method: 'POST', body: { note } })
export const reject = (id: string, note: string) => api<Timesheet>(`/timesheets/${id}/reject`, { method: 'POST', body: { note } })
export const approveMany = (ids: string[]) => api<{ approved: number; skipped: number }>('/timesheets/approve', { method: 'POST', body: { ids } })
export const reopen = (id: string, note: string) => api<Timesheet>(`/timesheets/${id}/reopen`, { method: 'POST', body: { note } })
export const employeeMonth = (id: string, month: string) => api<TsMonth>(`/timesheets/employees/${id}`, { query: { month } })
export const employeeDay = (id: string, day: string) => api<Timesheet>(`/timesheets/employees/${id}/${day}`)
export const report = (month: string) => api<TsReport>('/timesheets/report', { query: { month } })
export const csvPath = (month: string) => `/timesheets/entries.csv?month=${month}`

/* Monthly (from Jan 2027) */
export const myMonthly = (month: string) => api<MonthlyTimesheet>('/me/timesheets/monthly', { query: { month } })
export const submitMonthly = (month: string) => api<MonthlyTimesheet>(`/me/timesheets/monthly/${month}/submit`, { method: 'POST' })
export const monthlyQueue = (status: 'submitted' | 'manager_approved' | 'returned' | 'approved' | 'all', month?: string) =>
  api<MonthlyQueueItem[]>('/timesheets/monthly', { query: { status, month } })
export const lateMonthly = () => api<LateTimesheetItem[]>('/timesheets/monthly/late')
export const employeeMonthly = (id: string, month: string) => api<MonthlyTimesheet>(`/timesheets/monthly/employees/${id}`, { query: { month } })
export const approveMonthly = (id: string, note: string | null) => api<MonthlyTimesheet>(`/timesheets/monthly/${id}/approve`, { method: 'POST', body: { note } })
export const returnMonthly = (id: string, note: string) => api<MonthlyTimesheet>(`/timesheets/monthly/${id}/return`, { method: 'POST', body: { note } })
export const reopenMonthly = (id: string, note: string) => api<MonthlyTimesheet>(`/timesheets/monthly/${id}/reopen`, { method: 'POST', body: { note } })
export const hrSubmitMonthly = (employeeId: string, month: string, note: string) =>
  api<MonthlyTimesheet>(`/timesheets/monthly/employees/${employeeId}/${month}/submit`, { method: 'POST', body: { note } })

/* Setup */
export const projects = () => api<Project[]>('/timesheets/setup/projects')
export const addProject = (body: { name: string; client: string | null; description: string | null }) =>
  api<Project>('/timesheets/setup/projects', { method: 'POST', body })
export const editProject = (id: string, body: { name: string; client: string | null; description: string | null; is_active: boolean }) =>
  api<Project>(`/timesheets/setup/projects/${id}`, { method: 'PUT', body })
export const categories = () => api<TaskCategory[]>('/timesheets/setup/categories')
export const addCategory = (name: string) => api<TaskCategory>('/timesheets/setup/categories', { method: 'POST', body: { name } })
export const editCategory = (id: string, body: { name: string; is_active: boolean }) =>
  api<TaskCategory>(`/timesheets/setup/categories/${id}`, { method: 'PUT', body })
export const settings = () => api<{ discrepancy_minutes: number }>('/timesheets/setup/settings')
export const putSettings = (discrepancy_minutes: number) =>
  api<{ discrepancy_minutes: number }>('/timesheets/setup/settings', { method: 'PUT', body: { discrepancy_minutes } })
