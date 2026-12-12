import { api } from './client'
import type {
  AbscondingFlag,
  ExitListItem,
  TeamApprovals,
  TeamCandidate,
  TeamMember,
  TeamSummary,
} from './types'

export const getTeamSummary = () => api<TeamSummary>('/team/summary')
export const listTeamMembers = () => api<TeamMember[]>('/team/members')
export const listTeamCandidates = () => api<TeamCandidate[]>('/team/candidates')
export const addTeamMember = (employeeId: string) =>
  api<TeamMember>('/team/members', { method: 'POST', body: { employee_id: employeeId } })
export const removeTeamMember = (employeeId: string) =>
  api<void>(`/team/members/${employeeId}`, { method: 'DELETE' })
export const getTeamApprovals = () => api<TeamApprovals>('/team/approvals')
export const listTeamExits = () => api<ExitListItem[]>('/team/exits')
export const listAbscondingFlags = () => api<AbscondingFlag[]>('/team/absconding')
export const reportAbsconding = (employeeId: string, note: string) =>
  api<void>(`/team/absconding/${employeeId}/report`, { method: 'POST', body: { note } })
