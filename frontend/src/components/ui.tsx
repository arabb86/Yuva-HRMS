import {
  forwardRef,
  useEffect,
  useId,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
} from 'react'
import { AlertTriangle, Check, CheckCircle2, ChevronDown, Eye, EyeOff, Info, Loader2, UserRound, X, XCircle, type LucideIcon } from 'lucide-react'

import { cx } from '@/lib/cx'
import { NetworkMotif } from './brand'
import { DateInput } from './DateInput'

/* ---------------- Buttons ---------------- */

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'danger-ghost'
  size?: 'md' | 'sm' | 'icon'
  busy?: boolean
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'primary', size = 'md', busy, disabled, className, children, type = 'button', ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      className={cx(
        'inline-flex shrink-0 items-center justify-center gap-2 rounded-[10px] font-semibold whitespace-nowrap transition-[background-color,color,box-shadow]',
        'disabled:cursor-not-allowed disabled:opacity-55',
        size === 'md' && 'h-10 px-4 text-[14.5px]',
        size === 'sm' && 'h-8 px-3 text-[13.5px]',
        size === 'icon' && 'size-9',
        variant === 'primary' && 'bg-brand text-on-brand shadow-[0_1px_2px_rgb(29_63_196/0.25)] hover:bg-brand-hover',
        variant === 'secondary' && 'bg-surface text-ink shadow-card hover:bg-surface-2',
        variant === 'ghost' && 'text-ink-2 hover:bg-surface-2 hover:text-ink',
        variant === 'danger' && 'bg-bad text-white hover:opacity-90',
        variant === 'danger-ghost' && 'text-bad hover:bg-bad-soft',
        className,
      )}
      {...rest}
    >
      {busy && <Loader2 aria-hidden className="size-4 animate-spin" />}
      {children}
    </button>
  )
})

/* ---------------- Form fields ---------------- */

const fieldBase =
  'w-full rounded-[10px] border bg-surface text-ink placeholder:text-ink-3 transition-[border-color,box-shadow] outline-none focus:border-brand focus:ring-4 focus:ring-brand/15'

type FieldProps = InputHTMLAttributes<HTMLInputElement> & {
  label: ReactNode
  error?: string
  hint?: ReactNode
  inputClassName?: string
  hideLabel?: boolean
  required?: boolean
}

function FieldShell({ id, label, hideLabel, error, hint, className, required, children }: {
  id: string; label: ReactNode; hideLabel?: boolean; error?: string; hint?: ReactNode; className?: string; required?: boolean; children: ReactNode
}) {
  return (
    <div className={cx('flex flex-col gap-1.5', className)}>
      <label htmlFor={id} className={cx('text-[13.5px] font-semibold text-ink', hideLabel && 'sr-only')}>
        {label}{required && <span className="text-bad" aria-hidden="true"> *</span>}
      </label>
      {children}
      {hint && !error && <p id={`${id}-hint`} className="text-[13px] text-ink-3">{hint}</p>}
      {error && <p id={`${id}-err`} className="text-[13px] font-medium text-bad">{error}</p>}
    </div>
  )
}

export const TextField = forwardRef<HTMLInputElement, FieldProps>(function TextField(
  { label, error, hint, className, inputClassName, hideLabel, id, required, ...rest },
  ref,
) {
  const autoId = useId()
  const inputId = id ?? autoId
  const describedBy = [error && `${inputId}-err`, hint && `${inputId}-hint`].filter(Boolean).join(' ') || undefined
  if (rest.type === 'date' || rest.type === 'month') {
    const { type, ...input } = rest
    return (
      <FieldShell id={inputId} label={label} hideLabel={hideLabel} error={error} hint={hint} className={className} required={required}>
        <DateInput ref={ref} id={inputId} kind={type as 'date' | 'month'} invalid={!!error} describedBy={describedBy}
          clearable={typeof label === 'string' && /optional/i.test(label)} {...input} />
      </FieldShell>
    )
  }
  return (
    <FieldShell id={inputId} label={label} hideLabel={hideLabel} error={error} hint={hint} className={className} required={required}>
      <input
        ref={ref}
        id={inputId}
        aria-invalid={!!error || undefined}
        aria-describedby={[error && `${inputId}-err`, hint && `${inputId}-hint`].filter(Boolean).join(' ') || undefined}
        className={cx(fieldBase, 'h-11 px-3.5', error ? 'border-bad' : 'border-line-2 hover:border-ink-3', inputClassName)}
        {...rest}
      />
    </FieldShell>
  )
})

export const PasswordField = forwardRef<HTMLInputElement, Omit<FieldProps, 'type'>>(function PasswordField(
  { label, error, hint, className, id, ...rest },
  ref,
) {
  const [visible, setVisible] = useState(false)
  const autoId = useId()
  const inputId = id ?? autoId
  return (
    <FieldShell id={inputId} label={label} error={error} hint={hint} className={className}>
      <div className="relative">
        <input
          ref={ref}
          id={inputId}
          type={visible ? 'text' : 'password'}
          aria-invalid={!!error || undefined}
          aria-describedby={[error && `${inputId}-err`, hint && `${inputId}-hint`].filter(Boolean).join(' ') || undefined}
          className={cx(fieldBase, 'h-11 pr-11 pl-3.5', error ? 'border-bad' : 'border-line-2 hover:border-ink-3')}
          {...rest}
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-[10px] text-ink-3 hover:text-ink"
          aria-label={visible ? 'Hide password' : 'Show password'}
          aria-pressed={visible}
        >
          {visible ? <EyeOff className="size-[18px]" aria-hidden /> : <Eye className="size-[18px]" aria-hidden />}
        </button>
      </div>
    </FieldShell>
  )
})

/** A native select (keyboard and screen-reader friendly) styled to match the fields. */
export function Select({ label, className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement> & { label: string }) {
  return (
    <div className={cx('relative', className)}>
      <select
        aria-label={label}
        className={cx(fieldBase, 'h-10 cursor-pointer appearance-none border-line-2 pr-9 pl-3 text-[14px] font-medium hover:border-ink-3')}
        {...rest}
      >
        {children}
      </select>
      <ChevronDown aria-hidden className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-ink-3" />
    </div>
  )
}

export type ListboxOption = { value: string; label: string }

/** Custom non-transparent dropdown select matching the app's solid surface style. */
export function Listbox({ id, label, value, onChange, options, error }: {
  id?: string
  label: string
  value: string
  onChange: (value: string) => void
  options: ListboxOption[]
  error?: string
}) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const selected = options.find((o) => o.value === value) ?? options[0]

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault()
        const items = [...(box.current?.querySelectorAll<HTMLButtonElement>('[role="option"]') ?? [])]
        const i = items.indexOf(document.activeElement as HTMLButtonElement)
        const next = e.key === 'ArrowDown' ? (i + 1) % items.length : (i - 1 + items.length) % items.length
        items[next]?.focus()
      }
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div ref={box} className="relative">
      <button
        id={id}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={label}
        onClick={() => setOpen((o) => !o)}
        className={cx(
          'flex h-11 w-full cursor-pointer items-center justify-between gap-2 rounded-[10px] border bg-surface px-3 text-left text-[14.5px] outline-none transition-colors focus:border-brand focus:ring-4 focus:ring-brand/15',
          error ? 'border-bad' : 'border-line-2 hover:border-ink-3',
        )}
      >
        <span className="truncate text-ink">{selected?.label ?? ''}</span>
        <ChevronDown aria-hidden className={cx('size-4 shrink-0 text-ink-3 transition-transform', open && 'rotate-180')} />
      </button>
      {open && (
        <div
          role="listbox"
          aria-label={label}
          className="animate-pop absolute left-0 right-0 z-50 mt-1.5 max-h-60 overflow-y-auto rounded-xl border border-line-2 bg-surface p-1.5 shadow-pop"
        >
          {options.map((opt) => {
            const isSelected = opt.value === value
            return (
              <button
                key={opt.value}
                role="option"
                aria-selected={isSelected}
                type="button"
                onClick={() => { onChange(opt.value); setOpen(false) }}
                className={cx(
                  'flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-[14px] outline-none',
                  isSelected ? 'bg-brand-soft font-semibold text-brand-ink' : 'font-medium text-ink hover:bg-surface-2 focus:bg-surface-2',
                )}
              >
                <span className="truncate">{opt.label}</span>
                {isSelected && <Check aria-hidden className="size-4 shrink-0 text-brand" />}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

/* ---------------- Feedback ---------------- */

type Tone = 'info' | 'good' | 'attention' | 'bad'
const TONE_ICON: Record<Tone, LucideIcon> = { info: Info, good: CheckCircle2, attention: AlertTriangle, bad: XCircle }

export function Banner({ kind = 'info', title, children }: { kind?: Tone; title?: string; children?: ReactNode }) {
  const Icon = TONE_ICON[kind]
  return (
    <div
      role={kind === 'bad' ? 'alert' : 'status'}
      className={cx(
        'flex gap-3 rounded-xl px-3.5 py-3 text-[14px]',
        kind === 'info' && 'bg-brand-soft text-ink',
        kind === 'good' && 'bg-good-soft text-ink',
        kind === 'attention' && 'bg-attention-soft text-ink',
        kind === 'bad' && 'bg-bad-soft text-ink',
      )}
    >
      <Icon
        aria-hidden
        className={cx(
          'mt-0.5 size-[18px] shrink-0',
          kind === 'info' && 'text-brand',
          kind === 'good' && 'text-good',
          kind === 'attention' && 'text-attention',
          kind === 'bad' && 'text-bad',
        )}
      />
      <div className="flex flex-col gap-0.5">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className="text-ink-2">{children}</div>}
      </div>
    </div>
  )
}

/** A status with a coloured dot, e.g. "● Active". */
export function StatusPill({ tone, children }: { tone: 'good' | 'attention' | 'bad' | 'neutral' | 'brand'; children: ReactNode }) {
  return (
    <span
      className={cx(
        'inline-flex h-6 items-center gap-1.5 rounded-full px-2.5 text-[12.5px] font-semibold whitespace-nowrap',
        tone === 'good' && 'bg-good-soft text-good',
        tone === 'attention' && 'bg-attention-soft text-attention',
        tone === 'bad' && 'bg-bad-soft text-bad',
        tone === 'neutral' && 'bg-surface-2 text-ink-2',
        tone === 'brand' && 'bg-brand-soft text-brand-ink',
      )}
    >
      <span aria-hidden className="size-1.5 rounded-full bg-current" />
      {children}
    </span>
  )
}

export function Tag({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex h-6 items-center rounded-md bg-surface-2 px-2 text-[12.5px] font-semibold whitespace-nowrap text-ink-2">
      {children}
    </span>
  )
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-12 text-ink-3">
      <Loader2 aria-hidden className="size-5 animate-spin" />
      <span>{label}…</span>
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cx('skeleton', className)} />
}

/* ---------------- People ---------------- */

const AVATAR_COUNT = 6 // brand-family colour pairs --av-1 … --av-6 in styles.css

function hueFor(seed: string) {
  let h = 0
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return (h % AVATAR_COUNT) + 1
}

export function initials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '?'
  return ((parts[0]?.[0] ?? '') + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase()
}

/**
 * A person's circle in their brand-family colour. Shows initials, so people can be told apart in lists;
 * `self` shows a profile icon instead, for your own picture (Home greeting, top-right menu, your profile; 16 Nov 2026).
 */
export function Avatar({ name, seed, size = 36, self = false }: { name: string; seed?: string; size?: number; self?: boolean }) {
  const n = hueFor(seed ?? name)
  return (
    <span
      aria-hidden
      className="inline-flex shrink-0 items-center justify-center rounded-full font-bold tracking-[0.01em] select-none"
      style={{
        width: size,
        height: size,
        fontSize: Math.round(size * 0.38),
        background: `var(--av-${n}-bg)`,
        color: `var(--av-${n}-fg)`,
      }}
    >
      {self ? <UserRound strokeWidth={2} style={{ width: Math.round(size * 0.52), height: Math.round(size * 0.52) }} /> : initials(name)}
    </span>
  )
}

/* ---------------- Layout pieces ---------------- */

export function Card({ className, children, as: As = 'section' }: { className?: string; children: ReactNode; as?: 'section' | 'div' }) {
  return <As className={cx('rounded-2xl bg-surface shadow-card', className)}>{children}</As>
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="text-[28px] leading-[1.15] font-bold tracking-[-0.02em] text-ink">{title}</h1>
        {description && <p className="mt-2 text-[15px] text-ink-2">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  )
}

export function EmptyState({ icon: Icon, title, children, action }: { icon: LucideIcon; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-14 text-center">
      <span className="relative mb-4 flex size-12 items-center justify-center">
        <NetworkMotif className="absolute -top-7 left-1/2 h-[104px] -translate-x-1/2" opacity={0.1} />
        <span className="relative flex size-12 items-center justify-center rounded-2xl bg-brand-soft text-brand">
          <Icon aria-hidden className="size-6" />
        </span>
      </span>
      <p className="font-semibold">{title}</p>
      {children && <p className="mt-1 max-w-sm text-ink-2">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

/** Tabs that filter a view. Uses buttons with aria-pressed so screen readers announce the choice. */
export function Segmented<T extends string>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: string; count?: number }[]; label: string
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex flex-wrap gap-1 rounded-xl bg-surface-2 p-1">
      {options.map((o) => {
        const active = o.value === value
        return (
          <button
            key={o.value}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(o.value)}
            className={cx(
              'inline-flex h-8 items-center gap-2 rounded-[9px] px-3 text-[13.5px] font-semibold transition-colors',
              active ? 'bg-surface text-ink shadow-card' : 'text-ink-2 hover:text-ink',
            )}
          >
            {o.label}
            {o.count !== undefined && (
              <span className={cx('tabular rounded-md px-1.5 text-[12px]', active ? 'bg-brand-soft text-brand-ink' : 'bg-surface-3 text-ink-3')}>
                {o.count}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}

/* ---------------- Overlays ---------------- */

function useDialog(open: boolean) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (open && !el.open) el.showModal()
    if (!open && el.open) el.close()
  }, [open])
  return ref
}

export function Dialog({ open, onClose, title, description, children, width = 'max-w-md' }: {
  open: boolean; onClose: () => void; title: string; description?: ReactNode; children: ReactNode; width?: string
}) {
  const ref = useDialog(open)
  const titleId = useId()
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(e) => { e.preventDefault(); onClose() }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
      aria-labelledby={titleId}
      className={cx('m-auto w-[calc(100%-32px)] rounded-2xl bg-surface p-0 text-ink shadow-pop', width)}
    >
      {open && (
        <div className="animate-pop p-6">
          <h2 id={titleId} className="text-[18px] font-bold tracking-[-0.01em]">{title}</h2>
          {description && <p className="mt-1.5 text-ink-2">{description}</p>}
          <div className="mt-5">{children}</div>
        </div>
      )}
    </dialog>
  )
}

/** A panel that slides in from the right, for forms that need room. */
export function Drawer({ open, onClose, title, description, children, footer }: {
  open: boolean; onClose: () => void; title: string; description?: ReactNode; children: ReactNode; footer?: ReactNode
}) {
  const ref = useDialog(open)
  const titleId = useId()
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(e) => { e.preventDefault(); onClose() }}
      onClick={(e) => { if (e.target === e.currentTarget) onClose() }}
      aria-labelledby={titleId}
      className="fixed inset-y-0 right-0 left-auto m-0 h-dvh max-h-none w-full max-w-[480px] bg-surface p-0 text-ink shadow-pop"
    >
      {open && (
        <div className="animate-sheet flex h-full flex-col">
          <div className="flex items-start justify-between gap-4 border-b border-line px-6 py-5">
            <div>
              <h2 id={titleId} className="text-[18px] font-bold tracking-[-0.01em]">{title}</h2>
              {description && <p className="mt-1 text-[14px] text-ink-2">{description}</p>}
            </div>
            <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close">
              <X aria-hidden className="size-[18px]" />
            </Button>
          </div>
          <div className="relative flex-1 overflow-y-auto px-6 py-5">{children}</div>
          {footer && <div className="flex justify-end gap-2 border-t border-line px-6 py-4">{footer}</div>}
        </div>
      )}
    </dialog>
  )
}

/* ---------------- Menu (⋯ actions, profile) ---------------- */

export type MenuItem = { label: string; icon?: LucideIcon; onSelect: () => void; tone?: 'danger'; hidden?: boolean }

export function Menu({ trigger, items, label, align = 'end', header }: {
  trigger: (props: { onClick: () => void; 'aria-expanded': boolean; 'aria-haspopup': 'menu'; 'aria-label'?: string }) => ReactNode
  items: MenuItem[]
  label: string
  align?: 'start' | 'end'
  header?: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const visible = items.filter((i) => !i.hidden)

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault()
        const buttons = [...(box.current?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? [])]
        const i = buttons.indexOf(document.activeElement as HTMLButtonElement)
        const next = e.key === 'ArrowDown' ? (i + 1) % buttons.length : (i - 1 + buttons.length) % buttons.length
        buttons[next]?.focus()
      }
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    requestAnimationFrame(() => box.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus())
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  if (visible.length === 0) return null
  return (
    <div ref={box} className="relative">
      {trigger({ onClick: () => setOpen((o) => !o), 'aria-expanded': open, 'aria-haspopup': 'menu', 'aria-label': label })}
      {open && (
        <div
          role="menu"
          aria-label={label}
          className={cx(
            'animate-pop absolute z-50 mt-1.5 min-w-[220px] rounded-xl bg-surface p-1.5 shadow-pop',
            align === 'end' ? 'right-0' : 'left-0',
          )}
        >
          {header && <div className="border-b border-line px-2.5 pt-1.5 pb-2.5 mb-1">{header}</div>}
          {visible.map((item) => (
            <button
              key={item.label}
              role="menuitem"
              type="button"
              onClick={() => { setOpen(false); item.onSelect() }}
              className={cx(
                'flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[14px] font-medium outline-none',
                item.tone === 'danger' ? 'text-bad hover:bg-bad-soft focus:bg-bad-soft' : 'text-ink hover:bg-surface-2 focus:bg-surface-2',
              )}
            >
              {item.icon && <item.icon aria-hidden className="size-4 opacity-80" />}
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

/** A number in a report table: zero shows as a quiet dash so the real numbers stand out (screen readers hear "0"). */
export function Figure({ value, children }: { value: number; children?: ReactNode }) {
  // "relative" keeps the screen-reader text inside its table cell, so it can't widen the page on a phone.
  if (!value) return <span className="relative"><span aria-hidden className="text-ink-3/60">–</span><span className="sr-only">0</span></span>
  return <>{children ?? value}</>
}

/** The Employee ID, shown like an ID badge: indigo tint, an orange strap line, the ID in large type. */
export function EmployeeIdBadge({ id, className }: { id: string; className?: string }) {
  return (
    <div className={cx('relative overflow-hidden rounded-xl border border-brand/15 bg-brand-soft px-5 pt-3.5 pb-3 sm:text-right', className)}>
      <span aria-hidden className="absolute inset-x-0 top-0 h-[3px] bg-accent" />
      <p className="text-[11.5px] font-semibold tracking-[0.08em] text-brand-ink/85 uppercase">Employee ID</p>
      <p className="tabular text-[22px] font-bold tracking-[0.05em] text-brand-ink">{id}</p>
    </div>
  )
}
