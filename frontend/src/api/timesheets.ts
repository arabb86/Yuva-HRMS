import { api } from './client'
import type { Project, TaskCategory, Timesheet, TsMonth, TsReport } from './types'

export type Scope = 'all' | 'team'
export type EntryBody = { project_id: string | null; category_id: string; minutes: number; description: string }

/* The employee */
export const options = () => api<{ projects: Project[]; categories: TaskCategory[] }>('/me/timesheets/options')
export const myMonth = (month: string) => api<TsMonth>('/me/timesheets', { query: { month } })
export const myDay = (day: string) => api<Timesheet>(`/me/timesheets/${day}`)
export const save = (day: string, entries: EntryBody[]) => api<Timesheet>(`/me/timesheets/${day}`, { method: 'PUT', body: { entries } })
export const submit = (day: string) => api<Timesheet>(`/me/timesheets/${day}/submit`, { method: 'POST' })
export const recall = (day: string) => api<Timesheet>(`/me/timesheets/${day}/recall`, { method: 'POST' })

/* Review */
export const queue = (status: 'submitted' | 'approved' | 'rejected' | 'all', scope: Scope, month?: string) =>
  api<Timesheet[]>('/timesheets', { query: { status, scope, month } })
export const summary = (scope: Scope) => api<{ pending: number }>('/timesheets/summary', { query: { scope } })
export const approve = (id: string, note: string | null) => api<Timesheet>(`/timesheets/${id}/approve`, { method: 'POST', body: { note } })
export const reject = (id: string, note: string) => api<Timesheet>(`/timesheets/${id}/reject`, { method: 'POST', body: { note } })
export const approveMany = (ids: string[]) => api<{ approved: number; skipped: number }>('/timesheets/approve', { method: 'POST', body: { ids } })
export const reopen = (id: string, note: string) => api<Timesheet>(`/timesheets/${id}/reopen`, { method: 'POST', body: { note } })
export const employeeMonth = (id: string, month: string) => api<TsMonth>(`/timesheets/employees/${id}`, { query: { month } })
export const employeeDay = (id: string, day: string) => api<Timesheet>(`/timesheets/employees/${id}/${day}`)
export const report = (month: string, scope: Scope) => api<TsReport>('/timesheets/report', { query: { month, scope } })
export const csvPath = (month: string, scope: Scope) => `/timesheets/entries.csv?month=${month}&scope=${scope}`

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
