import type { ReactNode } from 'react'

import { ThemeSwitch } from '@/components/ThemeSwitch'
import { LogoMark } from '@/features/shell/AppShell'

/** The badge every YUVA employee carries, drawn large as the sign-in hero. */
function IdCard() {
  return (
    <div aria-hidden className="relative w-[300px] rotate-[-5deg] select-none">
      {/* lanyard */}
      <div className="absolute -top-28 left-1/2 h-32 w-9 -translate-x-1/2 rounded-b-md bg-white/15" />
      <div className="absolute -top-2 left-1/2 h-6 w-14 -translate-x-1/2 rounded-md bg-white/30 ring-1 ring-white/30" />
      <div className="overflow-hidden rounded-[22px] bg-white text-[#1a1d24] shadow-[0_40px_80px_-24px_rgb(0_0_0/0.55)]">
        <div className="flex items-center gap-2.5 bg-[#1d3fc4] px-5 pt-7 pb-4 text-white">
          <span className="inline-flex size-7 items-center justify-center rounded-lg bg-white/15">
            <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 5l7 8 7-8M12 13v7" />
            </svg>
          </span>
          <span className="text-[13px] leading-tight font-semibold">YUVA Intelli Solutions</span>
        </div>
        <div className="flex flex-col items-center px-6 pt-6 pb-7">
          <div className="flex size-24 items-center justify-center rounded-2xl bg-[#eef2ff] text-[34px] font-bold text-[#1d3fc4]">YS</div>
          <p className="mt-4 text-[19px] font-bold tracking-[-0.01em]">Your name here</p>
          <p className="text-[13.5px] text-[#4b5260]">Your role at YUVA</p>
          <div className="mt-5 w-full rounded-xl bg-[#f1f3f6] px-4 py-3 text-center">
            <p className="text-[11.5px] font-semibold text-[#7d8492]">Employee ID</p>
            <p className="tabular text-[24px] font-bold tracking-[0.06em]">YIS0001</p>
          </div>
        </div>
      </div>
    </div>
  )
}

export function AuthCard({ heading, subheading, children, footer }: { heading: string; subheading?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <main className="flex flex-col px-6 py-8 sm:px-12">
        <div className="flex items-center gap-3">
          <LogoMark />
          <span className="text-[15.5px] font-bold tracking-[-0.01em]">YUVA HRMS</span>
          <ThemeSwitch className="ml-auto" />
        </div>
        <div className="mx-auto flex w-full max-w-[400px] flex-1 flex-col justify-center py-10">
          <h1 className="text-[30px] leading-tight font-bold tracking-[-0.025em]">{heading}</h1>
          {subheading && <p className="mt-2 text-[15px] text-ink-2">{subheading}</p>}
          <div className="mt-8">{children}</div>
          {footer && <div className="mt-8 text-[14px] text-ink-3">{footer}</div>}
        </div>
        <p className="text-[13px] text-ink-3">For YUVA Intelli Solutions employees only.</p>
      </main>

      <aside aria-hidden className="relative m-3 hidden overflow-hidden rounded-[28px] bg-[#1d3fc4] lg:flex lg:flex-col lg:justify-between">
        <div className="pointer-events-none absolute inset-0 opacity-[0.14]" style={{ backgroundImage: 'radial-gradient(circle at 1px 1px, white 1px, transparent 0)', backgroundSize: '22px 22px' }} />
        <div className="relative px-12 pt-14">
          <p className="max-w-[420px] text-[34px] leading-[1.12] font-bold tracking-[-0.025em] text-white">
            Everything about your work at YUVA, in one place.
          </p>
          <p className="mt-4 max-w-[380px] text-[15.5px] text-white/75">
            Your profile, attendance, leave, timesheets, payslips and training. One sign-in with your Employee ID.
          </p>
        </div>
        <div className="relative flex flex-1 items-center justify-center pt-24 pb-12">
          <IdCard />
        </div>
      </aside>
    </div>
  )
}
