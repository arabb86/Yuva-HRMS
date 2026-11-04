import { useQuery } from '@tanstack/react-query'
import { Check } from 'lucide-react'

import * as adminApi from '@/api/admin'
import { ApiError } from '@/api/client'
import { Banner, PageHeader, Spinner } from '@/components/ui'

const GROUPS: { label: string; match: (p: string) => boolean }[] = [
  { label: 'Self-service', match: (p) => p.startsWith('me.') },
  { label: 'Team', match: (p) => p.startsWith('team.') || p.endsWith('.team') },
  { label: 'Payroll', match: (p) => p.startsWith('payroll.') },
  { label: 'HR', match: (p) => /^(dashboard|employees|onboarding|offboarding|attendance|leave|timesheets|training)\./.test(p) && !p.endsWith('.team') },
  { label: 'System', match: (p) => /^(users|roles|audit|settings)\./.test(p) },
]

const ORDER = ['super_admin', 'hr_admin', 'manager', 'employee']

export function RolesPage() {
  const roles = useQuery({ queryKey: ['roles'], queryFn: adminApi.listRoles })

  if (roles.isPending) return <Spinner label="Loading roles" />
  if (roles.isError) {
    return <Banner kind="bad" title="Couldn’t load roles">{roles.error instanceof ApiError ? roles.error.message : 'Try again.'}</Banner>
  }

  const sorted = [...roles.data].sort((a, b) => ORDER.indexOf(a.code) - ORDER.indexOf(b.code))
  const all = [...new Set(sorted.flatMap((r) => r.permissions))]
  const known = new Set(all)
  // Payroll permissions are granted to nobody yet, so list them explicitly.
  for (const p of ['payroll.read', 'payroll.manage', 'payroll.approve']) known.add(p)
  const universe = [...known].sort()

  return (
    <>
      <PageHeader
        title="Roles"
        description="What each role can do. The server checks these on every request. Payroll access is not given to any role until YUVA decides who reviews and approves payroll."
      />
      <div className="overflow-x-auto rounded-lg border border-line bg-surface">
        <table className="w-full min-w-[640px] text-left text-[14.5px]">
          <thead className="border-b border-line bg-sunk text-sm">
            <tr>
              <th scope="col" className="px-4 py-2.5 font-medium text-muted">Permission</th>
              {sorted.map((r) => (
                <th key={r.code} scope="col" className="w-32 px-4 py-2.5 text-center font-semibold">{r.name}</th>
              ))}
            </tr>
          </thead>
          {GROUPS.map((group) => {
            const perms = universe.filter(group.match)
            if (perms.length === 0) return null
            return (
              <tbody key={group.label} className="divide-y divide-line border-b border-line last:border-b-0">
                <tr className="bg-paper">
                  <th scope="colgroup" colSpan={sorted.length + 1} className="px-4 pt-4 pb-1.5 text-sm font-semibold text-muted">
                    {group.label}
                  </th>
                </tr>
                {perms.map((p) => (
                  <tr key={p}>
                    <th scope="row" className="px-4 py-2 font-normal">
                      <code className="text-[13.5px] text-ink">{p}</code>
                    </th>
                    {sorted.map((r) => (
                      <td key={r.code} className="px-4 py-2 text-center">
                        {r.permissions.includes(p) ? (
                          <Check aria-label="Allowed" className="mx-auto size-4 text-good" />
                        ) : (
                          <span aria-label="Not allowed" className="text-line-strong">–</span>
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            )
          })}
        </table>
      </div>
    </>
  )
}
