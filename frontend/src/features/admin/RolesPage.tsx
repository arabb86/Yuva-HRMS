import { useQuery } from '@tanstack/react-query'
import { Check, Lock } from 'lucide-react'

import * as adminApi from '@/api/admin'
import { ApiError } from '@/api/client'
import { Banner, Card, PageHeader, Skeleton } from '@/components/ui'

const GROUPS: { label: string; match: (p: string) => boolean }[] = [
  { label: 'Self-service', match: (p) => p.startsWith('me.') },
  { label: 'Team', match: (p) => p.startsWith('team.') || p.endsWith('.team') },
  { label: 'HR', match: (p) => /^(dashboard|employees|onboarding|offboarding|attendance|leave|timesheets|training)\./.test(p) && !p.endsWith('.team') },
  { label: 'Payroll', match: (p) => p.startsWith('payroll.') },
  { label: 'System', match: (p) => /^(users|roles|audit|settings)\./.test(p) },
]

const ORDER = ['super_admin', 'hr_admin', 'manager', 'employee']
const PAYROLL = ['payroll.read', 'payroll.manage', 'payroll.approve']

export function RolesPage() {
  const roles = useQuery({ queryKey: ['roles'], queryFn: adminApi.listRoles })

  if (roles.isPending) {
    return (
      <>
        <PageHeader title="Roles" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{ORDER.map((r) => <Skeleton key={r} className="h-32 rounded-2xl" />)}</div>
      </>
    )
  }
  if (roles.isError) {
    return <Banner kind="bad" title="Couldn’t load roles">{roles.error instanceof ApiError ? roles.error.message : 'Try again.'}</Banner>
  }

  const sorted = [...roles.data].sort((a, b) => ORDER.indexOf(a.code) - ORDER.indexOf(b.code))
  const universe = [...new Set([...sorted.flatMap((r) => r.permissions), ...PAYROLL])].sort()

  return (
    <>
      <PageHeader title="Roles" description="What each role can do. The server checks these on every request, whatever the screen shows." />

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {sorted.map((r) => (
          <Card key={r.code} className="p-5">
            <p className="text-[16px] font-bold tracking-[-0.01em]">{r.name}</p>
            <p className="mt-1 min-h-[42px] text-[13.5px] text-ink-2">{r.description}</p>
            <p className="tabular mt-3 text-[13px] font-semibold text-brand-ink">{r.permissions.length} permissions</p>
          </Card>
        ))}
      </div>

      <div className="mb-6">
        <Banner kind="attention" title="Payroll access is switched off for every role">
          It stays off until YUVA decides who reviews and approves payroll runs.
        </Banner>
      </div>

      <Card className="overflow-x-auto">
        <table className="w-full min-w-[680px] text-left text-[14px]">
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="px-5 py-3.5 text-[12.5px] font-semibold text-ink-3">Permission</th>
              {sorted.map((r) => <th key={r.code} scope="col" className="w-32 px-3 py-3.5 text-center text-[13px] font-bold">{r.name}</th>)}
            </tr>
          </thead>
          {GROUPS.map((group) => {
            const perms = universe.filter(group.match)
            if (perms.length === 0) return null
            return (
              <tbody key={group.label}>
                <tr>
                  <th scope="colgroup" colSpan={sorted.length + 1} className="bg-surface-2 px-5 py-2 text-[12.5px] font-bold text-ink-2">{group.label}</th>
                </tr>
                {perms.map((p) => (
                  <tr key={p} className="border-t border-line">
                    <th scope="row" className="px-5 py-2.5 font-normal">
                      <code className="font-mono text-[13px] text-ink-2">{p}</code>
                    </th>
                    {sorted.map((r) => (
                      <td key={r.code} className="px-3 py-2.5 text-center">
                        {r.permissions.includes(p) ? (
                          <span className="inline-flex size-6 items-center justify-center rounded-full bg-good-soft text-good"><Check aria-label="Allowed" className="size-3.5" strokeWidth={3} /></span>
                        ) : PAYROLL.includes(p) ? (
                          <Lock aria-label="Not granted yet" className="mx-auto size-3.5 text-ink-3" />
                        ) : (
                          <span aria-label="Not allowed" className="text-line-2">—</span>
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            )
          })}
        </table>
      </Card>
    </>
  )
}
