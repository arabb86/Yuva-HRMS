import { useEffect, useRef, useState } from 'react'
import { ChevronDown } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'

import { useAuth } from '@/features/auth/AuthProvider'
import { cx } from '@/lib/cx'
import { activeItem, visibleModules } from './nav'

const OPEN_DELAY = 120 // ms the pointer rests on a module before it opens, so passing over doesn't
const CLOSE_DELAY = 300 // ms grace after the pointer leaves the menu, so brushing past the edge doesn't snap it shut

/**
 * The main menu: one row per module; its pages drop down beneath it.
 * - With a mouse, resting on a module opens it. Modules opened that way stay open until the
 *   pointer leaves the menu: closing one while the pointer moves on would slide the rows under it.
 * - Links are plain <Link>s with aria-current set here: NavLink ignores ?view=, so it would
 *   mark every view of /hr/leave as current.
 * - A click (or Enter/Space) opens or closes it and keeps it that way, for touch and keyboard.
 * - The module holding the page you're on stays open, with that page highlighted.
 * A module with a single page for this person is a plain link, named without "My" (an employee sees "Leave").
 */
export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { can } = useAuth()
  const { pathname, search } = useLocation()
  const modules = visibleModules(can)
  const active = activeItem(modules, pathname, search)
  const current = modules.find((m) => m.items.some((i) => i.to === active))?.id

  const [hovered, setHovered] = useState<ReadonlySet<string>>(new Set())
  const [toggled, setToggled] = useState<Record<string, boolean>>({})
  const timer = useRef<number | undefined>(undefined)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  // Moving to another page tidies the menu back to just the module you're in.
  useEffect(() => { setToggled({}); setHovered(new Set()) }, [pathname])

  const later = (fn: () => void, ms: number) => { window.clearTimeout(timer.current); timer.current = window.setTimeout(fn, ms) }
  const isOpen = (id: string) => hovered.has(id) || (toggled[id] ?? id === current)

  return (
    <nav aria-label="Main" className="px-3 pb-6" onPointerEnter={() => window.clearTimeout(timer.current)}
      onPointerLeave={(e) => e.pointerType === 'mouse' && later(() => setHovered(new Set()), CLOSE_DELAY)}>
      <ul className="flex flex-col gap-0.5">
        {modules.map((m) => {
          const here = m.id === current
          if (m.items.length === 1) {
            const item = m.items[0]
            return (
              <li key={m.id} onPointerEnter={() => window.clearTimeout(timer.current)}>
                <Link to={item.to} onClick={onNavigate} aria-current={here ? 'page' : undefined}
                  className={cx('flex h-9 items-center gap-3 rounded-[10px] px-3 text-[14.5px] font-medium transition-colors',
                    here ? 'bg-brand-soft text-brand-ink' : 'text-ink-2 hover:bg-surface-2 hover:text-ink')}>
                  <item.icon aria-hidden className="size-[18px] shrink-0" />
                  <span className="truncate">{item.alone ?? item.label}</span>
                </Link>
              </li>
            )
          }
          const open = isOpen(m.id)
          const listId = `nav-${m.id}`
          return (
            <li key={m.id}
              onPointerEnter={(e) => e.pointerType === 'mouse' && later(() => setHovered((h) => new Set(h).add(m.id)), OPEN_DELAY)}
              onPointerLeave={() => window.clearTimeout(timer.current)}>
              <button type="button" aria-expanded={open} aria-controls={listId}
                onClick={() => { setToggled((t) => ({ ...t, [m.id]: !open })); setHovered((h) => { const n = new Set(h); n.delete(m.id); return n }) }}
                className={cx('flex h-9 w-full items-center gap-3 rounded-[10px] px-3 text-left text-[14.5px] font-medium transition-colors hover:bg-surface-2 hover:text-ink',
                  here ? 'text-ink' : 'text-ink-2')}>
                <m.icon aria-hidden className={cx('size-[18px] shrink-0', here && 'text-brand')} />
                <span className={cx('flex-1 truncate', here && 'font-semibold')}>{m.label}</span>
                <ChevronDown aria-hidden className={cx('size-4 shrink-0 text-ink-3 transition-transform duration-200 motion-reduce:transition-none', open && 'rotate-180')} />
              </button>
              <div className={cx('grid duration-200 ease-out motion-reduce:transition-none',
                // Opening shows the pages at once (so Tab can reach them straight away); closing keeps them until folded.
                open ? 'visible grid-rows-[1fr] transition-[grid-template-rows]' : 'invisible grid-rows-[0fr] transition-[grid-template-rows,visibility]')}
                inert={!open}>
                <ul id={listId} className="ml-[21px] flex min-h-0 flex-col gap-0.5 overflow-hidden border-l border-line py-0.5 pl-2">
                  {m.items.map((item) => {
                    const on = item.to === active
                    return (
                      <li key={item.to}>
                        <Link to={item.to} onClick={onNavigate} aria-current={on ? 'page' : undefined}
                          className={cx('relative flex h-8 items-center rounded-lg px-3 text-[14px] transition-colors',
                            on ? 'bg-brand-soft font-semibold text-brand-ink' : 'text-ink-2 hover:bg-surface-2 hover:text-ink')}>
                          {on && <span aria-hidden className="absolute top-1.5 bottom-1.5 -left-[9.5px] w-[2px] rounded-full bg-accent" />}
                          <span className="truncate">{item.label}</span>
                        </Link>
                      </li>
                    )
                  })}
                </ul>
              </div>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
