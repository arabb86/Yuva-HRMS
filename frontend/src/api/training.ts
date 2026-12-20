import { api } from './client'
import type { Program, ProgramListItem, ProgramStatus, TrainingAssignment, TrainingDetail, TrainingRecommendation } from './types'

export type ProgramBody = {
  title: string; description: string | null; for_new_joiners: boolean; is_mandatory?: boolean; due_days: number | null
  pass_mark_percent?: number; max_attempts?: number
}
export type StepBody = {
  kind: 'text' | 'link' | 'quiz'; title: string; body: string | null; url: string | null
  quiz_questions?: { question: string; options: string[]; correct_index: number }[] | null
}
export type TrackQuery = { program_id?: string; department_id?: string; state?: string; q?: string }

/* The employee */
export const mine = () => api<TrainingAssignment[]>('/me/training')
export const myOne = (id: string) => api<TrainingDetail>(`/me/training/${id}`)
export const tick = (id: string, stepId: string, done: boolean) =>
  api<TrainingDetail>(`/me/training/${id}/steps/${stepId}`, { method: 'PUT', body: { done } })
export const submitQuiz = (id: string, stepId: string, answers: number[]) =>
  api<TrainingDetail>(`/me/training/${id}/steps/${stepId}/quiz`, { method: 'POST', body: { answers } })
export const myFilePath = (id: string, stepId: string) => `/me/training/${id}/steps/${stepId}/file`

/* Programs (HR) */
export const programs = (status?: 'all' | ProgramStatus) => api<ProgramListItem[]>('/training/programs', { query: { status } })
export const program = (id: string) => api<Program>(`/training/programs/${id}`)
export const createProgram = (body: ProgramBody) => api<Program>('/training/programs', { method: 'POST', body })
export const updateProgram = (id: string, body: ProgramBody & { status?: ProgramStatus }) =>
  api<Program>(`/training/programs/${id}`, { method: 'PUT', body })
export const deleteProgram = (id: string) => api<void>(`/training/programs/${id}`, { method: 'DELETE' })
export const addStep = (id: string, body: StepBody) => api<Program>(`/training/programs/${id}/steps`, { method: 'POST', body })
export function addDocument(id: string, file: File, title: string, body: string) {
  const form = new FormData()
  form.append('file', file)
  if (title.trim()) form.append('title', title.trim())
  if (body.trim()) form.append('body', body.trim())
  return api<Program>(`/training/programs/${id}/documents`, { method: 'POST', body: form })
}
export const updateStep = (id: string, stepId: string, body: { title: string; body: string | null; url: string | null }) =>
  api<Program>(`/training/programs/${id}/steps/${stepId}`, { method: 'PUT', body })
export const deleteStep = (id: string, stepId: string) => api<Program>(`/training/programs/${id}/steps/${stepId}`, { method: 'DELETE' })
export const reorder = (id: string, step_ids: string[]) => api<Program>(`/training/programs/${id}/order`, { method: 'PUT', body: { step_ids } })
export const filePath = (id: string, stepId: string) => `/training/programs/${id}/steps/${stepId}/file`
export const assign = (id: string, body: { employee_ids: string[]; department_ids: string[]; due_date: string | null }) =>
  api<{ added: number; already_assigned: number; names: string[] }>(`/training/programs/${id}/assign`, { method: 'POST', body })

/* Progress */
export const track = (query: TrackQuery) => api<TrainingAssignment[]>('/training/assignments', { query })
export const assignment = (id: string) => api<TrainingDetail>(`/training/assignments/${id}`)
export const complete = (id: string, note: string, file: File) => {
  const form = new FormData()
  form.append('note', note)
  form.append('file', file)
  return api<TrainingDetail>(`/training/assignments/${id}/complete`, { method: 'POST', body: form })
}
export const evidencePath = (id: string) => `/training/assignments/${id}/evidence`
export const allowAttempt = (id: string, note: string) => api<TrainingDetail>(`/training/assignments/${id}/allow-attempt`, { method: 'POST', body: { note } })
export const changeDueDate = (id: string, due_date: string, note: string) => api<TrainingDetail>(`/training/assignments/${id}/due-date`, { method: 'POST', body: { due_date, note } })
export const requireRetake = (id: string, note: string) => api<TrainingDetail>(`/training/assignments/${id}/retake`, { method: 'POST', body: { note } })
export const escalate = (id: string, note: string) => api<TrainingDetail>(`/training/assignments/${id}/escalate`, { method: 'POST', body: { note } })
export const assignRefresher = (id: string, body: { due_date: string | null; note: string }) =>
  api<TrainingDetail>(`/training/assignments/${id}/refresher`, { method: 'POST', body })
export const unassign = (id: string) => api<void>(`/training/assignments/${id}`, { method: 'DELETE' })

/* Recommendations */
export const teamRecommendations = () => api<TrainingRecommendation[]>('/team/training/recommendations')
export const recommendTraining = (body: { employee_ids: string[]; topic: string; reason: string }) =>
  api<TrainingRecommendation[]>('/team/training/recommendations', { method: 'POST', body })
export const hrRecommendations = () => api<TrainingRecommendation[]>('/training/recommendations')
export const decideRecommendation = (id: string, body: { status: 'assigned' | 'not_now'; note: string }) =>
  api<TrainingRecommendation>(`/training/recommendations/${id}/decide`, { method: 'POST', body })
