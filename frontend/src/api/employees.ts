import { api, downloadFile } from './client'
import type {
  DocumentCategory,
  EmergencyContact,
  EmployeeDetail,
  EmployeeDocument,
  EmployeeListItem,
  EmploymentType,
  FormerEmployee,
  HistoryItem,
  OrgItem,
  OrgKind,
  Page,
  PersonRef,
} from './types'

/* Organisation lists */
export const listOrg = (kind: OrgKind, includeInactive = true) =>
  api<OrgItem[]>(`/${kind}`, { query: { include_inactive: String(includeInactive) } })
export const createOrg = (kind: OrgKind, body: { name: string; address?: string | null }) =>
  api<OrgItem>(`/${kind}`, { method: 'POST', body })
export const updateOrg = (kind: OrgKind, id: string, body: { name?: string; address?: string | null; is_active?: boolean }) =>
  api<OrgItem>(`/${kind}/${id}`, { method: 'PATCH', body })

/* Directory */
export type EmployeeQuery = {
  q?: string
  department_id?: string
  designation_id?: string
  location_id?: string
  employment_type?: string
  manager_id?: string
  status?: 'active' | 'exited' | 'all'
  sort?: 'id' | 'name' | 'joining'
  page?: number
  page_size?: number
}
export const listEmployees = (query: EmployeeQuery) => api<Page<EmployeeListItem>>('/employees', { query })
export const listManagers = () => api<PersonRef[]>('/employees/managers')

export type EmployeeCreate = {
  full_name: string
  /** Only for HR and the person themselves; empty for managers and others (25 Nov 2026). */
  personal_email: string | null
  work_email?: string | null
  mobile?: string | null
  date_of_joining: string
  employment_type: EmploymentType
  department_id?: string | null
  designation_id?: string | null
  location_id?: string | null
  reporting_manager_id?: string | null
  is_fresher?: boolean
  experience_years?: number | null
  experience_months?: number | null
  skip_onboarding?: boolean
  /** Roles they start with; Employee if left out (23 Nov 2026). */
  roles?: string[]
  previous_employee_id?: string | null
}
export const listFormerForRehire = () => api<FormerEmployee[]>('/employees/former-for-rehire')
export const createEmployee = (body: EmployeeCreate) => api<EmployeeDetail>('/employees', { method: 'POST', body })

/* One employee */
export const getEmployee = (id: string) => api<EmployeeDetail>(`/employees/${id}`)
export const getMyProfile = () => api<EmployeeDetail>('/me/profile')
export const updateEmployee = (id: string, body: Record<string, unknown>) =>
  api<EmployeeDetail>(`/employees/${id}`, { method: 'PATCH', body })
export const updateMyProfile = (body: Record<string, unknown>) => api<EmployeeDetail>('/me/profile', { method: 'PATCH', body })
export const setEmergencyContacts = (id: string, contacts: EmergencyContact[]) =>
  api<EmployeeDetail>(`/employees/${id}/emergency-contacts`, { method: 'PUT', body: { contacts } })
export const revealPan = (id: string) => api<{ pan: string | null }>(`/employees/${id}/pan/reveal`, { method: 'POST' })
export const revealBankAccount = (id: string) =>
  api<{ account_number: string | null }>(`/employees/${id}/bank-account/reveal`, { method: 'POST' })
export const getHistory = (id: string, page = 1) => api<Page<HistoryItem>>(`/employees/${id}/history`, { query: { page } })

/* Documents */
export const listDocuments = (id: string) => api<EmployeeDocument[]>(`/employees/${id}/documents`)
export function uploadDocument(id: string, file: File, category: DocumentCategory, title: string) {
  const form = new FormData()
  form.append('file', file)
  form.append('category', category)
  if (title.trim()) form.append('title', title.trim())
  return api<EmployeeDocument[]>(`/employees/${id}/documents`, { method: 'POST', body: form })
}
export const removeDocument = (id: string, docId: string) => api<void>(`/employees/${id}/documents/${docId}`, { method: 'DELETE' })
export const downloadDocument = (id: string, doc: EmployeeDocument) =>
  downloadFile(`/employees/${id}/documents/${doc.id}/download`, doc.original_filename)
