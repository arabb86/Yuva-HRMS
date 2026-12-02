import { useCallback, useEffect, useRef, useState } from 'react'
import { Bell, CheckCheck } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'

import { listNotifications, type NotificationItem } from '@/api/notifications'
import { useToast } from '@/components/toast'
import { useAuth } from '@/features/auth/AuthProvider'
import { cx } from '@/lib/cx'
import { useMarkAllRead, useMarkRead, usePanelNotifications, useUnreadCount } from './queries'
import { areaMeta, formatNotificationTime } from './shared'

export function NotificationBell() {
  const { me } = useAuth()
  const navigate = useNavigate()
  const toast = useToast()
  const [open, setOpen] = useState(false)

  const containerRef = useRef<HTMLDivElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  const prevCountRef = useRef<number | null>(null)
  const seenIdsRef = useRef<Set<string>>(new Set())
  const lastSeenAtRef = useRef<string | null>(null)
  const userIdRef = useRef<string | null>(null)

  const { data: unreadData } = useUnreadCount(Boolean(me))
  const { data: items, isLoading } = usePanelNotifications(Boolean(me) && open)
  const markRead = useMarkRead()
  const markAllRead = useMarkAllRead()

  const unreadCount = unreadData?.count ?? 0

  // Reset session tracking whenever the signed-in user changes.
  useEffect(() => {
    const uid = me?.user_id ?? null
    if (userIdRef.current !== uid) {
      userIdRef.current = uid
      prevCountRef.current = null
      seenIdsRef.current = new Set()
      lastSeenAtRef.current = null
      setOpen(false)
    }
  }, [me?.user_id])

  const openNotification = useCallback(
    (item: NotificationItem) => {
      setOpen(false)
      if (!item.read_at) {
        markRead.mutate(item.id)
      }
      if (item.link) {
        navigate(item.link)
      }
    },
    [markRead, navigate],
  )

  // Pop-up toasts when unread count increases during an active session (never on initial sign-in load).
  useEffect(() => {
    if (unreadData === undefined) return
    const next = unreadData.count
    const prev = prevCountRef.current
    prevCountRef.current = next

    if (prev === null) {
      lastSeenAtRef.current = new Date().toISOString()
      return
    }

    if (next <= prev) return

    let cancelled = false
    const since = lastSeenAtRef.current
    void listNotifications({ unread: true, limit: 10 }).then((fresh) => {
      if (cancelled) return
      const newer = fresh.filter(
        (n) => !seenIdsRef.current.has(n.id) && (!since || n.created_at > since),
      )
      if (fresh.length > 0 && (!lastSeenAtRef.current || fresh[0].created_at > lastSeenAtRef.current)) {
        lastSeenAtRef.current = fresh[0].created_at
      }
      if (newer.length === 0) return

      for (const n of newer) seenIdsRef.current.add(n.id)
      const shown = newer.slice(0, 3)
      for (const n of shown) {
        toast('good', n.text, {
          onClick: () => openNotification(n),
        })
      }
      if (newer.length > 3) {
        const extra = newer.length - 3
        toast('good', `and ${extra} more ${extra === 1 ? 'notification' : 'notifications'}`, {
          onClick: () => navigate('/notifications'),
        })
      }
    })
    return () => {
      cancelled = true
    }
  }, [unreadData, toast, openNotification, navigate])

  // Close on Escape or outside click; support ArrowUp / ArrowDown navigation inside the panel.
  useEffect(() => {
    if (!open) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        setOpen(false)
        buttonRef.current?.focus()
        return
      }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        const buttons = listRef.current?.querySelectorAll<HTMLButtonElement>('[data-notif-item]')
        if (!buttons || buttons.length === 0) return
        const idx = Array.from(buttons).indexOf(document.activeElement as HTMLButtonElement)
        if (e.key === 'ArrowDown') {
          e.preventDefault()
          buttons[idx < 0 ? 0 : (idx + 1) % buttons.length]?.focus()
        } else {
          e.preventDefault()
          buttons[idx <= 0 ? buttons.length - 1 : idx - 1]?.focus()
        }
      }
    }
    const onPointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    document.addEventListener('mousedown', onPointerDown)
    return () => {
      window.removeEventListener('keydown', onKeyDown)
      document.removeEventListener('mousedown', onPointerDown)
    }
  }, [open])

  if (!me) return null

  const badge = unreadCount > 9 ? '9+' : String(unreadCount)
  const label = unreadCount > 0 ? `Notifications, ${unreadCount} unread` : 'Notifications'

  return (
    <div ref={containerRef} className="relative">
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-label={label}
        aria-expanded={open}
        aria-haspopup="dialog"
        className="relative grid size-10 place-items-center rounded-full text-ink-2 transition-colors hover:bg-surface-2 hover:text-ink"
      >
        <Bell aria-hidden className="size-[20px]" />
        {unreadCount > 0 && (
          <span
            aria-hidden
            className="tabular absolute top-1 right-1 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-accent px-1 text-[11px] font-bold leading-none text-ink ring-2 ring-surface"
          >
            {badge}
          </span>
        )}
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Notifications"
          className="animate-pop fixed inset-x-0 top-16 z-50 flex max-h-[calc(100dvh-5rem)] flex-col border-b border-line bg-surface shadow-pop sm:absolute sm:inset-x-auto sm:top-full sm:right-0 sm:mt-2 sm:max-h-[min(540px,calc(100dvh-6rem))] sm:w-[400px] sm:rounded-2xl sm:border"
        >
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <h2 className="text-[15px] font-semibold text-ink">Notifications</h2>
            {unreadCount > 0 && (
              <button
                type="button"
                disabled={markAllRead.isPending}
                onClick={() => markAllRead.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-[13px] font-medium text-brand hover:bg-brand-soft disabled:opacity-50"
              >
                <CheckCheck aria-hidden className="size-3.5" />
                Mark all as read
              </button>
            )}
          </div>

          <div ref={listRef} className="flex-1 overflow-y-auto divide-y divide-line">
            {isLoading ? (
              <div className="space-y-3 p-4">
                {[0, 1, 2].map((i) => (
                  <div key={i} className="flex items-center gap-3">
                    <div className="skeleton size-9 shrink-0 rounded-xl" />
                    <div className="flex-1 space-y-2">
                      <div className="skeleton h-3.5 w-4/5" />
                      <div className="skeleton h-3 w-1/4" />
                    </div>
                  </div>
                ))}
              </div>
            ) : !items || items.length === 0 ? (
              <div className="px-6 py-10 text-center">
                <Bell aria-hidden className="mx-auto mb-2 size-7 text-ink-3/60" />
                <p className="text-[14px] font-medium text-ink">You’re all caught up</p>
                <p className="mt-0.5 text-[13px] text-ink-3">Updates on leave, timesheets, payslips and more will show up here.</p>
              </div>
            ) : (
              items.map((item) => {
                const meta = areaMeta(item.area)
                const Icon = meta.icon
                const unread = !item.read_at
                return (
                  <button
                    key={item.id}
                    type="button"
                    data-notif-item
                    onClick={() => openNotification(item)}
                    className={cx(
                      'flex w-full items-start gap-3 px-4 py-3 text-left transition-colors hover:bg-surface-2 focus-visible:bg-surface-2 focus-visible:outline-none',
                      unread && 'bg-accent-soft/45',
                    )}
                  >
                    <span aria-hidden className={cx('mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl', meta.tile)}>
                      <Icon className="size-4" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className={cx('block text-[13.5px] leading-snug text-ink', unread && 'font-medium')}>
                        {item.text}
                      </span>
                      <span className="mt-1 block text-[12px] text-ink-3">{formatNotificationTime(item.created_at)}</span>
                    </span>
                    {unread && (
                      <span aria-label="Unread" className="mt-2 size-2 shrink-0 rounded-full bg-accent" />
                    )}
                  </button>
                )
              })
            )}
          </div>

          <div className="border-t border-line px-4 py-2.5 text-center">
            <Link
              to="/notifications"
              onClick={() => setOpen(false)}
              className="inline-block rounded-lg px-3 py-1 text-[13.5px] font-semibold text-brand hover:bg-brand-soft"
            >
              View all notifications
            </Link>
          </div>
        </div>
      )}
    </div>
  )
}
