import { useEffect, useMemo, useRef, useState } from 'react'
import { CornerDownLeft, KeyRound, LogOut, Monitor, Moon, Search, Sun, UserPlus, type LucideIcon } from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { cx } from '@/lib/cx'
import { applyTheme } from '@/lib/theme'
import { useAuth } from '@/features/auth/AuthProvider'
import { NAV_ITEMS } from './nav'

type Command = { id: string; label: string; hint?: string; icon: LucideIcon; run: () => void; group: string }

/** Ctrl+K / ⌘K: jump to any page or run a common action. */
export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const navigate = useNavigate()
  const { can, signOut } = useAuth()

  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (open && !el.open) {
      el.showModal()
      requestAnimationFrame(() => input.current?.focus())
    }
    if (!open && el.open) el.close()
  }, [open])

  const commands = useMemo<Command[]>(() => {
    const go = (to: string) => () => navigate(to)
    const pages: Command[] = NAV_ITEMS
      .filter((i) => !i.permission || can(i.permission))
      .map((i) => ({
        id: i.to,
        // "Requests" alone is ambiguous here, so HR's pages carry their module: "Leave · Requests".
        label: i.label === i.module || i.label.startsWith('My ') ? i.label : `${i.module} · ${i.label}`,
        hint: i.phase !== undefined ? `Coming in phase ${i.phase}` : i.module,
        icon: i.icon,
        run: go(i.to),
        group: 'Pages',
      }))
    const actions: Command[] = [
      ...(can('users.write') ? [{ id: 'add-user', label: 'Add a user', icon: UserPlus, run: go('/admin/users?new=1'), group: 'Actions' }] : []),
      { id: 'pw', label: 'Change my password', icon: KeyRound, run: go('/change-password'), group: 'Actions' },
      { id: 'light', label: 'Use light theme', icon: Sun, run: () => applyTheme('light'), group: 'Actions' },
      { id: 'dark', label: 'Use dark theme', icon: Moon, run: () => applyTheme('dark'), group: 'Actions' },
      { id: 'system', label: 'Match system theme', icon: Monitor, run: () => applyTheme('system'), group: 'Actions' },
      { id: 'out', label: 'Sign out', icon: LogOut, run: () => { signOut().then(() => navigate('/login')) }, group: 'Actions' },
    ]
    return [...actions, ...pages]
  }, [can, navigate, signOut])

  const q = query.trim().toLowerCase()
  const results = q ? commands.filter((c) => c.label.toLowerCase().includes(q) || c.hint?.toLowerCase().includes(q)) : commands
  const safeActive = Math.min(active, Math.max(results.length - 1, 0))

  const close = () => {
    setQuery('')
    setActive(0)
    onClose()
  }
  const run = (c: Command | undefined) => {
    if (!c) return
    close()
    c.run()
  }

  return (
    <dialog
      ref={ref}
      onClose={close}
      onCancel={(e) => { e.preventDefault(); close() }}
      onClick={(e) => { if (e.target === e.currentTarget) close() }}
      aria-label="Search and jump to"
      className="mx-auto mt-[12vh] w-[calc(100%-32px)] max-w-[560px] rounded-2xl bg-surface p-0 text-ink shadow-pop"
    >
      {open && (
        <div className="animate-pop">
          <div className="flex items-center gap-3 border-b border-line px-4">
            <Search aria-hidden className="size-[18px] text-ink-3" />
            <input
              ref={input}
              value={query}
              onChange={(e) => { setQuery(e.target.value); setActive(0) }}
              onKeyDown={(e) => {
                if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, results.length - 1)) }
                if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
                if (e.key === 'Enter') { e.preventDefault(); run(results[safeActive]) }
              }}
              placeholder="Search pages and actions"
              role="combobox"
              aria-expanded="true"
              aria-controls="cmd-list"
              aria-activedescendant={results[safeActive] ? `cmd-${results[safeActive].id}` : undefined}
              className="h-14 flex-1 bg-transparent text-[15px] outline-none placeholder:text-ink-3"
            />
            <kbd className="rounded-md bg-surface-2 px-1.5 py-0.5 text-[12px] font-semibold text-ink-3">Esc</kbd>
          </div>
          <ul id="cmd-list" role="listbox" className="max-h-[50vh] overflow-y-auto p-2">
            {results.length === 0 && <li className="px-3 py-8 text-center text-ink-3">Nothing matches “{query}”.</li>}
            {results.map((c, i) => (
              <li
                key={c.id}
                id={`cmd-${c.id}`}
                role="option"
                aria-selected={i === safeActive}
                onMouseEnter={() => setActive(i)}
                onClick={() => run(c)}
                className={cx('flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5', i === safeActive && 'bg-surface-2')}
              >
                <c.icon aria-hidden className="size-[18px] text-ink-3" />
                <span className="flex-1 font-medium">{c.label}</span>
                {c.hint && <span className="text-[13px] text-ink-3">{c.hint}</span>}
                {i === safeActive && <CornerDownLeft aria-hidden className="size-4 text-ink-3" />}
              </li>
            ))}
          </ul>
        </div>
      )}
    </dialog>
  )
}
