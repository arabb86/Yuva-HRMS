import { api } from './client'

export type NotificationArea =
  | 'leave'
  | 'timesheets'
  | 'attendance'
  | 'payroll'
  | 'training'
  | 'onboarding'
  | 'offboarding'
  | (string & {})

export type NotificationItem = {
  id: string
  kind: string
  area: NotificationArea
  text: string
  link: string | null
  entity_type: string | null
  entity_id: string | null
  created_at: string
  read_at: string | null
}

export type UnreadCountResponse = {
  count: number
}

export type MarkAllReadResponse = {
  updated: number
}

export function listNotifications(params: { unread?: boolean; before?: string; limit?: number } = {}) {
  return api<NotificationItem[]>('/notifications', {
    query: {
      unread: params.unread ? 'true' : undefined,
      before: params.before,
      limit: params.limit ?? 20,
    },
  })
}

export function getUnreadCount() {
  return api<UnreadCountResponse>('/notifications/unread-count')
}

export function markNotificationRead(id: string) {
  return api<NotificationItem>(`/notifications/${id}/read`, { method: 'POST' })
}

export function markAllNotificationsRead() {
  return api<MarkAllReadResponse>('/notifications/read-all', { method: 'POST' })
}
