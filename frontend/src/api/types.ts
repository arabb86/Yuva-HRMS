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

/* ---------------- Phase 2: employees ---------------- */

export type EmploymentType = 'full_time' | 'intern' | 'contract' | 'consultant'
export type Gender = 'female' | 'male' | 'non_binary' | 'prefer_not_to_say'
export type DocumentCategory = 'id_proof' | 'address_proof' | 'education' | 'experience' | 'photo' | 'other'
export type OrgKind = 'departments' | 'designations' | 'locations'

export type OrgItem = { id: string; name: string; is_active: boolean; address: string | null; employee_count: number }
export type Ref = { id: string; name: string }
export type PersonRef = { id: string; employee_id: string; full_name: string; designation: string | null }

export type EmployeeListItem = {
  id: string
  employee_id: string
  full_name: string
  personal_email: string
  work_email: string | null
  mobile: string | null
  designation: Ref | null
  department: Ref | null
  location: Ref | null
  manager: PersonRef | null
  employment_type: EmploymentType | null
  date_of_joining: string | null
  employment_status: 'active' | 'exited'
}

export type Address = {
  address_line1: string | null
  address_line2: string | null
  city: string | null
  state: string | null
  postal_code: string | null
  country: string | null
}

export type Viewer = {
  relation: 'hr' | 'self' | 'manager'
  can_edit_employment: boolean
  can_edit_personal: boolean
  can_edit_contact: boolean
  can_edit_emergency: boolean
  can_reveal_pan: boolean
  can_view_documents: boolean
  can_manage_documents: boolean
  can_view_history: boolean
}

export type EmergencyContact = { name: string; relationship: string; phone: string }

export type EmployeeDetail = EmployeeListItem & {
  onboarding_status: OnboardingStatus
  has_login: boolean
  direct_reports: PersonRef[]
  date_of_birth: string | null
  gender: Gender | null
  address: Address | null
  pan_masked: string | null
  emergency_contacts: EmergencyContact[] | null
  viewer: Viewer
}

export type EmployeeDocument = {
  id: string
  category: DocumentCategory
  title: string
  original_filename: string
  content_type: string
  size_bytes: number
  uploaded_at: string
  uploaded_by: string | null
}

export type HistoryItem = {
  id: number
  occurred_at: string
  action: string
  actor_employee_id: string | null
  actor_name: string | null
  changes: { field: string; before: string | null; after: string | null }[]
  note: string | null
}
