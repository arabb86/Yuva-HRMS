import { api } from './client'
import type { ExitCase, ExitListItem, ExitStatus, ExitSummary, ExitTemplateItem, ExitType, OwnerRole } from './types'

/* The employee */
export const getMine = () => api<ExitCase | null>('/me/exit')
export const resign = (requested_last_day: string, reason: string | null) =>
  api<ExitCase>('/me/resignation', { method: 'POST', body: { requested_last_day, reason } })
export const withdraw = () => api<void>('/me/resignation/withdraw', { method: 'POST' })
export const requestWithdraw = (reason: string) =>
  api<ExitCase>('/me/resignation/request-withdraw', { method: 'POST', body: { reason } })

/* Anyone who can see the exit */
export const forEmployee = (employeeId: string) => api<ExitCase | null>(`/employees/${employeeId}/exit`)
export const get = (id: string) => api<ExitCase>(`/exits/${id}`)
export const tick = (id: string, itemId: string, done: boolean, note?: string | null) =>
  api<ExitCase>(`/exits/${id}/items/${itemId}`, { method: 'PATCH', body: { done, ...(note !== undefined ? { note } : {}) } })
export const uploadItemFile = (id: string, itemId: string, file: File) => {
  const fd = new FormData()
  fd.append('file', file)
  return api<ExitCase>(`/exits/${id}/items/${itemId}/file`, { method: 'POST', body: fd })
}
export const itemFilePath = (id: string, itemId: string) => `/exits/${id}/items/${itemId}/file`

/* HR */
export type ExitFilter = '' | ExitStatus | 'letters'
export const list = (status: ExitFilter) => api<ExitListItem[]>('/exits', { query: { status } })
export const summary = () => api<ExitSummary>('/exits/summary')
export const start = (body: { employee_id: string; exit_type: ExitType; last_working_day: string; notice_given_on: string | null; reason: string | null }) =>
  api<ExitCase>('/exits', { method: 'POST', body })
export const accept = (id: string, last_working_day: string, notice_given_on: string | null) =>
  api<ExitCase>(`/exits/${id}/accept`, { method: 'POST', body: { last_working_day, notice_given_on } })
export const update = (id: string, body: Partial<{ exit_type: ExitType; last_working_day: string; notice_given_on: string | null; reason: string | null }>) =>
  api<ExitCase>(`/exits/${id}`, { method: 'PATCH', body })
export const cancel = (id: string, reason: string) => api<ExitCase>(`/exits/${id}/cancel`, { method: 'POST', body: { reason } })
export const complete = (id: string) => api<ExitCase>(`/exits/${id}/complete`, { method: 'POST' })

/* The relieving and experience letters */
export type LetterKind = 'relieving' | 'experience'
export const letterPreviewPath = (id: string, kind: LetterKind = 'relieving') => `/exits/${id}/letter-preview?kind=${kind}`
export const releaseLetter = (id: string, kind?: LetterKind) =>
  api<ExitCase>(`/exits/${id}/release-letter${kind ? `?kind=${kind}` : ''}`, { method: 'POST' })
export const emailLetter = (id: string, kind?: LetterKind) =>
  api<ExitCase>(`/exits/${id}/email-letter${kind ? `?kind=${kind}` : ''}`, { method: 'POST' })

/** absconding_count_from: the attendance go-live; the absconding flag counts absences from this date (12 Dec 2026). */
export type OffboardingSettings = { notice_period_days: number; absconding_count_from: string }
export const getSettings = () => api<OffboardingSettings>('/offboarding/settings')
export const updateSettings = (body: Partial<OffboardingSettings>) =>
  api<OffboardingSettings>('/offboarding/settings', { method: 'PATCH', body })
export const decideBuyout = (id: string, approved: boolean) =>
  api<ExitCase>(`/exits/${id}/buyout`, { method: 'POST', body: { approved } })
export const decideWithdraw = (id: string, approved: boolean, reason?: string) =>
  api<ExitCase>(`/exits/${id}/withdraw-decision`, { method: 'POST', body: { approved, ...(reason ? { reason } : {}) } })

/* Checklist template */
export const listTemplate = () => api<ExitTemplateItem[]>('/exit-checklist')
export const addTemplate = (body: { title: string; description: string | null; owner_role?: OwnerRole; file_required_label?: string | null }) =>
  api<ExitTemplateItem>('/exit-checklist', { method: 'POST', body })
export const updateTemplate = (id: string, body: Partial<Omit<ExitTemplateItem, 'id'>>) =>
  api<ExitTemplateItem>(`/exit-checklist/${id}`, { method: 'PATCH', body })
