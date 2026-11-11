import { api } from './client'
import type { HrDashboard } from './types'

export const hr = () => api<HrDashboard>('/dashboard/hr')
export const unsentTimesheets = () => api<{ count: number; oldest: string | null }>('/me/timesheets-unsent')
