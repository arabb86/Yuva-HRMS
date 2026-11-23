import { api } from './client'
import type { AccessReview, AdminSummary, AuditEntry, HrApprover, Page, PermissionInfo, Role, UserCreate, UserRow } from './types'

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
export type RoleBody = { name: string; description: string | null; permissions: string[] }
export const listPermissions = () => api<PermissionInfo[]>('/permissions')
export const createRole = (body: RoleBody) => api<Role>('/roles', { method: 'POST', body })
export const updateRole = (code: string, body: RoleBody) => api<Role>(`/roles/${code}`, { method: 'PUT', body })
export const deleteRole = (code: string) => api<void>(`/roles/${code}`, { method: 'DELETE' })

export const getHrApprover = () => api<HrApprover>('/admin/approvals/hr-requests')
export const setHrApprover = (user_id: string | null) => api<HrApprover>('/admin/approvals/hr-requests', { method: 'PUT', body: { user_id } })

export type AuditQuery = { action?: string; actor?: string; from?: string; to?: string; page?: number; page_size?: number }
export const listAudit = (query: AuditQuery) => api<Page<AuditEntry>>('/audit-logs', { query })

export const getSummary = () => api<AdminSummary>('/admin/summary')
export const getAccessReview = () => api<AccessReview>('/admin/access-review')
export const reviewHrGrant = (userId: string) => api<AccessReview>(`/admin/access-review/hr-grants/${userId}/reviewed`, { method: 'POST' })
