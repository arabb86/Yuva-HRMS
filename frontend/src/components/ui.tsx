import {
  forwardRef,
  useEffect,
  useId,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
} from 'react'
import { AlertTriangle, CheckCircle2, Eye, EyeOff, Info, Loader2, XCircle } from 'lucide-react'

function cx(...classes: (string | false | null | undefined)[]) {
  return classes.filter(Boolean).join(' ')
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'danger-ghost'
  size?: 'md' | 'sm'
  busy?: boolean
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'primary', size = 'md', busy, disabled, className, children, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      className={cx(
        'inline-flex items-center justify-center gap-2 rounded-md font-medium whitespace-nowrap transition-colors',
        'disabled:cursor-not-allowed disabled:opacity-60',
        size === 'md' ? 'h-10 px-4 text-[15px]' : 'h-8 px-3 text-sm',
        variant === 'primary' && 'bg-brand text-on-brand hover:bg-brand-hover',
        variant === 'secondary' && 'border border-line-strong bg-surface text-ink hover:bg-sunk',
        variant === 'ghost' && 'text-brand hover:bg-brand-tint',
        variant === 'danger' && 'border border-bad/40 bg-surface text-bad hover:bg-bad-tint',
        variant === 'danger-ghost' && 'text-bad hover:bg-bad-tint',
        className,
      )}
      {...rest}
    >
      {busy && <Loader2 aria-hidden className="size-4 animate-spin" />}
      {children}
    </button>
  )
})

type FieldProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string
  error?: string
  hint?: ReactNode
  inputClassName?: string
}

export const TextField = forwardRef<HTMLInputElement, FieldProps>(function TextField(
  { label, error, hint, className, inputClassName, id, ...rest },
  ref,
) {
  const autoId = useId()
  const inputId = id ?? autoId
  const describedBy = [error && `${inputId}-err`, hint && `${inputId}-hint`].filter(Boolean).join(' ') || undefined
  return (
    <div className={cx('flex flex-col gap-1.5', className)}>
      <label htmlFor={inputId} className="text-sm font-medium text-ink">
        {label}
      </label>
      <input
        ref={ref}
        id={inputId}
        aria-invalid={!!error || undefined}
        aria-describedby={describedBy}
        className={cx(
          'h-10 rounded-md border bg-surface px-3 text-ink placeholder:text-muted/70',
          error ? 'border-bad' : 'border-line-strong hover:border-muted',
          inputClassName,
        )}
        {...rest}
      />
      {hint && !error && (
        <p id={`${inputId}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${inputId}-err`} className="text-sm text-bad">
          {error}
        </p>
      )}
    </div>
  )
})

export const PasswordField = forwardRef<HTMLInputElement, Omit<FieldProps, 'type'>>(function PasswordField(
  { label, error, hint, className, id, ...rest },
  ref,
) {
  const [visible, setVisible] = useState(false)
  const autoId = useId()
  const inputId = id ?? autoId
  const describedBy = [error && `${inputId}-err`, hint && `${inputId}-hint`].filter(Boolean).join(' ') || undefined
  return (
    <div className={cx('flex flex-col gap-1.5', className)}>
      <label htmlFor={inputId} className="text-sm font-medium text-ink">
        {label}
      </label>
      <div className="relative">
        <input
          ref={ref}
          id={inputId}
          type={visible ? 'text' : 'password'}
          aria-invalid={!!error || undefined}
          aria-describedby={describedBy}
          className={cx(
            'h-10 w-full rounded-md border bg-surface pl-3 pr-11 text-ink',
            error ? 'border-bad' : 'border-line-strong hover:border-muted',
          )}
          {...rest}
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          className="absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-r-md text-muted hover:text-ink"
          aria-label={visible ? 'Hide password' : 'Show password'}
          aria-pressed={visible}
        >
          {visible ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
        </button>
      </div>
      {hint && !error && (
        <p id={`${inputId}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${inputId}-err`} className="text-sm text-bad">
          {error}
        </p>
      )}
    </div>
  )
})

type BannerKind = 'info' | 'good' | 'attention' | 'bad'
const BANNER_ICON = { info: Info, good: CheckCircle2, attention: AlertTriangle, bad: XCircle }

export function Banner({ kind = 'info', title, children }: { kind?: BannerKind; title?: string; children?: ReactNode }) {
  const Icon = BANNER_ICON[kind]
  return (
    <div
      role={kind === 'bad' ? 'alert' : 'status'}
      className={cx(
        'flex gap-3 rounded-md border px-3.5 py-3 text-sm',
        kind === 'info' && 'border-brand/30 bg-brand-tint text-ink',
        kind === 'good' && 'border-good/30 bg-good-tint text-ink',
        kind === 'attention' && 'border-attention-line bg-attention-tint text-ink',
        kind === 'bad' && 'border-bad/30 bg-bad-tint text-ink',
      )}
    >
      <Icon
        aria-hidden
        className={cx(
          'mt-0.5 size-4 shrink-0',
          kind === 'info' && 'text-brand',
          kind === 'good' && 'text-good',
          kind === 'attention' && 'text-attention',
          kind === 'bad' && 'text-bad',
        )}
      />
      <div className="flex flex-col gap-0.5">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div>{children}</div>}
      </div>
    </div>
  )
}

export function Badge({ tone = 'neutral', children }: { tone?: 'neutral' | 'brand' | 'good' | 'attention' | 'bad'; children: ReactNode }) {
  return (
    <span
      className={cx(
        'inline-flex h-6 items-center rounded px-2 text-[13px] font-medium whitespace-nowrap',
        tone === 'neutral' && 'bg-sunk text-muted',
        tone === 'brand' && 'bg-brand-tint text-brand',
        tone === 'good' && 'bg-good-tint text-good',
        tone === 'attention' && 'bg-attention-tint text-attention',
        tone === 'bad' && 'bg-bad-tint text-bad',
      )}
    >
      {children}
    </span>
  )
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 py-10 text-muted justify-center">
      <Loader2 aria-hidden className="size-5 animate-spin" />
      <span>{label}…</span>
    </div>
  )
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="text-[26px] leading-tight font-semibold tracking-[-0.01em] text-ink">{title}</h1>
        {description && <p className="mt-1.5 text-muted">{description}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </header>
  )
}

/** Accessible modal built on the native <dialog> element. */
export function Dialog({
  open,
  onClose,
  title,
  children,
  width = 'max-w-lg',
}: {
  open: boolean
  onClose: () => void
  title: string
  children: ReactNode
  width?: string
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (open && !el.open) el.showModal()
    if (!open && el.open) el.close()
  }, [open])
  const titleId = useId()
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      aria-labelledby={titleId}
      className={cx(
        'm-auto w-[calc(100%-32px)] rounded-lg border border-line bg-surface p-0 text-ink shadow-[0_20px_60px_-20px_rgb(10_15_30/0.45)]',
        width,
      )}
    >
      {open && (
        <div className="p-6">
          <h2 id={titleId} className="mb-4 text-lg font-semibold">
            {title}
          </h2>
          {children}
        </div>
      )}
    </dialog>
  )
}

export { cx }
