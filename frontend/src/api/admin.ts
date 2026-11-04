import { api } from './client'
import type { AdminSummary, AuditEntry, Page, Role, UserCreate, UserRow } from './types'

export type UserQuery = { q?: string; role?: string; status?: string; page?: number; page_size?: number }

export const listUsers = (query: UserQuery) => api<Page<UserRow>>('/users', { query })
export const createUser = (body: UserCreate) => api<UserRow>('/users', { method: 'POST', body })
export const setUserRoles = (id: string, roles: string[]) =>
  api<UserRow>(`/users/${id}/roles`, { method: 'PUT', body: { roles } })
export const deactivateUser = (id: string) => api<UserRow>(`/users/${id}/deactivate`, { method: 'POST' })
export const activateUser = (id: string) => api<UserRow>(`/users/${id}/activate`, { method: 'POST' })
export const resendInvite = (id: string) => api<UserRow>(`/users/${id}/resend-invite`, { method: 'POST' })
export const unlockUser = (id: string) => api<UserRow>(`/users/${id}/unlock`, { method: 'POST' })

export const listRoles = () => api<Role[]>('/roles')

export type AuditQuery = { action?: string; actor?: string; from?: string; to?: string; page?: number; page_size?: number }
export const listAudit = (query: AuditQuery) => api<Page<AuditEntry>>('/audit-logs', { query })

export const getSummary = () => api<AdminSummary>('/admin/summary')
