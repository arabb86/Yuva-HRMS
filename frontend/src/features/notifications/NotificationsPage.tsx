import { useEffect, useState } from 'react'
import { Bell, CheckCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { listNotifications, type NotificationItem } from '@/api/notifications'
import { Button } from '@/components/ui'
import { cx } from '@/lib/cx'
import { useMarkAllRead, useMarkRead, useUnreadCount } from './queries'
import { areaMeta, formatNotificationTime } from './shared'

const PAGE_SIZE = 50

export function NotificationsPage() {
  const navigate = useNavigate()
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [items, setItems] = useState<NotificationItem[]>([])
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [hasMore, setHasMore] = useState(false)

  const { data: unreadData } = useUnreadCount(true)
  const markRead = useMarkRead()
  const markAllRead = useMarkAllRead()

  const unreadCount = unreadData?.count ?? 0

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    void listNotifications({ unread: unreadOnly, limit: PAGE_SIZE })
      .then((rows) => {
        if (cancelled) return
        setItems(rows)
        setHasMore(rows.length === PAGE_SIZE)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [unreadOnly])

  const loadMore = async () => {
    const last = items[items.length - 1]
    if (!last || loadingMore) return
    setLoadingMore(true)
    try {
      const more = await listNotifications({ unread: unreadOnly, before: last.created_at, limit: PAGE_SIZE })
      setItems((prev) => {
        const seen = new Set(prev.map((x) => x.id))
        return [...prev, ...more.filter((x) => !seen.has(x.id))]
      })
      setHasMore(more.length === PAGE_SIZE)
    } finally {
      setLoadingMore(false)
    }
  }

  const handleOpen = (item: NotificationItem) => {
    if (!item.read_at) {
      const now = new Date().toISOString()
      setItems((prev) =>
        unreadOnly
          ? prev.filter((x) => x.id !== item.id)
          : prev.map((x) => (x.id === item.id ? { ...x, read_at: now } : x)),
      )
      markRead.mutate(item.id)
    }
    if (item.link) {
      navigate(item.link)
    }
  }

  const handleMarkAll = () => {
    const now = new Date().toISOString()
    markAllRead.mutate(undefined, {
      onSuccess: () => {
        setItems((prev) => (unreadOnly ? [] : prev.map((x) => (x.read_at ? x : { ...x, read_at: now }))))
      },
    })
  }

  return (
    <div className="mx-auto max-w-[820px] space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-[26px] font-bold tracking-[-0.02em] text-ink">Notifications</h1>
          <p className="mt-1 text-[14px] text-ink-3">
            {unreadCount > 0 ? `${unreadCount} unread` : 'All caught up'}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-[10px] bg-surface-2 p-1 text-[13.5px] font-medium">
            <button
              type="button"
              onClick={() => setUnreadOnly(false)}
              className={cx(
                'rounded-[8px] px-3 py-1 transition-colors',
                !unreadOnly ? 'bg-surface text-ink shadow-card' : 'text-ink-2 hover:text-ink',
              )}
            >
              All
            </button>
            <button
              type="button"
              onClick={() => setUnreadOnly(true)}
              className={cx(
                'rounded-[8px] px-3 py-1 transition-colors',
                unreadOnly ? 'bg-surface text-ink shadow-card' : 'text-ink-2 hover:text-ink',
              )}
            >
              Unread only
            </button>
          </div>

          {unreadCount > 0 && (
            <Button variant="secondary" size="sm" busy={markAllRead.isPending} onClick={handleMarkAll}>
              <CheckCheck aria-hidden className="size-4" />
              Mark all as read
            </Button>
          )}
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl bg-surface shadow-card">
        {loading ? (
          <div className="divide-y divide-line p-4">
            {[0, 1, 2, 3, 4].map((i) => (
              <div key={i} className="flex items-center gap-3 py-3">
                <div className="skeleton size-9 shrink-0 rounded-xl" />
                <div className="flex-1 space-y-2">
                  <div className="skeleton h-4 w-3/4" />
                  <div className="skeleton h-3 w-1/5" />
                </div>
              </div>
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="px-6 py-16 text-center">
            <Bell aria-hidden className="mx-auto mb-3 size-8 text-ink-3/60" />
            <p className="text-[15px] font-semibold text-ink">
              {unreadOnly ? 'No unread notifications' : 'No notifications yet'}
            </p>
            <p className="mt-1 text-[14px] text-ink-3">
              {unreadOnly ? 'You’ve read everything.' : 'Updates on leave, timesheets, payslips and more will appear here.'}
            </p>
          </div>
        ) : (
          <div className="divide-y divide-line">
            {items.map((item) => {
              const meta = areaMeta(item.area)
              const Icon = meta.icon
              const unread = !item.read_at
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleOpen(item)}
                  className={cx(
                    'flex w-full items-start gap-3.5 px-5 py-4 text-left transition-colors hover:bg-surface-2 focus-visible:bg-surface-2 focus-visible:outline-none',
                    unread && 'bg-accent-soft/45',
                  )}
                >
                  <span aria-hidden className={cx('mt-0.5 grid size-9 shrink-0 place-items-center rounded-xl', meta.tile)}>
                    <Icon className="size-[18px]" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className={cx('block text-[14.5px] leading-snug text-ink', unread && 'font-medium')}>
                      {item.text}
                    </span>
                    <span className="mt-1 block text-[12.5px] text-ink-3">
                      {meta.label} · {formatNotificationTime(item.created_at)}
                    </span>
                  </span>
                  {unread && (
                    <span aria-label="Unread" className="mt-2 size-2.5 shrink-0 rounded-full bg-accent" />
                  )}
                </button>
              )
            })}
          </div>
        )}
      </div>

      {hasMore && !loading && (
        <div className="flex justify-center">
          <Button variant="secondary" busy={loadingMore} onClick={() => void loadMore()}>
            Load more
          </Button>
        </div>
      )}
    </div>
  )
}
