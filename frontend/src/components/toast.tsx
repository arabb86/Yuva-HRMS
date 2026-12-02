import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { CheckCircle2, X, XCircle } from 'lucide-react'

import { cx } from '@/lib/cx'

/** Soft, light shadows; confirmations carry a faint YUVA-orange glow (#FF9E01 at 25%), errors a faint red one. */
const GOOD = 'bg-[#fffcf6] ring-[#ff9e01]/25 shadow-[0_10px_28px_-6px_rgb(255_158_1/0.25),0_2px_6px_rgb(26_28_46/0.05)]'
const BAD = 'bg-surface ring-bad/20 shadow-[0_10px_28px_-6px_rgb(196_43_43/0.18),0_2px_6px_rgb(26_28_46/0.05)]'

type ToastOptions = { onClick?: () => void }
type Toast = { id: number; kind: 'good' | 'bad'; text: string; onClick?: () => void }
const ToastContext = createContext<((kind: Toast['kind'], text: string, opts?: ToastOptions) => void) | null>(null)

/** Short confirmations ("User added") that disappear on their own. Announced to screen readers. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const push = useCallback(
    (kind: Toast['kind'], text: string, opts?: ToastOptions) => {
      const id = Date.now() + Math.random()
      setToasts((t) => [...t.slice(-3), { id, kind, text, onClick: opts?.onClick }])
      setTimeout(() => dismiss(id), 6000)
    },
    [dismiss],
  )
  const value = useMemo(() => push, [push])
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed right-4 bottom-20 z-[60] lg:bottom-4 flex w-[min(420px,calc(100%-32px))] flex-col gap-2">
        {toasts.map((t) => (
          <div key={t.id} className={cx('animate-pop pointer-events-auto flex items-start gap-3 rounded-2xl px-4 py-3 text-[14px] ring-1',
            t.kind === 'good' ? GOOD : BAD)}>
            <span aria-hidden className={cx('grid size-7 shrink-0 place-items-center rounded-full', t.kind === 'good' ? 'bg-good-soft text-good' : 'bg-bad-soft text-bad')}>
              {t.kind === 'good' ? <CheckCircle2 className="size-[17px]" /> : <XCircle className="size-[17px]" />}
            </span>
            {t.onClick ? (
              <button
                type="button"
                onClick={() => {
                  const handler = t.onClick
                  dismiss(t.id)
                  handler?.()
                }}
                className="flex-1 self-center text-left text-ink hover:underline"
              >
                {t.text}
              </button>
            ) : (
              <p className="flex-1 self-center text-ink">{t.text}</p>
            )}
            <button onClick={() => dismiss(t.id)} aria-label="Dismiss" className="-mr-1 self-center rounded p-0.5 text-ink-3 hover:text-ink">
              <X aria-hidden className="size-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside ToastProvider')
  return ctx
}
