import type { ReactNode } from 'react'
import { KeyRound, LifeBuoy, Mail, type LucideIcon } from 'lucide-react'


/** Help for people signing in, shown beside the form on wide screens. (YUVA has no physical ID badges, 12 Nov 2026.) */
const HELP: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: Mail, title: 'First time here?', text: 'Your Employee ID (like YIS0001) and a temporary password are in the invite email you received. You’ll choose your own password when you first sign in.' },
  { icon: KeyRound, title: 'Forgot your password?', text: 'Use “Forgot password?” below the form and we’ll email you a link to set a new one.' },
  { icon: LifeBuoy, title: 'Need help?', text: 'Contact HR if your invite has expired or your account is locked.' },
]

export function AuthCard({ heading, subheading, children, footer }: { heading: string; subheading?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:h-dvh lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)]">
      <main className="relative isolate flex flex-col px-6 py-8 sm:px-12 lg:overflow-y-auto">
        <div aria-hidden className="wash-glow pointer-events-none absolute inset-0 -z-10" />
        <div aria-hidden className="wash-stripes pointer-events-none absolute inset-0 -z-10" />
        <div className="flex items-center gap-3">
          <img src="/brand/yuva-logo.png" alt="YUVA Intelli AI Solutions" className="h-12 w-auto" />
          <span aria-hidden className="h-7 w-px bg-line-2" />
          <span className="text-[15.5px] font-semibold tracking-[-0.01em] text-ink-2">HRMS</span>
        </div>
        <div className="mx-auto flex w-full max-w-[400px] flex-1 flex-col justify-center py-10">
          <h1 className="text-[30px] leading-tight font-bold tracking-[-0.025em]">{heading}</h1>
          {subheading && <p className="mt-2 text-[15px] text-ink-2">{subheading}</p>}
          <div className="mt-8">{children}</div>
          {footer && <div className="mt-8 text-[14px] text-ink-3">{footer}</div>}
        </div>
        <p className="text-[13px] text-ink-3">For YUVA Intelli AI Solutions Pvt Ltd employees only.</p>
      </main>

      <aside aria-label="Help with signing in" className="relative m-3 hidden overflow-hidden rounded-[28px] bg-[#454e87] lg:flex lg:flex-col">
        <div aria-hidden className="pointer-events-none absolute inset-0 opacity-[0.14]" style={{ backgroundImage: 'radial-gradient(circle at 1px 1px, white 1px, transparent 0)', backgroundSize: '22px 22px' }} />
        {/* The Y's long orange stroke from the YUVA logo, large and faint in the corner. */}
        <svg aria-hidden viewBox="0 0 24 24" fill="none" strokeLinecap="round" className="pointer-events-none absolute -right-16 -bottom-20 size-[420px]">
          <path d="M6 4.5 12.2 12" stroke="#ffffff" strokeOpacity="0.07" strokeWidth="2.6" />
          <path d="M18.5 4 8.5 20" stroke="#ff9e01" strokeOpacity="0.35" strokeWidth="3.2" />
        </svg>
        <div className="relative flex flex-1 flex-col justify-center px-12 py-10 xl:px-16">
          <p className="max-w-[460px] font-[family-name:var(--font-display)] text-[34px] leading-[1.1] font-semibold tracking-[-0.02em] text-white [@media(max-height:760px)]:text-[28px]">
            Everything about your work at YUVA, <span className="text-[#ffb23f]">in one place.</span>
          </p>
          <p className="mt-3 max-w-[420px] text-[15px] text-white/85">
            Your profile, attendance, leave, timesheets, payslips and training. One sign-in with your Employee ID.
          </p>
          <ul className="mt-10 flex max-w-[460px] flex-col gap-3 [@media(max-height:760px)]:mt-6 [@media(max-height:760px)]:gap-2">
            {HELP.map(({ icon: Icon, title, text }) => (
              <li key={title} className="flex gap-4 rounded-2xl bg-white/[0.08] p-4 ring-1 ring-white/10 backdrop-blur-[2px]">
                <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#ff9e01]/15 text-[#ffb23f]"><Icon className="size-5" /></span>
                <span>
                  <span className="block text-[15px] font-semibold text-white">{title}</span>
                  <span className="mt-0.5 block text-[14px] leading-snug text-white/85">{text}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      </aside>
    </div>
  )
}
