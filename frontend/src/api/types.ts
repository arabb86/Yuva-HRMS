/** Types mirror the backend schemas (backend/app/schemas). Keep them in sync. */

export type OnboardingStatus = 'invited' | 'in_progress' | 'submitted' | 'returned' | 'active'

export type TokenOut = {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  must_change_password: boolean
}

export type Me = {
  user_id: string
  employee_id: string
  full_name: string
  email: string
  roles: string[]
  permissions: string[]
  onboarding_status: OnboardingStatus
  must_change_password: boolean
}

export type Page<T> = {
  items: T[]
  total: number
  page: number
  page_size: number
}

export type UserRow = {
  id: string
  employee_id: string
  full_name: string
  personal_email: string
  mobile: string | null
  roles: string[]
  is_active: boolean
  is_locked: boolean
  must_change_password: boolean
  temp_password_expires_at: string | null
  last_login_at: string | null
  created_at: string
  last_invite_status: 'queued' | 'sent' | 'failed' | null
}

export type UserCreate = {
  full_name: string
  personal_email: string
  mobile?: string | null
  roles: string[]
}

export type Role = {
  code: string
  name: string
  description: string
  permissions: string[]
}

export type AuditEntry = {
  id: number
  occurred_at: string
  actor_employee_id: string | null
  actor_name: string | null
  action: string
  entity_type: string | null
  entity_id: string | null
  ip: string | null
  details: Record<string, unknown>
}

export type AdminSummary = {
  total_users: number
  active_users: number
  pending_invites: number
  locked_accounts: number
  deactivated_users: number
  failed_invite_emails: number
  sign_ins_24h: number
  failed_sign_ins_24h: number
}
