import { Link } from 'react-router-dom'

import { Banner, PageHeader } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import type { NavItem } from './nav'

const PHASE_SCOPE: Record<number, string> = {
  2: 'Employee records, departments, designations and reporting managers.',
  3: 'Onboarding new hires: invites, document collection and verification.',
  4: 'Exits: exit checklists, asset return and access removal.',
  5: 'Office-network check-in and check-out, shifts, holidays and corrections.',
  6: 'Leave types, balances, applications and manager approval.',
  7: 'Daily and weekly timesheets, approval and comparison with attendance.',
  8: 'Salary structures, monthly payroll runs and payslips.',
  9: 'Internal training programs, assignments and progress.',
  10: 'Dashboards that bring the modules together.',
}

export function Placeholder({ item }: { item: NavItem }) {
  return (
    <>
      <PageHeader title={item.label} />
      <div className="max-w-xl rounded-lg border border-dashed border-line-strong bg-surface p-6">
        <p className="font-medium">Not built yet</p>
        <p className="mt-1 text-muted">
          This screen arrives in phase {item.phase}. {item.phase !== undefined && PHASE_SCOPE[item.phase]}
        </p>
      </div>
    </>
  )
}

export function NoAccess() {
  return (
    <div className="max-w-xl">
      <PageHeader title="You don’t have access" />
      <p className="text-muted">
        Your role doesn’t include this page. If you need it for your work, ask a Super Admin to review your access.
      </p>
      <Link to="/" className="mt-4 inline-block font-medium text-brand hover:underline">
        Go to Home
      </Link>
    </div>
  )
}

export function NotFound() {
  return (
    <div className="flex min-h-[60dvh] flex-col items-start justify-center px-6 mx-auto max-w-xl">
      <h1 className="text-[26px] font-semibold">Page not found</h1>
      <p className="mt-1.5 text-muted">The address may be mistyped, or the page has moved.</p>
      <Link to="/" className="mt-4 font-medium text-brand hover:underline">
        Go to Home
      </Link>
    </div>
  )
}

export function OnboardingPending() {
  const { me, signOut } = useAuth()
  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col justify-center gap-4 px-6">
      <h1 className="text-[26px] font-semibold">Complete your onboarding</h1>
      <Banner kind="attention">
        Your account is set up, but HR still needs your details and documents. The onboarding form opens here once that
        module is live.
      </Banner>
      <p className="text-muted">Signed in as {me?.full_name} ({me?.employee_id}).</p>
      <button onClick={() => signOut()} className="self-start font-medium text-brand hover:underline">
        Sign out
      </button>
    </main>
  )
}
