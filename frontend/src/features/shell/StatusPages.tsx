import { Compass, Hammer, Lock } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Button, Card, EmptyState } from '@/components/ui'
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

const homeLink = (
  <Link to="/">
    <Button variant="secondary">Go to Home</Button>
  </Link>
)

export function Placeholder({ item }: { item: NavItem }) {
  return (
    <Card className="mx-auto mt-6 max-w-xl">
      <EmptyState icon={Hammer} title={`${item.label} arrives in phase ${item.phase}`} action={homeLink}>
        {item.phase !== undefined && PHASE_SCOPE[item.phase]}
      </EmptyState>
    </Card>
  )
}

export function NoAccess() {
  return (
    <Card className="mx-auto mt-6 max-w-xl">
      <EmptyState icon={Lock} title="You don’t have access to this page" action={homeLink}>
        Your role doesn’t include it. If you need it for your work, ask a Super Admin to review your access.
      </EmptyState>
    </Card>
  )
}

export function NotFound() {
  return (
    <Card className="mx-auto mt-6 max-w-xl">
      <EmptyState icon={Compass} title="Page not found" action={homeLink}>
        The address may be mistyped, or the page has moved.
      </EmptyState>
    </Card>
  )
}
