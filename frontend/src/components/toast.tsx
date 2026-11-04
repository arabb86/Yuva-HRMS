import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { CheckCircle2, X, XCircle } from 'lucide-react'

type Toast = { id: number; kind: 'good' | 'bad'; text: string }
const ToastContext = createContext<((kind: Toast['kind'], text: string) => void) | null>(null)

/** Short confirmations ("User added") that disappear on their own. Announced to screen readers. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const push = useCallback(
    (kind: Toast['kind'], text: string) => {
      const id = Date.now() + Math.random()
      setToasts((t) => [...t.slice(-2), { id, kind, text }])
      setTimeout(() => dismiss(id), 6000)
    },
    [dismiss],
  )
  const value = useMemo(() => push, [push])
  return (
    <ToastContext.Provider value={value}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-[min(420px,calc(100%-32px))] flex-col gap-2">
        {toasts.map((t) => (
          <div key={t.id} className="animate-pop pointer-events-auto flex items-start gap-3 rounded-xl bg-surface px-4 py-3 text-[14px] shadow-pop">
            {t.kind === 'good' ? (
              <CheckCircle2 aria-hidden className="mt-0.5 size-[18px] shrink-0 text-good" />
            ) : (
              <XCircle aria-hidden className="mt-0.5 size-[18px] shrink-0 text-bad" />
            )}
            <p className="flex-1 text-ink">{t.text}</p>
            <button onClick={() => dismiss(t.id)} aria-label="Dismiss" className="-mr-1 rounded p-0.5 text-ink-3 hover:text-ink">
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
