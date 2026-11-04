import { Link } from 'react-router-dom'

import { PageHeader } from '@/components/ui'
import { useAuth } from '@/features/auth/AuthProvider'
import { NAV, ROLE_LABELS } from '@/features/shell/nav'

function greeting() {
  const hour = Number(new Intl.DateTimeFormat('en-IN', { hour: 'numeric', hour12: false, timeZone: 'Asia/Kolkata' }).format(new Date()))
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

export function HomePage() {
  const { me, can } = useAuth()
  if (!me) return null
  const available = NAV.flatMap((g) => g.items).filter((i) => i.to !== '/' && i.phase === undefined && (!i.permission || can(i.permission)))
  const comingSoon = NAV.flatMap((g) => g.items).filter((i) => i.phase !== undefined && (!i.permission || can(i.permission)))

  return (
    <>
      <PageHeader title={`${greeting()}, ${me.full_name.split(' ')[0]}`} />

      <section aria-label="Your account" className="mb-8 grid max-w-3xl gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-3">
        <div className="bg-surface p-4">
          <p className="text-sm text-muted">Employee ID</p>
          <p className="tabular mt-0.5 text-xl font-semibold tracking-[0.03em]">{me.employee_id}</p>
        </div>
        <div className="bg-surface p-4">
          <p className="text-sm text-muted">Role</p>
          <p className="mt-0.5 font-medium">{me.roles.map((r) => ROLE_LABELS[r] ?? r).join(', ')}</p>
        </div>
        <div className="bg-surface p-4">
          <p className="text-sm text-muted">Email on file</p>
          <p className="mt-0.5 truncate font-medium" title={me.email}>
            {me.email}
          </p>
        </div>
      </section>

      {available.length > 0 && (
        <section className="mb-8 max-w-3xl">
          <h2 className="mb-3 text-lg font-semibold">Available now</h2>
          <ul className="divide-y divide-line rounded-lg border border-line bg-surface">
            {available.map((item) => (
              <li key={item.to}>
                <Link to={item.to} className="flex items-center gap-3 px-4 py-3 hover:bg-sunk">
                  <item.icon aria-hidden className="size-4 text-brand" />
                  <span className="font-medium">{item.label}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="max-w-3xl">
        <h2 className="mb-1 text-lg font-semibold">On the way</h2>
        <p className="mb-3 text-muted">These parts of the system are being built in phases and will appear here as they go live.</p>
        <ul className="flex flex-wrap gap-2">
          {comingSoon.map((item) => (
            <li key={item.to} className="rounded-md border border-line bg-surface px-3 py-1.5 text-sm text-muted">
              {item.label} <span className="text-muted/70">(phase {item.phase})</span>
            </li>
          ))}
        </ul>
      </section>
    </>
  )
}
