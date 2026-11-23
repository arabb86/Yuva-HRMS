import { useQuery } from '@tanstack/react-query'

import * as onbApi from '@/api/onboarding'
import type { RoleChoice } from '@/api/types'
import { useAuth } from '@/features/auth/AuthProvider'

/** Roles HR can give a new hire (23 Nov 2026): every role except the System Admin's and roles that manage users. */
export function useAssignableRoles(enabled = true) {
  const { can } = useAuth()
  return useQuery({ queryKey: ['onboarding', 'roles'], queryFn: onbApi.assignableRoles, enabled: enabled && can('onboarding.manage') })
}

/** Role cards to tick, one or more. Same look as the System Admin's role dialog. */
export function RolePicker({ roles, value, onChange, error }: {
  roles: RoleChoice[]; value: string[]; onChange: (next: string[]) => void; error?: string
}) {
  const toggle = (code: string, on: boolean) => onChange(on ? [...value, code] : value.filter((c) => c !== code))
  return (
    <fieldset className="flex flex-col gap-2.5">
      <legend className="sr-only">Roles</legend>
      {roles.map((r) => (
        <label key={r.code} className="flex cursor-pointer items-start gap-3 rounded-xl border border-line-2 px-3.5 py-3 transition-colors hover:bg-surface-2 has-[:checked]:border-brand has-[:checked]:bg-brand-soft">
          <input type="checkbox" value={r.code} checked={value.includes(r.code)} onChange={(e) => toggle(r.code, e.target.checked)}
            className="mt-0.5 size-[18px] accent-[var(--brand)]" />
          <span>
            <span className="block font-semibold">{r.name}</span>
            {r.description && <span className="block text-[13.5px] text-ink-2">{r.description}</span>}
          </span>
        </label>
      ))}
      {error && <p className="text-[13px] font-medium text-bad">{error}</p>}
    </fieldset>
  )
}
