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
  date_of_exit?: string | null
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
  can_reveal_bank: boolean
  can_manage_onboarding: boolean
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
  bank_account_masked: string | null
  bank_ifsc: string | null
  bank_name: string | null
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
  document_type: Ref | null
  review_status: 'pending' | 'verified' | 'rejected' | null
  review_note: string | null
  reviewed_at: string | null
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

/* ---------------- Phase 3: onboarding ---------------- */

export type DocumentType = {
  id: string
  name: string
  description: string | null
  category: DocumentCategory
  is_mandatory: boolean
  is_active: boolean
}

export type ChecklistItem = {
  key: 'personal' | 'contact' | 'address' | 'emergency' | 'bank' | 'documents'
  label: string
  done: boolean
  missing: string[]
}

export type DocumentRequirement = {
  type: DocumentType
  status: 'missing' | 'pending' | 'verified' | 'rejected'
  documents: EmployeeDocument[]
}

export type OnboardingView = {
  status: OnboardingStatus
  editable: boolean
  note: string | null
  submitted_at: string | null
  completed_at: string | null
  flagged_at: string | null
  reminder_sent_at: string | null
  reminder_due_on: string | null
  checklist: ChecklistItem[]
  requirements: DocumentRequirement[]
  progress_done: number
  progress_total: number
  can_submit: boolean
  submit_blockers: string[]
  can_activate: boolean
  activate_blockers: string[]
  employee: EmployeeDetail
}

export type OnboardingListItem = EmployeeListItem & {
  onboarding_status: OnboardingStatus
  progress_done: number
  progress_total: number
  submitted_at: string | null
  reminder_sent_at: string | null
  pending_documents: number
  overdue: boolean
}

export type OnboardingSummary = { invited: number; in_progress: number; submitted: number; returned: number; overdue: number }

/* ---------------- Offboarding ---------------- */

export type ExitType = 'resignation' | 'termination' | 'contract_end' | 'other'
export type ExitStatus = 'requested' | 'scheduled' | 'completed' | 'cancelled'
export type ChecklistOwner = 'hr' | 'manager'

export type ExitChecklistItem = {
  id: string
  title: string
  description: string | null
  owner: ChecklistOwner
  done: boolean
  done_at: string | null
  done_by: string | null
  note: string | null
  can_tick: boolean
}

export type ExitCase = {
  id: string
  status: ExitStatus
  exit_type: ExitType
  requested_last_day: string | null
  last_working_day: string | null
  notice_given_on: string | null
  reason: string | null
  initiated_by: string | null
  accepted_at: string | null
  completed_at: string | null
  cancelled_at: string | null
  cancel_reason: string | null
  settlement_status: string
  created_at: string
  days_left: number | null
  progress_done: number
  progress_total: number
  employee: EmployeeListItem
  items: ExitChecklistItem[]
  viewer: {
    relation: 'hr' | 'self' | 'manager'
    can_accept: boolean
    can_edit: boolean
    can_cancel: boolean
    can_complete: boolean
    can_withdraw: boolean
  }
}

export type ExitListItem = Pick<ExitCase, 'id' | 'status' | 'exit_type' | 'requested_last_day' | 'last_working_day' | 'days_left'
  | 'progress_done' | 'progress_total' | 'created_at' | 'employee'>

export type ExitSummary = { requested: number; scheduled: number; leaving_in_30_days: number; completed_last_30_days: number }

export type ExitTemplateItem = { id: string; title: string; description: string | null; owner: ChecklistOwner; is_active: boolean }
