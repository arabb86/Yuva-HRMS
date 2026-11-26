import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  getUnreadCount,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '@/api/notifications'

export const NOTIFICATION_KEYS = {
  all: ['notifications'] as const,
  unreadCount: ['notifications', 'unread-count'] as const,
  panel: ['notifications', 'panel'] as const,
  page: (unreadOnly: boolean) => ['notifications', 'page', unreadOnly] as const,
}

export function useUnreadCount(enabled: boolean) {
  return useQuery({
    queryKey: NOTIFICATION_KEYS.unreadCount,
    queryFn: getUnreadCount,
    enabled,
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
    staleTime: 15_000,
  })
}

export function usePanelNotifications(enabled: boolean) {
  return useQuery({
    queryKey: NOTIFICATION_KEYS.panel,
    queryFn: () => listNotifications({ limit: 20 }),
    enabled,
    staleTime: 10_000,
  })
}

export function useMarkRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => markNotificationRead(id),
    meta: { skipNotificationRefresh: true },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: NOTIFICATION_KEYS.all })
    },
  })
}

export function useMarkAllRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => markAllNotificationsRead(),
    meta: { skipNotificationRefresh: true },
    onSuccess: () => {
      qc.setQueryData(NOTIFICATION_KEYS.unreadCount, { count: 0 })
      void qc.invalidateQueries({ queryKey: NOTIFICATION_KEYS.all })
    },
  })
}
