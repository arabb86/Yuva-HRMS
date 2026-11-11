import { forwardRef, useCallback, useEffect, useId, useImperativeHandle, useLayoutEffect, useRef, useState, type InputHTMLAttributes, type KeyboardEvent } from 'react'
import { createPortal } from 'react-dom'
import { CalendarDays, ChevronLeft, ChevronRight, X } from 'lucide-react'

import { cx } from '@/lib/cx'

/*
 * One date and month picker for the whole app, replacing the browser's own, which looks different on every
 * computer and shows dates in the computer's format (mm/dd/yyyy on many). Dates always show as "11 Nov 2026";
 * the value is still "2026-11-11" ("2026-11" for a month), so forms and the server are unchanged.
 *
 * It behaves like an <input>: value/onChange (controlled) or react-hook-form's register (uncontrolled), plus
 * min, max, required, disabled, autoFocus and name. A hidden input carries the value and fires a real change.
 */

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> & { kind?: 'date' | 'month'; invalid?: boolean; describedBy?: string; clearable?: boolean }

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
const DAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']

const pad = (n: number) => String(n).padStart(2, '0')
const iso = (y: number, m: number, d: number) => `${y}-${pad(m + 1)}-${pad(d)}`
const parse = (v: string) => { const [y, m, d] = v.split('-').map(Number); return { y, m: (m || 1) - 1, d: d || 1 } }
const todayIso = () => { const t = new Date(); return iso(t.getFullYear(), t.getMonth(), t.getDate()) }
const shift = (v: string, days: number) => { const { y, m, d } = parse(v); const t = new Date(Date.UTC(y, m, d + days)); return iso(t.getUTCFullYear(), t.getUTCMonth(), t.getUTCDate()) }
const addMonths = (v: string, n: number) => {
  const { y, m, d } = parse(v)
  const t = new Date(Date.UTC(y, m + n, 1))
  const last = new Date(Date.UTC(t.getUTCFullYear(), t.getUTCMonth() + 1, 0)).getUTCDate()
  return iso(t.getUTCFullYear(), t.getUTCMonth(), Math.min(d, last))
}

export function showDate(v: string, kind: 'date' | 'month' = 'date'): string {
  if (!v) return ''
  const { y, m, d } = parse(v)
  return kind === 'month' ? `${MONTHS[m]} ${y}` : `${d} ${MONTHS[m].slice(0, 3)} ${y}`
}

const valueSetter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!

export const DateInput = forwardRef<HTMLInputElement, Props>(function DateInput(
  { kind = 'date', invalid, describedBy, clearable = false, className, id, value, defaultValue, min, max, required, disabled, autoFocus, placeholder, ...rest },
  ref,
) {
  const autoId = useId()
  const triggerId = id ?? autoId
  const hidden = useRef<HTMLInputElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  useImperativeHandle(ref, () => hidden.current!, [])
  const controlled = value !== undefined
  const [inner, setInner] = useState(String(defaultValue ?? ''))
  const current = controlled ? String(value ?? '') : inner
  const [open, setOpen] = useState(false)

  // Uncontrolled (react-hook-form): it sets the hidden input's value directly, e.g. on reset; mirror that.
  useLayoutEffect(() => {
    const el = hidden.current
    if (!el || controlled) return
    setInner(el.value)
    const own = Object.getOwnPropertyDescriptor(el, 'value')
    const proto = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!
    Object.defineProperty(el, 'value', {
      configurable: true,
      get: () => (own?.get ?? proto.get!).call(el),
      set: (v: string) => { (own?.set ?? proto.set!).call(el, v); setInner(v ?? '') },
    })
    return () => { if (own) Object.defineProperty(el, 'value', own); else delete (el as unknown as Record<string, unknown>).value }
  }, [controlled])

  const commit = useCallback((v: string) => {
    const el = hidden.current
    if (!el) return
    valueSetter.call(el, v) // bypasses React's value tracking so the event below counts as a change
    if (!controlled) setInner(v)
    el.dispatchEvent(new Event('input', { bubbles: true }))
    el.dispatchEvent(new Event('blur', { bubbles: true }))
  }, [controlled])

  const close = (refocus = true) => { setOpen(false); if (refocus) trigger.current?.focus() }

  return (
    <div className={cx('relative', className)}>
      <input ref={hidden} tabIndex={-1} aria-hidden className="sr-only" value={controlled ? String(value ?? '') : undefined}
        defaultValue={controlled ? undefined : defaultValue} disabled={disabled} {...rest} />
      <button ref={trigger} id={triggerId} type="button" disabled={disabled} autoFocus={autoFocus}
        aria-haspopup="dialog" aria-expanded={open} aria-invalid={invalid || undefined} aria-describedby={describedBy}
        onClick={() => setOpen((o) => !o)}
        onKeyDown={(e) => { if (e.key === 'ArrowDown' && !open) { e.preventDefault(); setOpen(true) } }}
        className={cx('flex h-11 w-full items-center gap-2.5 rounded-[10px] border bg-surface pr-3 pl-3.5 text-left text-[15px] transition-colors outline-none',
          'focus-visible:border-brand focus-visible:ring-4 focus-visible:ring-brand/15 disabled:cursor-not-allowed disabled:opacity-60',
          invalid ? 'border-bad' : 'border-line-2 hover:border-ink-3')}>
        <CalendarDays aria-hidden className="size-[18px] shrink-0 text-ink-3" />
        <span className={cx('tabular min-w-0 flex-1 truncate', !current && 'text-ink-3')}>
          {current ? showDate(current, kind) : (placeholder ?? (kind === 'month' ? 'Choose a month' : 'Choose a date'))}
        </span>
      </button>
      {open && (
        <Popover anchor={trigger} onClose={() => close(false)}>
          {kind === 'month'
            ? <MonthGrid value={current} min={min as string | undefined} max={max as string | undefined}
                onPick={(v) => { commit(v); close() }} onEscape={() => close()} />
            : <DayGrid value={current} min={min as string | undefined} max={max as string | undefined} clearable={clearable && !required}
                onPick={(v) => { commit(v); close() }} onEscape={() => close()} />}
        </Popover>
      )}
    </div>
  )
})

/** Floats below the field (or above, near the bottom of the screen), outside any scrolling drawer. */
function Popover({ anchor, onClose, children }: { anchor: React.RefObject<HTMLElement | null>; onClose: () => void; children: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null)
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null)
  useLayoutEffect(() => {
    const place = () => {
      const a = anchor.current?.getBoundingClientRect()
      const h = box.current?.offsetHeight ?? 340
      const w = box.current?.offsetWidth ?? 304
      if (!a) return
      const below = a.bottom + 6 + h <= window.innerHeight || a.top - 6 - h < 0
      setPos({ top: below ? a.bottom + 6 : a.top - 6 - h, left: Math.max(8, Math.min(a.left, window.innerWidth - w - 8)) })
    }
    place()
    window.addEventListener('resize', place)
    window.addEventListener('scroll', place, true)
    return () => { window.removeEventListener('resize', place); window.removeEventListener('scroll', place, true) }
  }, [anchor])
  useEffect(() => {
    const down = (e: MouseEvent) => {
      const t = e.target as Node
      if (!box.current?.contains(t) && !anchor.current?.contains(t)) onClose()
    }
    document.addEventListener('mousedown', down)
    return () => document.removeEventListener('mousedown', down)
  }, [anchor, onClose])
  // Inside a modal <dialog> the picker must live in the dialog (the top layer), or it would sit behind it.
  const host = anchor.current?.closest('dialog') ?? document.body
  return createPortal(
    <div ref={box} role="dialog" aria-label="Choose a date" style={{ top: pos?.top ?? -9999, left: pos?.left ?? -9999 }}
      className="animate-pop fixed z-[60] w-[304px] rounded-2xl border border-line bg-surface p-3 shadow-pop">
      {children}
    </div>,
    host,
  )
}

function inRange(v: string, min?: string, max?: string) {
  return (!min || v >= min) && (!max || v <= max)
}

function DayGrid({ value, min, max, clearable, onPick, onEscape }: {
  value: string; min?: string; max?: string; clearable?: boolean; onPick: (v: string) => void; onEscape: () => void
}) {
  const today = todayIso()
  const start = value || (inRange(today, min, max) ? today : (min ?? max ?? today))
  const [focus, setFocus] = useState(start)
  const { y, m } = parse(focus)
  const grid = useRef<HTMLDivElement>(null)

  useEffect(() => {
    // Keep keyboard focus on the focused day as it moves (first open included).
    grid.current?.querySelector<HTMLButtonElement>(`[data-day="${focus}"]`)?.focus()
  }, [focus])

  const first = new Date(Date.UTC(y, m, 1)).getUTCDay() // 0 = Sunday
  const lead = (first + 6) % 7
  const count = new Date(Date.UTC(y, m + 1, 0)).getUTCDate()
  const cells: (string | null)[] = [...Array(lead).fill(null), ...Array.from({ length: count }, (_, i) => iso(y, m, i + 1))]
  while (cells.length % 7) cells.push(null)

  const minY = min ? parse(min).y : 1940
  const maxY = max ? parse(max).y : new Date().getFullYear() + 5
  const years = Array.from({ length: maxY - minY + 1 }, (_, i) => maxY - i)

  const key = (e: KeyboardEvent) => {
    const moves: Record<string, () => string> = {
      ArrowLeft: () => shift(focus, -1), ArrowRight: () => shift(focus, 1), ArrowUp: () => shift(focus, -7), ArrowDown: () => shift(focus, 7),
      PageUp: () => addMonths(focus, -1), PageDown: () => addMonths(focus, 1),
      Home: () => shift(focus, -((new Date(`${focus}T00:00:00Z`).getUTCDay() + 6) % 7)),
      End: () => shift(focus, 6 - ((new Date(`${focus}T00:00:00Z`).getUTCDay() + 6) % 7)),
    }
    if (moves[e.key]) { e.preventDefault(); setFocus(moves[e.key]()) }
    else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onEscape() }
  }

  return (
    <div onKeyDown={key}>
      <div className="mb-2 flex items-center gap-1">
        <button type="button" aria-label="Previous month" onClick={() => setFocus(addMonths(focus, -1))}
          className="grid size-8 place-items-center rounded-lg text-ink-2 hover:bg-surface-2"><ChevronLeft aria-hidden className="size-4" /></button>
        <select aria-label="Month" value={m} onChange={(e) => setFocus(addMonths(focus, Number(e.target.value) - m))}
          className="h-8 min-w-0 flex-1 rounded-lg bg-transparent px-1.5 text-[14px] font-semibold outline-none hover:bg-surface-2 focus-visible:ring-2 focus-visible:ring-brand">
          {MONTHS.map((n, i) => <option key={n} value={i}>{n}</option>)}
        </select>
        <select aria-label="Year" value={y} onChange={(e) => setFocus(addMonths(focus, (Number(e.target.value) - y) * 12))}
          className="tabular h-8 rounded-lg bg-transparent px-1.5 text-[14px] font-semibold outline-none hover:bg-surface-2 focus-visible:ring-2 focus-visible:ring-brand">
          {(years.includes(y) ? years : [y, ...years]).map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
        <button type="button" aria-label="Next month" onClick={() => setFocus(addMonths(focus, 1))}
          className="grid size-8 place-items-center rounded-lg text-ink-2 hover:bg-surface-2"><ChevronRight aria-hidden className="size-4" /></button>
      </div>
      <div ref={grid} role="grid" aria-label={`${MONTHS[m]} ${y}`} className="grid grid-cols-7 gap-0.5">
        {DAYS.map((d) => <span key={d} role="columnheader" className="grid h-7 place-items-center text-[11.5px] font-semibold text-ink-3">{d}</span>)}
        {cells.map((c, i) => {
          if (!c) return <span key={`x${i}`} />
          const ok = inRange(c, min, max)
          const picked = c === value
          return (
            <button key={c} type="button" data-day={c} disabled={!ok} tabIndex={c === focus ? 0 : -1}
              aria-label={showDate(c)} aria-pressed={picked}
              onClick={() => onPick(c)} onFocus={() => c !== focus && setFocus(c)}
              className={cx('tabular relative grid h-9 place-items-center rounded-lg text-[13.5px] outline-none',
                'focus-visible:ring-2 focus-visible:ring-brand disabled:cursor-not-allowed disabled:text-line-2',
                picked ? 'bg-brand font-semibold text-on-brand' : 'hover:bg-surface-2',
                (i % 7 === 5 || i % 7 === 6) && !picked && ok && 'text-ink-3')}>
              {Number(c.slice(8))}
              {c === today && <span aria-hidden className={cx('absolute bottom-1 size-1 rounded-full', picked ? 'bg-on-brand' : 'bg-accent')} />}
            </button>
          )
        })}
      </div>
      <div className="mt-2 flex items-center justify-between border-t border-line pt-2">
        {inRange(today, min, max)
          ? <button type="button" onClick={() => onPick(today)} className="rounded-lg px-2 py-1 text-[13px] font-semibold text-brand hover:bg-brand-soft">Today</button>
          : <span />}
        {clearable && value && (
          <button type="button" onClick={() => onPick('')} className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[13px] font-semibold text-ink-2 hover:bg-surface-2">
            <X aria-hidden className="size-3.5" /> Clear
          </button>
        )}
      </div>
    </div>
  )
}

function MonthGrid({ value, min, max, onPick, onEscape }: { value: string; min?: string; max?: string; onPick: (v: string) => void; onEscape: () => void }) {
  const now = new Date()
  const [year, setYear] = useState(value ? parse(value).y : now.getFullYear())
  const grid = useRef<HTMLDivElement>(null)
  useEffect(() => { grid.current?.querySelector<HTMLButtonElement>('[aria-pressed="true"], button:not(:disabled)')?.focus() }, [])
  const thisMonth = `${now.getFullYear()}-${pad(now.getMonth() + 1)}`
  return (
    <div onKeyDown={(e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); onEscape() } }}>
      <div className="mb-2 flex items-center justify-between">
        <button type="button" aria-label="Previous year" disabled={!!min && year <= parse(min).y} onClick={() => setYear(year - 1)}
          className="grid size-8 place-items-center rounded-lg text-ink-2 hover:bg-surface-2 disabled:opacity-40"><ChevronLeft aria-hidden className="size-4" /></button>
        <span className="tabular text-[14px] font-semibold">{year}</span>
        <button type="button" aria-label="Next year" disabled={!!max && year >= parse(max).y} onClick={() => setYear(year + 1)}
          className="grid size-8 place-items-center rounded-lg text-ink-2 hover:bg-surface-2 disabled:opacity-40"><ChevronRight aria-hidden className="size-4" /></button>
      </div>
      <div ref={grid} className="grid grid-cols-3 gap-1">
        {MONTHS.map((n, i) => {
          const v = `${year}-${pad(i + 1)}`
          const ok = inRange(v, min, max)
          return (
            <button key={n} type="button" disabled={!ok} aria-pressed={v === value} aria-label={`${n} ${year}`} onClick={() => onPick(v)}
              className={cx('relative h-10 rounded-lg text-[13.5px] outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:cursor-not-allowed disabled:text-line-2',
                v === value ? 'bg-brand font-semibold text-on-brand' : 'hover:bg-surface-2')}>
              {n.slice(0, 3)}
              {v === thisMonth && <span aria-hidden className={cx('absolute bottom-1.5 left-1/2 size-1 -translate-x-1/2 rounded-full', v === value ? 'bg-on-brand' : 'bg-accent')} />}
            </button>
          )
        })}
      </div>
    </div>
  )
}
