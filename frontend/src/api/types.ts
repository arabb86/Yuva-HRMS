/** Types mirror the backend schemas (backend/app/schemas). Keep them in sync. */

export type OnboardingStatus = 'invited' | 'in_progress' | 'submitted' | 'offer_released' | 'offer_signed' | 'returned' | 'active' | 'cancelled'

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
  role_names: string[]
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

export type Role = {
  code: string
  name: string
  description: string
  permissions: string[]
  built_in: boolean
  user_count: number
}

export type PermissionInfo = { code: string; description: string }

export type HrApprover = { user_id: string | null; employee_id: string | null; full_name: string | null; is_default: boolean; problem: string | null }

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

export type ReviewPerson = { user_id: string; employee_id: string; name: string; roles: string[]; note: string | null; at: string | null }

/** Who can get in, and with what powers (18 Nov 2026). */
export type AccessReview = {
  accounts: number
  leavers_active: ReviewPerson[]
  /** Strong powers HR gave during onboarding that the System Admin hasn't looked at yet (23 Nov 2026). */
  hr_grants: ReviewPerson[]
  powers: ReviewPerson[]
  roles: { code: string; name: string; count: number; built_in: boolean }[]
  never_signed_in: ReviewPerson[]
  dormant: ReviewPerson[]
  dormant_days: number
  failed_by_account: { user_id: string; employee_id: string; name: string; count: number; last_at: string; locked: boolean }[]
  failed_unknown_ids: number
  failed_days: number
}

/* ---------------- Phase 2: employees ---------------- */

export type EmploymentType = 'full_time' | 'intern' | 'contract' | 'consultant'
export type Gender = 'female' | 'male' | 'non_binary' | 'prefer_not_to_say'
export type DocumentCategory = 'id_proof' | 'address_proof' | 'education' | 'experience' | 'photo' | 'offer_letter' | 'exit_letter' | 'other'
export type OrgKind = 'departments' | 'designations' // no work locations: YUVA has one office

export type OrgItem = { id: string; name: string; is_active: boolean; address: string | null; employee_count: number }
export type Ref = { id: string; name: string }
export type PersonRef = { id: string; employee_id: string; full_name: string; designation: string | null }

export type EmployeeListItem = {
  id: string
  employee_id: string
  full_name: string
  personal_email: string | null  // HR and the person themselves only (25 Nov 2026)
  work_email: string | null
  mobile: string | null
  designation: Ref | null
  department: Ref | null
  location: Ref | null
  employment_type: EmploymentType | null
  date_of_joining: string | null
  employment_status: 'active' | 'exited'
  date_of_exit?: string | null
  reporting_manager?: PersonRef | null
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
  probation_end_date?: string | null
  is_fresher?: boolean
  experience_years?: number | null
  experience_months?: number | null
  address_differs_from_aadhaar?: boolean
  shift: { id: string; name: string } | null
  has_login: boolean
  date_of_birth: string | null
  gender: Gender | null
  address: Address | null
  pan_masked: string | null
  bank_account_masked: string | null
  bank_ifsc: string | null
  bank_name: string | null
  emergency_contacts: EmergencyContact[] | null
  invite?: InviteState | null // HR only (5 Dec 2026)
  previous_employee?: {
    id: string
    employee_id: string
    full_name: string
    date_of_joining: string | null
    date_of_exit: string | null
  } | null
  viewer: Viewer
}

export type FormerEmployee = {
  id: string
  employee_id: string
  full_name: string
  personal_email: string
  mobile: string | null
  date_of_joining: string | null
  date_of_exit: string | null
  exit_type: string | null
  eligible: boolean
  ineligible_reason: string | null
}

/** Where someone's sign-in invite stands. HR only. */
export type InviteState = {
  signed_in: boolean
  is_active: boolean
  last_invite_at: string | null
  last_invite_status: 'queued' | 'sent' | 'failed' | null
  expires_at: string | null
  expired: boolean
  can_remind: boolean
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
  system_letter: boolean // offer letter, signed offer, relieving letter: never deleted (15 Dec 2026)
  request_id: string | null // set while this is an employee's new upload waiting for HR
}

/** HR asks a current employee for a document (15 Dec 2026). */
export type DocumentRequest = {
  id: string
  employee_id: string
  employee_code: string
  full_name: string
  title: string
  category: DocumentCategory
  reason: string
  status: 'open' | 'uploaded'
  requested_at: string
  uploaded_at: string | null
  document_id: string | null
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
  experienced_only?: boolean
  mandatory_when_address_differs?: boolean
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
  cancelled_at?: string | null
  cancel_reason?: string | null
  invite?: InviteState | null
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
  /** Never completed onboarding: gets the offer letter round before going active (19 Nov 2026). */
  new_hire: boolean
  offer: OfferInfo | null
  can_release_offer: boolean
  release_blockers: string[]
  can_upload_signed: boolean
  employee: EmployeeDetail
  /** The new hire's roles; HR can change them until onboarding is complete (23 Nov 2026). HR only. */
  roles: RoleChoice[]
  can_change_roles: boolean
}

/** The offer letter HR writes (3 Dec 2026): a list of blocks. **Bold** works inside any text. */
export type LetterBlock = {
  type: 'heading' | 'paragraph' | 'bullets' | 'table'
  text: string
  items: string[]
  rows: string[][]
  header: boolean
}
export type LetterContent = { blocks: LetterBlock[] }
/** A {{marker}} the system fills in for each candidate; value is empty when it isn't known yet. */
export type LetterMarker = { key: string; label: string; value: string | null }
export type OfferLetterView = {
  draft: { content: LetterContent; based_on_id: string | null; based_on_name: string | null; updated_at: string; updated_by: string | null } | null
  markers: LetterMarker[]
}
export type LetterTextItem = { id: string; name: string; created_at: string; created_by: string | null }
export type LetterTextFull = LetterTextItem & { content: LetterContent }

/** A role HR can give a new hire. */
export type RoleChoice = { code: string; name: string; description: string | null }

export type OfferInfo = {
  letter_id: string
  released_at: string | null
  signed_id: string | null
  signed_at: string | null
  signed_filename: string | null
}

export type OfferSignatory = {
  director_name: string
  director_designation: string
  has_signature: boolean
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

export type OnboardingSummary = { invited: number; in_progress: number; submitted: number; offer_released: number; offer_signed: number; returned: number; overdue: number; cancelled?: number }

/* ---------------- Offboarding ---------------- */

export type ExitType = 'resignation' | 'termination' | 'contract_end' | 'absconding' | 'other'
export type ExitStatus = 'requested' | 'scheduled' | 'completed' | 'cancelled'

export type OwnerRole = 'manager' | 'hr' | 'hr_finance'

export type ExitChecklistItem = {
  id: string
  title: string
  description: string | null
  owner_role: OwnerRole
  file_required_label: string | null
  file_name: string | null
  has_file: boolean
  can_view_file: boolean
  can_upload_file: boolean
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
  buyout_status: 'none' | 'requested' | 'approved' | 'rejected'
  buyout_decided_at: string | null
  withdraw_request_status: 'none' | 'requested' | 'approved' | 'declined'
  withdraw_request_reason: string | null
  withdraw_requested_at: string | null
  withdraw_decline_reason: string | null
  settlement_status: string
  settlement_due_date: string | null
  created_at: string
  days_left: number | null
  progress_done: number
  progress_total: number
  employee: EmployeeListItem
  items: ExitChecklistItem[]
  viewer: {
    relation: 'hr' | 'manager' | 'self'
    can_accept: boolean
    can_decide_buyout: boolean
    can_edit: boolean
    can_cancel: boolean
    can_complete: boolean
    can_withdraw: boolean
    can_request_withdraw: boolean
    can_decide_withdraw: boolean
    /** The relieving and experience letter (HR only, 19 Nov 2026). Warnings are unticked checklist items. */
    can_release_letter: boolean
    letter_blockers: string[]
    letter_warnings: string[]
  }
  letter: ExitLetter | null
  relieving_letter: ExitLetter | null
  experience_letter: ExitLetter | null
}

export type ExitLetter = { doc_id: string | null; filename: string | null; released_at: string; released_by: string | null; emailed_at: string | null }

export type ExitListItem = Pick<ExitCase, 'id' | 'status' | 'exit_type' | 'requested_last_day' | 'last_working_day' | 'days_left'
  | 'progress_done' | 'progress_total' | 'created_at' | 'employee' | 'buyout_status'> & { letter_released: boolean }

export type AbscondingFlag = {
  employee_id: string
  employee_code: string
  full_name: string
  department: string | null
  designation: string | null
  absent_working_days: number
  in_notice: boolean
}

export type SettlementDue = {
  case_id: string
  employee_id: string
  employee_code: string
  full_name: string
  last_working_day: string
  due_date: string
  overdue: boolean
}

export type ExitSummary = { requested: number; scheduled: number; leaving_in_30_days: number; completed_last_30_days: number; letters_to_release: number }

export type ExitTemplateItem = { id: string; title: string; description: string | null; owner_role: OwnerRole; file_required_label: string | null; is_active: boolean }

/* ---------------- Attendance ---------------- */

export type DayStatus = 'upcoming' | 'not_checked_in' | 'working' | 'present' | 'half_day' | 'absent' | 'on_leave' | 'missing_checkout'
  | 'weekly_off' | 'holiday' | 'not_employed'

export type AttendanceDay = {
  date: string
  day_type: 'working' | 'weekly_off' | 'holiday'
  holiday_name: string | null
  status: DayStatus
  check_in: string | null
  check_out: string | null
  check_in_at: string | null
  check_out_at: string | null
  check_in_network: string | null
  check_out_network: string | null
  remote: 'work_from_home' | 'on_duty' | null
  late: boolean
  late_minutes: number
  late_covered: boolean
  left_early: boolean
  early_minutes: number
  worked_minutes: number | null
  overtime_minutes: number
  shift: { name: string; start: string; end: string; full_day_minutes: number; half_day_minutes: number; grace_minutes: number } | null
  is_corrected: boolean
  note: string | null
  has_pending_request: boolean
  leave: string | null
  leave_half: 'first' | 'second' | null
}

export type AttendanceSummary = {
  working_days: number; on_leave: number; present: number; half_day: number; absent: number; missing_checkout: number; late: number; late_covered: number; late_penalty_days: number
  left_early: number; remote: number; holidays: number; weekly_offs: number; worked_minutes: number; overtime_minutes: number
}

export type AttendanceMonth = { month: string; employee: EmployeeListItem; days: AttendanceDay[]; summary: AttendanceSummary; can_edit: boolean }

export type AttendanceToday = {
  day: AttendanceDay
  network: { ip: string | null; network: string | null; allowed: boolean }
  can_check_in: boolean
  can_check_out: boolean
  left_early_enabled: boolean
  /** Before the joining date: when check-in opens, and that day's shift (20 Nov 2026). */
  starts_on: string | null
  first_day: AttendanceDay | null
}

export type RequestKind = 'correction' | 'work_from_home' | 'on_duty'
export type RequestStatus = 'pending' | 'manager_approved' | 'approved' | 'rejected' | 'cancelled'

export type AttendanceRequest = {
  id: string
  kind: RequestKind
  start_date: string
  end_date: string
  check_in_time: string | null
  check_out_time: string | null
  reason: string
  status: RequestStatus
  created_at: string
  manager_id?: string | null
  manager_name?: string | null
  manager_action_at?: string | null
  manager_note?: string | null
  reviewed_by: string | null
  reviewed_at: string | null
  review_note: string | null
  employee: EmployeeListItem
  can_review: boolean
  can_cancel: boolean
  document_name: string | null
  document_size: number | null
}

export type RegisterRow = { employee: EmployeeListItem; day: AttendanceDay }
export type ReportRow = { employee: EmployeeListItem; summary: AttendanceSummary }
export type AttendanceCounts = { date: string; expected: number; checked_in: number; late: number; not_checked_in: number; remote: number; pending_requests: number }

export type OfficeNetwork = { id: string; name: string; cidr: string; is_active: boolean; is_private: boolean; created_at: string }
export type NetworksView = {
  networks: OfficeNetwork[]
  your_ip: string | null
  your_network: string | null
  rejected_recently: { ip: string; attempts: number; people: number; last_at: string }[]
}
export type ShiftDay = { weekday: number; start_time: string; end_time: string; full_day_minutes: number; half_day_minutes: number }
export type Shift = { id: string; name: string; is_default: boolean; is_active: boolean; grace_minutes: number; early_leave_minutes: number; days: ShiftDay[]; people: number }
export type Holiday = { id: string; date: string; name: string }

/* ---------------- Leave ---------------- */

export type CreditMethod = 'yearly' | 'quarterly' | 'monthly' | 'none'
export type CarryForward = 'none' | 'all' | 'capped'
export type LeaveStatus = 'pending' | 'manager_approved' | 'approved' | 'rejected' | 'cancelled'
export type HalfDay = 'first' | 'second'

export type LeaveType = {
  id: string
  name: string
  code: string
  color: string
  description: string | null
  is_paid: boolean
  credit_method: CreditMethod
  next_credit_method?: CreditMethod | null
  next_credit_from_year?: number | null
  annual_days: string | null
  prorate_on_joining: boolean
  carry_forward: CarryForward
  carry_forward_cap: string | null
  allow_half_day: boolean
  count_non_working_days: boolean
  allow_negative: boolean
  backdate_days: number
  min_notice_days?: number
  document_after_days: string | null
  employment_types: string[] | null
  is_active: boolean
  in_use: boolean
}

export type LeaveBalance = {
  leave_type: LeaveType
  credited: string; carried: string; adjusted: string; used: string; booked: string; balance: string; available: string
  year_total: string | null
}

export type MyLeave = { year: number; year_start: string; year_end: string; balances: LeaveBalance[]; can_apply: boolean }

export type LeaveRequest = {
  id: string
  employee: EmployeeListItem
  leave_type: LeaveType
  leave_year: number
  start_date: string
  end_date: string
  half_day: HalfDay | null
  days: string
  unpaid_days?: string
  exception_reason?: string | null
  reason: string
  status: LeaveStatus
  created_at: string
  manager_id?: string | null
  manager_name?: string | null
  manager_action_at?: string | null
  manager_note?: string | null
  reviewed_by: string | null
  reviewed_at: string | null
  review_note: string | null
  cancelled_by: string | null
  cancelled_at: string | null
  cancel_note: string | null
  original_end_date: string | null
  document_name: string | null
  document_required: boolean
  can_review: boolean
  can_cancel: boolean
  cancel_needs_date: boolean
  can_attach: boolean
  review_context: ReviewContext | null
}

/** Beside a waiting request, for the person who can approve it. */
export type ReviewContext = {
  available_before: string
  available_after: string
  allow_negative: boolean
  others_off: { employee: EmployeeListItem; start_date: string; end_date: string; half_day: HalfDay | null; type_name: string; color: string; status: 'pending' | 'approved' }[]
  holidays: { date: string; name: string }[]
  not_counted: number
}

export type LedgerLine = { id: string; leave_type: string; leave_year: number; kind: 'credit' | 'carry_forward' | 'lapse' | 'adjustment' | 'leave' | 'refund'; days: string; note: string | null; by: string | null; created_at: string }
export type LeavePreview = { days: string; available: string | null; enough: boolean; document_required: boolean; message: string | null }
export type CalendarLeave = { id: string; start_date: string; end_date: string; half_day: HalfDay | null; code: string; color: string; type_name: string; status: 'pending' | 'approved' }
export type CalendarRow = { employee: EmployeeListItem; leaves: CalendarLeave[] }
export type EmployeeLeave = { employee: EmployeeListItem; year: number; balances: LeaveBalance[]; requests: LeaveRequest[]; ledger: LedgerLine[]; can_adjust: boolean }
export type LeaveReportRow = { employee: EmployeeListItem; balances: LeaveBalance[] }

/* ---------------- Timesheets ---------------- */

export type TimesheetStatus = 'draft' | 'submitted' | 'manager_approved' | 'approved' | 'rejected'
export type Project = { id: string; name: string; client: string | null; description: string | null; is_active: boolean }
export type TaskCategory = { id: string; name: string; is_active: boolean }
export type TsAttendance = { status: DayStatus; day_type: string; minutes: number | null; leave: string | null; remote: string | null }
export type TsFlag = { kind: 'more_than_office' | 'less_than_office' | 'no_attendance' | 'on_leave'; message: string }

export type Timesheet = {
  id: string | null
  work_date: string
  employee: EmployeeListItem
  status: TimesheetStatus | null
  total_minutes: number
  entries: { id: string; project: Project | null; category: TaskCategory; minutes: number; description: string }[]
  submitted_at: string | null
  times_submitted: number
  manager_id?: string | null
  manager_name?: string | null
  manager_action_at?: string | null
  manager_note?: string | null
  reviewed_by: string | null
  reviewed_at: string | null
  review_note: string | null
  attendance: TsAttendance
  flag: TsFlag | null
  history: { action: string; by: string | null; note: string | null; at: string }[]
  can_edit: boolean
  can_submit: boolean
  can_recall: boolean
  can_review: boolean
  can_reopen: boolean
}

export type TsDay = { date: string; day_type: string; attendance: TsAttendance; timesheet_id: string | null; status: TimesheetStatus | null; total_minutes: number; flag: TsFlag | null; missing: boolean }
export type TsMonth = { month: string; employee: EmployeeListItem; days: TsDay[]; logged_minutes: number; approved_minutes: number; missing_days: number; flagged_days: number }
export type TsReport = {
  month: string
  by_project: { project: string; client: string | null; minutes: number; people: number }[]
  by_category: { project: string; client: string | null; minutes: number; people: number }[]
  by_person: { employee: EmployeeListItem; logged_minutes: number; approved_minutes: number; office_minutes: number; submitted_days: number; missing_days: number; flagged_days: number }[]
}

export type MonthlyTimesheetStatus = 'draft' | 'submitted' | 'manager_approved' | 'returned' | 'approved'

export type MonthlyDayRow = {
  date: string
  day_type: string
  status: string
  late: boolean
  remote: string | null
  check_in: string | null
  check_out: string | null
  office_minutes: number | null
  is_corrected: boolean
  has_pending_request: boolean
  leave_name: string | null
  holiday_name: string | null
  activity_minutes: number
  entries: { id: string; project: Project | null; category: TaskCategory; minutes: number; description: string }[]
  flag: { kind: string; message: string } | null
  no_activities: boolean
}

export type MonthlyWarning = {
  kind: 'missed_checkout' | 'pending_correction' | 'no_activities' | 'discrepancy'
  date: string
  message: string
}

export type MonthlyTimesheet = {
  id: string | null
  month: string
  employee: EmployeeListItem
  status: MonthlyTimesheetStatus
  deadline: string
  can_submit: boolean
  can_hr_submit?: boolean
  can_edit: boolean
  can_review: boolean
  can_reopen: boolean
  submitted_at: string | null
  manager_name: string | null
  manager_action_at: string | null
  manager_note: string | null
  reviewed_by: string | null
  reviewed_at: string | null
  review_note: string | null
  reopened_by: string | null
  reopened_at: string | null
  reopen_reason: string | null
  office_minutes_total: number
  activity_minutes_total: number
  days: MonthlyDayRow[]
  warnings: MonthlyWarning[]
  history: { action: string; by: string | null; note: string | null; at: string }[]
}

export type MonthlyQueueItem = {
  id: string
  month: string
  employee: EmployeeListItem
  status: MonthlyTimesheetStatus
  deadline: string
  submitted_at: string | null
  office_minutes_total: number
  activity_minutes_total: number
  warning_count: number
  can_review: boolean
}

export type LateTimesheetItem = {
  month: string
  deadline: string
  employee: EmployeeListItem
  status: MonthlyTimesheetStatus
}

/* ---------------- Payroll ---------------- */

export type ComponentKind = 'earning' | 'employer' | 'deduction'
export type ComponentMethod = 'fixed' | 'percent_ctc' | 'percent_of' | 'percent_gross' | 'remainder' | 'slab' | 'manual'
export type Slab = { up_to: string | number | null; amount: string | number }

export type SalaryComponent = {
  id: string; name: string; code: string; kind: ComponentKind; method: ComponentMethod
  value: string | null; base_code: string | null; base_cap: string | null; gross_limit: string | null; slabs: Slab[] | null
  prorate: boolean; applies_by_default: boolean; is_active: boolean; description: string | null; basis: string; position: number
}

export type BreakdownLine = { component_id: string; code: string; name: string; kind: ComponentKind; basis: string; full: string | null; amount: string }
export type PayIssue = { level: 'block' | 'warn'; message: string }
export type PayPreview = { monthly_ctc: string; gross: string; employer_costs: string; deductions: string; net: string; lines: BreakdownLine[]; exceptions: PayIssue[] }
export type Override = { enabled?: boolean | null; value?: string | number | null }

export type Salary = {
  id: string; effective_from: string; annual_ctc: string; monthly_ctc: string; overrides: Record<string, Override>
  note: string | null; approval_status?: 'waiting' | 'approved' | 'returned'; reviewed_by?: string | null; reviewed_at?: string | null; review_note?: string | null; can_approve?: boolean
  created_by: string | null; created_at: string; can_delete: boolean
}
export type SalaryRow = {
  employee: EmployeeListItem; current: Salary | null; upcoming: Salary | null; monthly_gross: string | null; monthly_net: string | null
  not_paid_through_payroll?: boolean; waiting_approval?: boolean
}
export type SalaryDetail = { employee: EmployeeListItem; history: Salary[]; preview: PayPreview | null; can_edit: boolean; not_paid_through_payroll?: boolean }

export type RunStatus = 'draft' | 'submitted' | 'verified' | 'approved' | 'paid' | 'returned' | 'finalized'
export type PayTotals = { people: number; on_hold: number; gross: string; employer_costs: string; deductions: string; net: string; ctc: string; blocking: number; warnings: number }
export type RunSummary = {
  id: string; month: string; status: RunStatus; version: number; due_date: string
  submitted_at: string | null; submitted_by: string | null
  verified_at: string | null; verified_by: string | null
  approved_at: string | null; approved_by: string | null
  paid_at: string | null; paid_by: string | null
  transfer_date: string | null; bank_reference: string | null
  finalized_at: string | null; finalized_by: string | null
  totals: PayTotals
}
export type PayLine = {
  id: string; employee: EmployeeListItem; on_hold: boolean; manual: Record<string, string>; extra_unpaid_days: string; note: string | null
  annual_ctc: string; monthly_ctc: string; period_days: string; employed_days: string; leave_unpaid_days: string; late_count: number; late_penalty_days: string; auto_unpaid_days: string; auto_unpaid_removed_days: string; auto_unpaid_remove_reason: string | null; paid_days: string
  gross: string; employer_costs: string; deductions: string; net: string; breakdown: BreakdownLine[]; exceptions: PayIssue[]; can_edit: boolean
}
export type ReopenRequest = {
  id: string; version_before: number; reason: string; requested_by: string | null; requested_at: string
  status: 'pending' | 'approved' | 'refused'; decided_by: string | null; decided_at: string | null
  decision_note: string | null; changed_employees: { employee_id: string; employee_code: string; full_name: string }[] | null
}
export type PayrollAdjustment = {
  id: string; employee: EmployeeListItem; source_month: string; days: string; amount: string
  cause_type: string; cause_id: string | null; reason: string; created_at: string
  settled_run_id: string | null; settled_at: string | null; settled_by_hand: boolean; settled_by_hand_note: string | null
}
export type RunDetail = RunSummary & {
  lines: PayLine[]; not_included: EmployeeListItem[]; manual_components: SalaryComponent[]
  events: { action: string; note: string | null; by: string | null; at: string }[]
  reopen_requests?: ReopenRequest[]
  waiting_adjustments?: PayrollAdjustment[]
  settings: { lop_basis?: string; absent_as_unpaid?: boolean }
  can_edit: boolean; can_submit: boolean; can_verify: boolean; can_approve: boolean; can_pay: boolean; can_return: boolean; can_reopen: boolean; can_decide_reopen?: boolean; can_download_bank: boolean
}
export type PayslipSummary = { month: string; version: number; released_at: string; gross: string; net: string }
export type Payslip = {
  month: string; version: number; released_at: string; company: string
  employee: { full_name: string; employee_id: string; designation: string | null; department: string | null; date_of_joining: string | null; pan: string | null; bank_name: string | null; bank_account: string | null; bank_ifsc: string | null }
  annual_ctc: string; monthly_ctc: string; period_days: string; employed_days: string; leave_unpaid_days: string; extra_unpaid_days: string; paid_days: string
  gross: string; employer_costs: string; deductions: string; net: string; breakdown: BreakdownLine[]
}

/* Reimbursements */
export type ReimbursementType = 'mobile_internet' | 'business_travel' | 'client_meeting' | 'other_pre_approved'
export type ReimbursementStatus = 'submitted' | 'manager_approved' | 'returned' | 'rejected' | 'verified' | 'paid' | 'withdrawn'
export type ReimbursementReceipt = { id: string; file_name: string; file_type: string; file_size: number; created_at: string }
export type ReimbursementClaim = {
  id: string; employee: EmployeeListItem; claim_type: ReimbursementType; expense_date: string; amount: string
  business_purpose: string; project_client: string; pre_approved_by: string | null; pre_approved_on: string | null
  status: ReimbursementStatus; manager_reviewer: string | null; manager_reviewed_at: string | null; manager_note: string | null
  finance_reviewer: string | null; finance_reviewed_at: string | null; finance_note: string | null
  payout_mode: 'payroll' | 'separate' | null; payroll_month: string | null; payroll_component_id: string | null
  payroll_component_name: string | null; payment_date: string | null; bank_reference: string | null; paid_at: string | null
  receipts: ReimbursementReceipt[]; can_edit: boolean; can_withdraw: boolean; can_manager_act: boolean; can_finance_act: boolean
  created_at: string; updated_at: string
}

/* Training (Phase 9) */
export type ProgramStatus = 'draft' | 'published' | 'archived'
export type StepKind = 'document' | 'link' | 'text' | 'quiz'
export type TrainingState = 'not_started' | 'in_progress' | 'completed'
export type QuizQuestion = { question: string; options: string[]; correct_index?: number }
export type TrainingStep = {
  id: string; position: number; kind: StepKind; title: string; body: string | null; url: string | null
  file_name: string | null; file_type: string | null; file_size: number | null; quiz_questions?: QuizQuestion[] | null
}
export type TrainingCounts = { assigned: number; not_started: number; in_progress: number; completed: number; overdue: number }
export type ProgramListItem = {
  id: string; title: string; description: string | null; status: ProgramStatus; for_new_joiners: boolean; is_mandatory?: boolean; due_days: number | null
  pass_mark_percent?: number; max_attempts?: number
  step_count: number; counts: TrainingCounts; updated_at: string
}
export type Program = ProgramListItem & { steps: TrainingStep[]; created_by: string | null; created_at: string }
export type TrainingAssignment = {
  id: string; program: { id: string; title: string; status: ProgramStatus }; employee: EmployeeListItem
  source: 'person' | 'department' | 'new_joiner'; assigned_at: string; assigned_by: string | null; due_date: string | null
  started_at: string | null; completed_at: string | null; completed_by: string | null; completed_by_hr: boolean; completion_note: string | null
  steps_done: number; steps_total: number; state: TrainingState; overdue: boolean; can_unassign: boolean; can_complete: boolean
  attempts_used?: number; attempts_allowed?: number; best_score?: number | null; quiz_passed?: boolean; quiz_locked?: boolean; extra_attempts?: number
  evidence_name?: string | null; refresher_reason?: string | null
}
export type TrainingStepProgress = TrainingStep & { done: boolean; done_at: string | null }
export type TrainingDetail = TrainingAssignment & {
  description: string | null; steps: TrainingStepProgress[]
  quiz_attempts?: { id: string; step_id: string; attempt_number: number; score_percent: number; passed: boolean; submitted_at: string }[]
  events?: { action: string; note: string | null; by: string | null; at: string }[]
  can_tick: boolean
}
export type TrainingRecommendation = {
  id: string; employee: EmployeeListItem; topic: string; reason: string
  status: 'pending' | 'assigned' | 'not_now'; manager_name: string | null
  decided_by: string | null; decided_at: string | null; decision_note: string | null; created_at: string
}

/* Dashboard (Phase 10) */
export type Count = { label: string; count: number }
export type MonthPeople = { month: string; headcount: number; joined: number; left: number }
export type MonthPay = { month: string; people: number; gross: string; deductions: string; net: string; employer_costs: string }
export type HrDashboard = {
  people: { active: number; left: number; joined_last_30_days: number; by_department: Count[]; by_type: Count[]; trend: MonthPeople[] } | null
  attendance: { date: string; expected: number; checked_in: number; not_checked_in: number; late: number; on_leave: number; remote: number } | null
  waiting: { leave: number | null; timesheets: number | null; attendance: number | null; onboarding: number | null; resignations: number | null }
  onboarding: OnboardingSummary | null
  exits: { requested: number; scheduled: number; leaving_in_30_days: number; completed_last_30_days: number } | null
  training: { open: number; overdue: number; completed_last_30_days: number } | null
  payroll: {
    last_finalized: MonthPay | null
    current: { month: string; status: 'not_started' | RunStatus; people: number; blocking: number; warnings: number }
    trend: MonthPay[]
  } | null
  failed_invites?: { id: string; employee_id: string; full_name: string }[] | null
  absconding_flags?: AbscondingFlag[] | null
  settlements_due?: SettlementDue[] | null
  document_requests?: DocumentRequest[] | null
}

/* ---------------- Team (Manager Role) ---------------- */

export type TeamMember = {
  id: string
  employee_code: string
  employee_id?: string
  full_name: string
  personal_email: string | null  // HR and the person themselves only (25 Nov 2026)
  work_email: string | null
  mobile: string | null
  date_of_joining: string | null
  department: Ref | null
  designation: Ref | null
  employment_type: string | null
  employment_status: string
  attendance_today: 'present' | 'late' | 'half_day' | 'absent' | 'on_leave' | 'not_checked_in' | 'remote' | null
  leave_today: string | null
}

export type UpcomingPerson = {
  id: string
  employee_code: string
  employee_id?: string
  full_name: string
  department: string | null
  designation: string | null
  date: string
}

export type TeamSummary = {
  team_count: number
  present_today: number
  on_leave_today: number
  pending_approvals: number
  upcoming_joiners: UpcomingPerson[]
  upcoming_leavers: UpcomingPerson[]
}

export type TeamCandidate = {
  id: string
  employee_code: string
  employee_id?: string
  full_name: string
  department: string | null
  designation: string | null
}

export type TeamApprovals = {
  leave: LeaveRequest[]
  timesheets: Timesheet[]
  attendance: AttendanceRequest[]
}
