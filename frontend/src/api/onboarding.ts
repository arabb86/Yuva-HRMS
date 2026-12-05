import { api, downloadFile, fetchFile } from './client'
import type {
  DocumentType, EmergencyContact, EmployeeDocument, LetterContent, LetterTextFull, LetterTextItem, OfferLetterView, OfferSignatory, OnboardingListItem,
  OnboardingSummary, OnboardingView, RoleChoice,
} from './types'

/* The new hire */
export const getMine = () => api<OnboardingView>('/onboarding/me')
export const saveMine = (body: Record<string, unknown>) => api<OnboardingView>('/onboarding/me', { method: 'PATCH', body })
export const saveMyContacts = (contacts: EmergencyContact[]) =>
  api<OnboardingView>('/onboarding/me/emergency-contacts', { method: 'PUT', body: { contacts } })
export function uploadMine(file: File, typeId: string) {
  const form = new FormData()
  form.append('file', file)
  form.append('document_type_id', typeId)
  return api<OnboardingView>('/onboarding/me/documents', { method: 'POST', body: form })
}
export const removeMine = (docId: string) => api<OnboardingView>(`/onboarding/me/documents/${docId}`, { method: 'DELETE' })
export const downloadMine = (doc: EmployeeDocument) => downloadFile(`/onboarding/me/documents/${doc.id}/download`, doc.original_filename)
export const submitMine = () => api<OnboardingView>('/onboarding/me/submit', { method: 'POST' })

/* The offer letter round (19 Nov 2026) */
export function uploadSignedOffer(file: File) {
  const form = new FormData()
  form.append('file', file)
  return api<OnboardingView>('/onboarding/me/signed-offer', { method: 'POST', body: form })
}
export const downloadMyFile = (docId: string, filename: string) => downloadFile(`/onboarding/me/documents/${docId}/download`, filename)
/* HR writes the letter (3 Dec 2026) */
export const getOfferLetter = (id: string) => api<OfferLetterView>(`/onboarding/${id}/offer-letter`)
export const saveOfferDraft = (id: string, content: LetterContent, basedOnId: string | null) =>
  api<unknown>(`/onboarding/${id}/offer-letter-draft`, { method: 'PUT', body: { content, based_on_id: basedOnId } })
export const previewOffer = (id: string, name: string, content: LetterContent) =>
  downloadFile(`/onboarding/${id}/offer-preview`, `Offer letter - ${name}.pdf`, { method: 'POST', body: { content } })
export const listLetterTexts = () => api<LetterTextItem[]>('/letter-texts')
export const getLetterText = (id: string) => api<LetterTextFull>(`/letter-texts/${id}`)
export const saveLetterText = (name: string, content: LetterContent) => api<LetterTextItem>('/letter-texts', { method: 'POST', body: { name, content } })
export const employeeFilePath = (empId: string, docId: string) => `/employees/${empId}/documents/${docId}/download`
export const releaseOffer = (id: string, content: LetterContent) =>
  api<OnboardingView>(`/onboarding/${id}/release-offer`, { method: 'POST', body: { content } })
export const returnSignedOffer = (id: string, note: string) =>
  api<OnboardingView>(`/onboarding/${id}/return-signed-offer`, { method: 'POST', body: { note } })

/* HR */
export type OnboardingFilter = '' | 'invited' | 'in_progress' | 'submitted' | 'offer_released' | 'offer_signed' | 'returned' | 'overdue' | 'cancelled'
export const list = (status: OnboardingFilter, q?: string) => api<OnboardingListItem[]>('/onboarding', { query: { status, q } })
export const summary = () => api<OnboardingSummary>('/onboarding/summary')
export const get = (id: string) => api<OnboardingView>(`/onboarding/${id}`)
export const review = (id: string, docId: string, status: 'verified' | 'rejected', note?: string) =>
  api<OnboardingView>(`/onboarding/${id}/documents/${docId}/review`, { method: 'POST', body: { status, note: note || null } })
export const sendBack = (id: string, note: string) => api<OnboardingView>(`/onboarding/${id}/return`, { method: 'POST', body: { note } })
export const assignableRoles = () => api<RoleChoice[]>('/onboarding/roles')
export const setRoles = (id: string, roles: string[]) => api<OnboardingView>(`/onboarding/${id}/roles`, { method: 'PUT', body: { roles } })
export const activate = (id: string) => api<OnboardingView>(`/onboarding/${id}/activate`, { method: 'POST' })
export const flag = (id: string, note: string) => api<OnboardingView>(`/onboarding/${id}/flag`, { method: 'POST', body: { note: note || null } })
export const resendInvite = (id: string) => api<OnboardingView>(`/onboarding/${id}/resend-invite`, { method: 'POST' })
export const inviteReminder = (id: string) => api<OnboardingView>(`/onboarding/${id}/invite-reminder`, { method: 'POST' })
export const changeJoiningDate = (id: string, date_of_joining: string, note?: string) =>
  api<OnboardingView>(`/onboarding/${id}/change-joining-date`, { method: 'POST', body: { date_of_joining, note: note || null } })
export const cancelOnboarding = (id: string, note: string) =>
  api<OnboardingView>(`/onboarding/${id}/cancel`, { method: 'POST', body: { note } })

/* Settings */
export const getSettings = () => api<{ reminder_offset_days: number }>('/onboarding/settings')
export const putSettings = (reminder_offset_days: number) =>
  api<{ reminder_offset_days: number }>('/onboarding/settings', { method: 'PUT', body: { reminder_offset_days } })
export const getOfferSignatory = () => api<OfferSignatory>('/onboarding/offer-signatory')
export function putOfferSignatory(directorName: string, directorDesignation: string, signature?: File | null) {
  const form = new FormData()
  form.append('director_name', directorName)
  form.append('director_designation', directorDesignation)
  if (signature) form.append('signature', signature)
  return api<OfferSignatory>('/onboarding/offer-signatory', { method: 'PUT', body: form })
}
export const fetchOfferSignature = () => fetchFile('/onboarding/offer-signatory/signature')
export const listTypes = () => api<DocumentType[]>('/document-types')
export const createType = (body: { name: string; description?: string | null; is_mandatory?: boolean }) =>
  api<DocumentType>('/document-types', { method: 'POST', body })
export const updateType = (id: string, body: Partial<Pick<DocumentType, 'name' | 'description' | 'is_mandatory' | 'is_active'>>) =>
  api<DocumentType>(`/document-types/${id}`, { method: 'PATCH', body })
