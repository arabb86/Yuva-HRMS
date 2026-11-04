import type { ReactNode } from 'react'

/**
 * The sign-in screens are drawn as an employee ID card: a navy header strip
 * with the lanyard slot, then the form as the card's face.
 */
export function AuthCard({ heading, children, footer }: { heading: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-[420px]">
        <div className="overflow-hidden rounded-[14px] border border-line bg-surface shadow-[0_1px_0_rgb(23_33_58/0.04),0_24px_48px_-28px_rgb(23_33_58/0.35)]">
          <div className="relative bg-rail px-7 pt-9 pb-6 text-white">
            <span
              aria-hidden
              className="absolute top-3 left-1/2 h-2 w-14 -translate-x-1/2 rounded-full bg-paper/90 ring-1 ring-black/20"
            />
            <p className="text-[13px] font-medium text-rail-ink">YUVA Intelli Solutions</p>
            <p className="mt-0.5 text-xl font-semibold tracking-[-0.01em]">YUVA HRMS</p>
          </div>
          <div className="px-7 pt-6 pb-7">
            <h1 className="mb-5 text-lg font-semibold text-ink">{heading}</h1>
            {children}
          </div>
        </div>
        {footer && <div className="mt-5 text-center text-sm text-muted">{footer}</div>}
      </div>
    </main>
  )
}
