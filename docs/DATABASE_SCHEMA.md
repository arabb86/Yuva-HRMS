# YUVA HRMS: database schema

Generated on 20 Nov 2026 straight from a freshly migrated database (PostgreSQL 16.16), so it matches the code exactly. Branch `main`, migration **0052** (latest).
Checked: the SQLAlchemy models and the migrations agree (`alembic check`: no differences).

**56 tables, 31 enum types.** Primary keys are UUIDs, except `audit_logs.id` (a running number, bigint) and `app_settings.key` (text). Every timestamp is stored with a time zone; date-only columns hold dates in India time. PAN and bank account numbers are stored encrypted, as text (`employees.pan_encrypted`, `employees.bank_account_encrypted`).

Key: **PK** primary key · **FK** foreign key (with what happens when the referenced row is deleted) · **UQ** unique · **NN** not null.

The Default column shows defaults set by the database itself. Most other starting values (statuses, counters, flags) are set by the application when a row is created, so they don't appear there.

Regenerate after any migration: `cd backend && PYTHONPATH=. python scripts/schema_doc.py > ../docs/DATABASE_SCHEMA.md`.

## Tables

- **Accounts and access:** [`users`](#users), [`roles`](#roles), [`permissions`](#permissions), [`role_permissions`](#role_permissions), [`user_roles`](#user_roles), [`refresh_tokens`](#refresh_tokens), [`password_reset_tokens`](#password_reset_tokens)
- **Organisation and employees:** [`departments`](#departments), [`designations`](#designations), [`locations`](#locations), [`employees`](#employees), [`emergency_contacts`](#emergency_contacts), [`employee_documents`](#employee_documents), [`document_types`](#document_types)
- **Offboarding:** [`exit_cases`](#exit_cases), [`exit_checklist_items`](#exit_checklist_items), [`exit_checklist_template`](#exit_checklist_template)
- **Attendance:** [`attendance_days`](#attendance_days), [`attendance_requests`](#attendance_requests), [`holidays`](#holidays), [`office_networks`](#office_networks), [`shift_days`](#shift_days), [`shifts`](#shifts)
- **Leave:** [`leave_ledger`](#leave_ledger), [`leave_requests`](#leave_requests), [`leave_types`](#leave_types)
- **Timesheets:** [`projects`](#projects), [`task_categories`](#task_categories), [`timesheet_entries`](#timesheet_entries), [`timesheets`](#timesheets)
- **Payroll:** [`employee_salaries`](#employee_salaries), [`payroll_adjustments`](#payroll_adjustments), [`payroll_lines`](#payroll_lines), [`payroll_reopen_requests`](#payroll_reopen_requests), [`payroll_run_events`](#payroll_run_events), [`payroll_runs`](#payroll_runs), [`payslips`](#payslips), [`salary_components`](#salary_components)
- **Training:** [`training_assignment_events`](#training_assignment_events), [`training_assignments`](#training_assignments), [`training_programs`](#training_programs), [`training_quiz_attempts`](#training_quiz_attempts), [`training_recommendations`](#training_recommendations), [`training_step_progress`](#training_step_progress), [`training_steps`](#training_steps)
- **Notifications:** [`notifications`](#notifications)
- **Settings, email and audit:** [`app_settings`](#app_settings), [`audit_logs`](#audit_logs), [`email_logs`](#email_logs)
- **Other:** [`document_requests`](#document_requests), [`letter_texts`](#letter_texts), [`monthly_timesheet_events`](#monthly_timesheet_events), [`monthly_timesheets`](#monthly_timesheets), [`offer_letter_drafts`](#offer_letter_drafts), [`reimbursement_claims`](#reimbursement_claims), [`reimbursement_receipts`](#reimbursement_receipts)

## Accounts and access

### users

A login. Exactly one per employee; the username is the Employee ID.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict · UQ |
| `username` | character varying(20) | yes |  | UQ |
| `password_hash` | text | yes |  |  |
| `must_change_password` | boolean | yes |  |  |
| `temp_password_expires_at` | timestamp with time zone |  |  |  |
| `is_active` | boolean | yes |  |  |
| `failed_login_count` | integer | yes |  |  |
| `locked_until` | timestamp with time zone |  |  |  |
| `last_login_at` | timestamp with time zone |  |  |  |
| `password_changed_at` | timestamp with time zone |  |  |  |
| `token_version` | integer | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### roles

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `code` | character varying(50) | yes |  | UQ |
| `name` | character varying(100) | yes |  |  |
| `description` | character varying(255) | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### permissions

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `code` | character varying(80) | yes |  | UQ |
| `description` | character varying(255) | yes |  |  |
| `id` | uuid | yes |  | **PK** |

### role_permissions

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `role_id` | uuid | yes |  | **PK** · FK → `roles(id)`, on delete cascade |
| `permission_id` | uuid | yes |  | **PK** · FK → `permissions(id)`, on delete cascade |

- Primary key `pk_role_permissions`: `PRIMARY KEY (role_id, permission_id)`

### user_roles

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `user_id` | uuid | yes |  | **PK** · FK → `users(id)`, on delete cascade |
| `role_id` | uuid | yes |  | **PK** · FK → `roles(id)`, on delete restrict |

- Primary key `pk_user_roles`: `PRIMARY KEY (user_id, role_id)`

### refresh_tokens

Opaque refresh tokens, stored only as SHA-256 hashes.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `user_id` | uuid | yes |  | FK → `users(id)`, on delete cascade |
| `family_id` | uuid | yes |  |  |
| `token_hash` | character varying(64) | yes |  | UQ |
| `created_at` | timestamp with time zone | yes |  |  |
| `expires_at` | timestamp with time zone | yes |  |  |
| `revoked_at` | timestamp with time zone |  |  |  |
| `replaced_by_id` | uuid |  |  |  |
| `ip` | character varying(64) |  |  |  |
| `user_agent` | character varying(300) |  |  |  |
| `id` | uuid | yes |  | **PK** |

- Index `ix_refresh_tokens_family_id`: `btree (family_id)`
- Index `ix_refresh_tokens_user_id`: `btree (user_id)`

### password_reset_tokens

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `user_id` | uuid | yes |  | FK → `users(id)`, on delete cascade |
| `token_hash` | character varying(64) | yes |  | UQ |
| `created_at` | timestamp with time zone | yes |  |  |
| `expires_at` | timestamp with time zone | yes |  |  |
| `used_at` | timestamp with time zone |  |  |  |
| `id` | uuid | yes |  | **PK** |

- Index `ix_password_reset_tokens_user_id`: `btree (user_id)`

## Organisation and employees

### departments

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `name` | character varying(120) | yes |  |  |
| `is_active` | boolean | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### designations

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `name` | character varying(120) | yes |  |  |
| `is_active` | boolean | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### locations

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `address` | character varying(300) |  |  |  |
| `name` | character varying(120) | yes |  |  |
| `is_active` | boolean | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### employees

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_code` | character varying(20) | yes |  | UQ |
| `full_name` | character varying(150) | yes |  |  |
| `personal_email` | character varying(254) | yes |  |  |
| `mobile` | character varying(20) |  |  |  |
| `date_of_joining` | date |  |  |  |
| `onboarding_status` | onboarding_status | yes |  | enum [`onboarding_status`](#enum-onboarding_status) |
| `employment_status` | employment_status | yes |  | enum [`employment_status`](#enum-employment_status) |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `work_email` | character varying(254) |  |  |  |
| `date_of_birth` | date |  |  |  |
| `gender` | gender |  |  | enum [`gender`](#enum-gender) |
| `address_line1` | character varying(200) |  |  |  |
| `address_line2` | character varying(200) |  |  |  |
| `city` | character varying(100) |  |  |  |
| `state` | character varying(100) |  |  |  |
| `postal_code` | character varying(12) |  |  |  |
| `country` | character varying(80) |  |  |  |
| `pan_encrypted` | text |  |  |  |
| `employment_type` | employment_type |  |  | enum [`employment_type`](#enum-employment_type) |
| `department_id` | uuid |  |  | FK → `departments(id)`, on delete restrict |
| `designation_id` | uuid |  |  | FK → `designations(id)`, on delete restrict |
| `location_id` | uuid |  |  | FK → `locations(id)`, on delete restrict |
| `bank_account_encrypted` | text |  |  |  |
| `bank_ifsc` | character varying(11) |  |  |  |
| `bank_name` | character varying(120) |  |  |  |
| `onboarding_note` | text |  |  |  |
| `onboarding_submitted_at` | timestamp with time zone |  |  |  |
| `onboarding_completed_at` | timestamp with time zone |  |  |  |
| `onboarding_flagged_at` | timestamp with time zone |  |  |  |
| `onboarding_reminder_sent_at` | timestamp with time zone |  |  |  |
| `date_of_exit` | date |  |  |  |
| `shift_id` | uuid |  |  | FK → `shifts(id)`, on delete restrict |
| `offer_letter_id` | uuid |  |  | FK → `employee_documents(id)`, on delete set null |
| `signed_offer_id` | uuid |  |  | FK → `employee_documents(id)`, on delete set null |
| `offer_released_at` | timestamp with time zone |  |  |  |
| `offer_signed_at` | timestamp with time zone |  |  |  |
| `reporting_manager_id` | uuid |  |  | FK → `employees(id)`, on delete set null |
| `onboarding_cancelled_at` | timestamp with time zone |  |  |  |
| `onboarding_cancel_reason` | text |  |  |  |
| `probation_end_date` | date |  |  |  |
| `probation_reminder_sent_at` | timestamp with time zone |  |  |  |
| `is_fresher` | boolean | yes | `false` |  |
| `experience_years` | integer |  |  |  |
| `experience_months` | integer |  |  |  |
| `address_differs_from_aadhaar` | boolean | yes | `false` |  |
| `onboarding_docs_warned_at` | timestamp with time zone |  |  |  |
| `onboarding_docs_purged_at` | timestamp with time zone |  |  |  |
| `previous_employee_id` | uuid |  |  | FK → `employees(id)`, on delete set null |
| `not_paid_through_payroll` | boolean | yes | `false` |  |

- Check `ck_employees_ck_employees_not_own_manager`: `CHECK (((reporting_manager_id IS NULL) OR (reporting_manager_id <> id)))`
- Check `ck_employees_employee_code_upper`: `CHECK (((employee_code)::text = upper((employee_code)::text)))`
- Index `ix_employees_department_id`: `btree (department_id)`
- Index `ix_employees_designation_id`: `btree (designation_id)`
- Index `ix_employees_location_id`: `btree (location_id)`
- Index `ix_employees_reporting_manager_id`: `btree (reporting_manager_id)`
- Index `ix_employees_shift_id`: `btree (shift_id)`

### emergency_contacts

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete cascade |
| `position` | integer | yes |  |  |
| `name` | character varying(150) | yes |  |  |
| `relationship` | character varying(60) | yes |  |  |
| `phone` | character varying(20) | yes |  |  |
| `id` | uuid | yes |  | **PK** |

- Index `ix_emergency_contacts_employee_id`: `btree (employee_id)`

### employee_documents

A file attached to an employee. The bytes live in file storage, never in the database.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete cascade |
| `category` | document_category | yes |  | enum [`document_category`](#enum-document_category) |
| `title` | character varying(150) | yes |  |  |
| `original_filename` | character varying(255) | yes |  |  |
| `content_type` | character varying(100) | yes |  |  |
| `size_bytes` | bigint | yes |  |  |
| `storage_key` | character varying(300) | yes |  | UQ |
| `uploaded_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `uploaded_at` | timestamp with time zone | yes | `now()` |  |
| `deleted_at` | timestamp with time zone |  |  |  |
| `id` | uuid | yes |  | **PK** |
| `document_type_id` | uuid |  |  | FK → `document_types(id)`, on delete restrict |
| `review_status` | review_status |  |  | enum [`review_status`](#enum-review_status) |
| `review_note` | character varying(500) |  |  |  |
| `reviewed_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `reviewed_at` | timestamp with time zone |  |  |  |

- Index `ix_employee_documents_document_type_id`: `btree (document_type_id)`
- Index `ix_employee_documents_employee_id`: `btree (employee_id)`

### document_types

A kind of document collected at onboarding (e.g. PAN card). HR decides which are mandatory.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `name` | character varying(120) | yes |  |  |
| `description` | character varying(300) |  |  |  |
| `category` | document_category | yes |  | enum [`document_category`](#enum-document_category) |
| `is_mandatory` | boolean | yes |  |  |
| `is_active` | boolean | yes |  |  |
| `position` | integer | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `experienced_only` | boolean | yes | `false` |  |
| `mandatory_when_address_differs` | boolean | yes | `false` |  |

## Offboarding

### exit_cases

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `exit_type` | exit_type | yes |  | enum [`exit_type`](#enum-exit_type) |
| `status` | exit_status | yes |  | enum [`exit_status`](#enum-exit_status) |
| `requested_last_day` | date |  |  |  |
| `last_working_day` | date |  |  |  |
| `notice_given_on` | date |  |  |  |
| `reason` | text |  |  |  |
| `initiated_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `accepted_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `accepted_at` | timestamp with time zone |  |  |  |
| `completed_at` | timestamp with time zone |  |  |  |
| `cancelled_at` | timestamp with time zone |  |  |  |
| `cancel_reason` | character varying(500) |  |  |  |
| `settlement_status` | character varying(30) | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `letter_doc_id` | uuid |  |  | FK → `employee_documents(id)`, on delete set null |
| `letter_released_at` | timestamp with time zone |  |  |  |
| `letter_released_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `letter_emailed_at` | timestamp with time zone |  |  |  |
| `buyout_status` | character varying(20) | yes | `'none'::character varying` |  |
| `buyout_decided_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `buyout_decided_at` | timestamp with time zone |  |  |  |
| `withdraw_request_status` | character varying(20) | yes | `'none'::character varying` |  |
| `withdraw_request_reason` | character varying(500) |  |  |  |
| `withdraw_requested_at` | timestamp with time zone |  |  |  |
| `withdraw_decided_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `withdraw_decided_at` | timestamp with time zone |  |  |  |
| `withdraw_decline_reason` | character varying(500) |  |  |  |
| `relieving_letter_doc_id` | uuid |  |  | FK → `employee_documents(id)`, on delete set null |
| `relieving_letter_released_at` | timestamp with time zone |  |  |  |
| `relieving_letter_released_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `relieving_letter_emailed_at` | timestamp with time zone |  |  |  |
| `experience_letter_doc_id` | uuid |  |  | FK → `employee_documents(id)`, on delete set null |
| `experience_letter_released_at` | timestamp with time zone |  |  |  |
| `experience_letter_released_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `experience_letter_emailed_at` | timestamp with time zone |  |  |  |

- Index `ix_exit_cases_employee_id`: `btree (employee_id)`
- Index `uq_exit_cases_one_open`: `btree (employee_id) WHERE (status = ANY (ARRAY['requested'::exit_status, 'scheduled'::exit_status]))`

### exit_checklist_items

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `exit_case_id` | uuid | yes |  | FK → `exit_cases(id)`, on delete cascade |
| `title` | character varying(150) | yes |  |  |
| `description` | character varying(300) |  |  |  |
| `position` | integer | yes |  |  |
| `done_at` | timestamp with time zone |  |  |  |
| `done_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `note` | character varying(500) |  |  |  |
| `id` | uuid | yes |  | **PK** |
| `owner_role` | character varying(20) | yes | `'hr'::character varying` |  |
| `file_required_label` | character varying(100) |  |  |  |
| `file_storage_key` | character varying(300) |  |  |  |
| `file_name` | character varying(255) |  |  |  |
| `file_content_type` | character varying(100) |  |  |  |
| `system_key` | character varying(30) |  |  |  |

- Index `ix_exit_checklist_items_exit_case_id`: `btree (exit_case_id)`

### exit_checklist_template

The standard list of tasks copied onto every new exit. HR edits it.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `title` | character varying(150) | yes |  |  |
| `description` | character varying(300) |  |  |  |
| `position` | integer | yes |  |  |
| `is_active` | boolean | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `owner_role` | character varying(20) | yes | `'hr'::character varying` |  |
| `file_required_label` | character varying(100) |  |  |  |
| `system_key` | character varying(30) |  |  |  |

## Attendance

### attendance_days

One person's check-in and check-out for one date, with the shift as it was that day.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `work_date` | date | yes |  |  |
| `check_in_at` | timestamp with time zone |  |  |  |
| `check_out_at` | timestamp with time zone |  |  |  |
| `check_in_ip` | character varying(45) |  |  |  |
| `check_out_ip` | character varying(45) |  |  |  |
| `check_in_network` | character varying(100) |  |  |  |
| `check_out_network` | character varying(100) |  |  |  |
| `mode` | attendance_mode | yes |  | enum [`attendance_mode`](#enum-attendance_mode) |
| `shift_name` | character varying(80) |  |  |  |
| `shift_start` | time without time zone |  |  |  |
| `shift_end` | time without time zone |  |  |  |
| `full_day_minutes` | integer |  |  |  |
| `half_day_minutes` | integer |  |  |  |
| `grace_minutes` | integer |  |  |  |
| `early_leave_minutes` | integer |  |  |  |
| `is_corrected` | boolean | yes |  |  |
| `note` | character varying(500) |  |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

- Unique `uq_attendance_days_employee_date`: `UNIQUE (employee_id, work_date)`
- Index `ix_attendance_days_employee_id`: `btree (employee_id)`
- Index `ix_attendance_days_work_date`: `btree (work_date)`

### attendance_requests

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `kind` | attendance_request_kind | yes |  | enum [`attendance_request_kind`](#enum-attendance_request_kind) |
| `start_date` | date | yes |  |  |
| `end_date` | date | yes |  |  |
| `check_in_time` | time without time zone |  |  |  |
| `check_out_time` | time without time zone |  |  |  |
| `reason` | text | yes |  |  |
| `status` | attendance_request_status | yes |  | enum [`attendance_request_status`](#enum-attendance_request_status) |
| `reviewer_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `reviewed_at` | timestamp with time zone |  |  |  |
| `review_note` | character varying(500) |  |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `manager_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `manager_action_at` | timestamp with time zone |  |  |  |
| `manager_note` | character varying(500) |  |  |  |
| `document_key` | character varying(255) |  |  |  |
| `document_name` | character varying(255) |  |  |  |
| `document_type` | character varying(80) |  |  |  |
| `document_size` | integer |  |  |  |
| `approver_mode` | character varying(20) | yes | `'either'::character varying` |  |

- Check `ck_attendance_requests_dates_in_order`: `CHECK ((end_date >= start_date))`
- Index `ix_attendance_requests_employee_id`: `btree (employee_id)`
- Index `ix_attendance_requests_manager_id`: `btree (manager_id)`
- Index `ix_attendance_requests_status_created`: `btree (status, created_at)`

### holidays

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `date` | date | yes |  | UQ |
| `name` | character varying(120) | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### office_networks

A public IP address or range that counts as "in the office".

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `name` | character varying(100) | yes |  |  |
| `cidr` | character varying(50) | yes |  | UQ |
| `is_active` | boolean | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### shift_days

Working hours for one weekday of a shift. A weekday with no row is a weekly off.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `shift_id` | uuid | yes |  | FK → `shifts(id)`, on delete cascade |
| `weekday` | integer | yes |  |  |
| `start_time` | time without time zone | yes |  |  |
| `end_time` | time without time zone | yes |  |  |
| `full_day_minutes` | integer | yes |  |  |
| `half_day_minutes` | integer | yes |  |  |
| `id` | uuid | yes |  | **PK** |

- Check `ck_shift_days_ends_after_start`: `CHECK ((end_time > start_time))`
- Check `ck_shift_days_thresholds`: `CHECK (((half_day_minutes > 0) AND (half_day_minutes <= full_day_minutes)))`
- Check `ck_shift_days_weekday_range`: `CHECK (((weekday >= 0) AND (weekday <= 6)))`
- Unique `uq_shift_days_weekday`: `UNIQUE (shift_id, weekday)`
- Index `ix_shift_days_shift_id`: `btree (shift_id)`

### shifts

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `name` | character varying(80) | yes |  |  |
| `is_default` | boolean | yes |  |  |
| `is_active` | boolean | yes |  |  |
| `grace_minutes` | integer | yes |  |  |
| `early_leave_minutes` | integer | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

- Check `ck_shifts_early_range`: `CHECK (((early_leave_minutes >= 0) AND (early_leave_minutes <= 240)))`
- Check `ck_shifts_grace_range`: `CHECK (((grace_minutes >= 0) AND (grace_minutes <= 240)))`
- Index `uq_shifts_one_default`: `btree (is_default) WHERE is_default`

## Leave

### leave_ledger

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `leave_type_id` | uuid | yes |  | FK → `leave_types(id)`, on delete restrict |
| `leave_year` | integer | yes |  |  |
| `kind` | leave_ledger_kind | yes |  | enum [`leave_ledger_kind`](#enum-leave_ledger_kind) |
| `days` | numeric(6,2) | yes |  |  |
| `period` | character varying(20) |  |  |  |
| `leave_request_id` | uuid |  |  | FK → `leave_requests(id)`, on delete restrict |
| `note` | character varying(300) |  |  |  |
| `created_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `id` | uuid | yes |  | **PK** |

- Index `ix_leave_ledger_balance`: `btree (employee_id, leave_type_id, leave_year)`
- Index `uq_leave_ledger_period`: `btree (employee_id, leave_type_id, period) WHERE (period IS NOT NULL)`

### leave_requests

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `leave_type_id` | uuid | yes |  | FK → `leave_types(id)`, on delete restrict |
| `leave_year` | integer | yes |  |  |
| `start_date` | date | yes |  |  |
| `end_date` | date | yes |  |  |
| `half_day` | leave_half_day |  |  | enum [`leave_half_day`](#enum-leave_half_day) |
| `days` | numeric(6,2) | yes |  |  |
| `reason` | text | yes |  |  |
| `status` | leave_status | yes |  | enum [`leave_status`](#enum-leave_status) |
| `reviewed_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `reviewed_at` | timestamp with time zone |  |  |  |
| `review_note` | character varying(500) |  |  |  |
| `cancelled_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `cancelled_at` | timestamp with time zone |  |  |  |
| `cancel_note` | character varying(500) |  |  |  |
| `original_end_date` | date |  |  |  |
| `document_key` | character varying(300) |  |  |  |
| `document_name` | character varying(255) |  |  |  |
| `document_type` | character varying(100) |  |  |  |
| `document_size` | bigint |  |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `manager_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `manager_action_at` | timestamp with time zone |  |  |  |
| `manager_note` | character varying(500) |  |  |  |
| `worked_dates` | date[] | yes | `'{}'::date[]` |  |
| `exception_reason` | character varying(120) |  |  |  |
| `unpaid_days` | numeric(6,2) | yes | `'0'::numeric` |  |

- Check `ck_leave_requests_dates_in_order`: `CHECK ((end_date >= start_date))`
- Check `ck_leave_requests_half_day_single_date`: `CHECK (((half_day IS NULL) OR (start_date = end_date)))`
- Index `ix_leave_requests_employee_dates`: `btree (employee_id, start_date, end_date)`
- Index `ix_leave_requests_manager_id`: `btree (manager_id)`
- Index `ix_leave_requests_status`: `btree (status, created_at)`

### leave_types

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `name` | character varying(80) | yes |  |  |
| `code` | character varying(10) | yes |  |  |
| `color` | character varying(7) | yes |  |  |
| `description` | character varying(300) |  |  |  |
| `is_paid` | boolean | yes |  |  |
| `credit_method` | leave_credit_method | yes |  | enum [`leave_credit_method`](#enum-leave_credit_method) |
| `annual_days` | numeric(6,2) |  |  |  |
| `prorate_on_joining` | boolean | yes |  |  |
| `carry_forward` | leave_carry_forward | yes |  | enum [`leave_carry_forward`](#enum-leave_carry_forward) |
| `carry_forward_cap` | numeric(6,2) |  |  |  |
| `allow_half_day` | boolean | yes |  |  |
| `count_non_working_days` | boolean | yes |  |  |
| `allow_negative` | boolean | yes |  |  |
| `backdate_days` | integer | yes |  |  |
| `document_after_days` | numeric(6,2) |  |  |  |
| `employment_types` | character varying(20)[] |  |  |  |
| `is_active` | boolean | yes |  |  |
| `position` | integer | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `next_credit_method` | leave_credit_method |  |  | enum [`leave_credit_method`](#enum-leave_credit_method) |
| `next_credit_from_year` | integer |  |  |  |
| `min_notice_days` | integer | yes | `0` |  |

- Check `ck_leave_types_annual_days_positive`: `CHECK (((annual_days IS NULL) OR (annual_days >= (0)::numeric)))`
- Check `ck_leave_types_backdate_range`: `CHECK (((backdate_days >= 0) AND (backdate_days <= 365)))`
- Check `ck_leave_types_cap_positive`: `CHECK (((carry_forward_cap IS NULL) OR (carry_forward_cap >= (0)::numeric)))`
- Check `ck_leave_types_ck_leave_types_min_notice_range`: `CHECK (((min_notice_days >= 0) AND (min_notice_days <= 365)))`

## Timesheets

### projects

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `name` | character varying(120) | yes |  |  |
| `client` | character varying(120) |  |  |  |
| `description` | character varying(300) |  |  |  |
| `is_active` | boolean | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### task_categories

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `name` | character varying(80) | yes |  |  |
| `is_active` | boolean | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### timesheet_entries

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `timesheet_id` | uuid | yes |  | FK → `timesheets(id)`, on delete cascade |
| `position` | integer | yes |  |  |
| `project_id` | uuid |  |  | FK → `projects(id)`, on delete restrict |
| `category_id` | uuid | yes |  | FK → `task_categories(id)`, on delete restrict |
| `minutes` | integer | yes |  |  |
| `description` | text | yes |  |  |
| `id` | uuid | yes |  | **PK** |

- Check `ck_timesheet_entries_minutes_range`: `CHECK (((minutes > 0) AND (minutes <= 1440)))`
- Index `ix_timesheet_entries_category_id`: `btree (category_id)`
- Index `ix_timesheet_entries_project_id`: `btree (project_id)`
- Index `ix_timesheet_entries_timesheet_id`: `btree (timesheet_id)`

### timesheets

One person's timesheet for one day.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `work_date` | date | yes |  |  |
| `status` | timesheet_status | yes |  | enum [`timesheet_status`](#enum-timesheet_status) |
| `total_minutes` | integer | yes |  |  |
| `submitted_at` | timestamp with time zone |  |  |  |
| `times_submitted` | integer | yes |  |  |
| `reviewed_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `reviewed_at` | timestamp with time zone |  |  |  |
| `review_note` | character varying(500) |  |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `manager_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `manager_action_at` | timestamp with time zone |  |  |  |
| `manager_note` | character varying(500) |  |  |  |

- Unique `uq_timesheets_employee_date`: `UNIQUE (employee_id, work_date)`
- Index `ix_timesheets_manager_id`: `btree (manager_id)`
- Index `ix_timesheets_status_date`: `btree (status, work_date)`

## Payroll

### employee_salaries

A salary from a date. A revision is a new row; the old ones are the history.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `effective_from` | date | yes |  |  |
| `annual_ctc` | numeric(14,2) | yes |  |  |
| `overrides` | jsonb | yes |  |  |
| `note` | character varying(300) |  |  |  |
| `created_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `id` | uuid | yes |  | **PK** |
| `approval_status` | salary_approval_status | yes | `'waiting'::salary_approval_status` | enum [`salary_approval_status`](#enum-salary_approval_status) |
| `reviewed_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `reviewed_at` | timestamp with time zone |  |  |  |
| `review_note` | character varying(500) |  |  |  |

- Check `ck_employee_salaries_ctc_positive`: `CHECK ((annual_ctc > (0)::numeric))`
- Unique `uq_employee_salaries_date`: `UNIQUE (employee_id, effective_from)`
- Index `ix_employee_salaries_employee_id`: `btree (employee_id)`

### payroll_adjustments

Late attendance/leave correction for a locked month, settled in the next open run or by hand.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete cascade |
| `source_month` | date | yes |  |  |
| `days` | numeric(5,2) | yes |  |  |
| `amount` | numeric(12,2) | yes |  |  |
| `cause_type` | character varying(40) | yes |  |  |
| `cause_id` | uuid |  |  |  |
| `reason` | character varying(300) | yes |  |  |
| `settled_run_id` | uuid |  |  | FK → `payroll_runs(id)`, on delete set null |
| `settled_at` | timestamp with time zone |  |  |  |
| `settled_by_hand` | boolean | yes | `false` |  |
| `settled_by_hand_at` | timestamp with time zone |  |  |  |
| `settled_by_hand_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `settled_by_hand_note` | character varying(300) |  |  |  |

- Index `ix_payroll_adjustments_employee_id`: `btree (employee_id)`
- Index `ix_payroll_adjustments_settled_run_id`: `btree (settled_run_id)`

### payroll_lines

One employee's pay for one run, with the whole breakdown.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `run_id` | uuid | yes |  | FK → `payroll_runs(id)`, on delete cascade |
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `salary_id` | uuid |  |  | FK → `employee_salaries(id)`, on delete restrict |
| `on_hold` | boolean | yes |  |  |
| `manual` | jsonb | yes |  |  |
| `extra_unpaid_days` | numeric(5,2) | yes |  |  |
| `note` | character varying(300) |  |  |  |
| `annual_ctc` | numeric(14,2) | yes |  |  |
| `monthly_ctc` | numeric(14,2) | yes |  |  |
| `period_days` | numeric(5,2) | yes |  |  |
| `employed_days` | numeric(5,2) | yes |  |  |
| `leave_unpaid_days` | numeric(5,2) | yes |  |  |
| `paid_days` | numeric(5,2) | yes |  |  |
| `gross` | numeric(14,2) | yes |  |  |
| `employer_costs` | numeric(14,2) | yes |  |  |
| `deductions` | numeric(14,2) | yes |  |  |
| `net` | numeric(14,2) | yes |  |  |
| `breakdown` | jsonb | yes |  |  |
| `exceptions` | jsonb | yes |  |  |
| `employee_snapshot` | jsonb | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `late_count` | integer | yes | `0` |  |
| `late_penalty_days` | numeric(5,2) | yes | `'0'::numeric` |  |
| `auto_unpaid_days` | numeric(5,2) | yes | `'0'::numeric` |  |
| `auto_unpaid_removed_days` | numeric(5,2) | yes | `'0'::numeric` |  |
| `auto_unpaid_remove_reason` | character varying(300) |  |  |  |
| `auto_unpaid_removed_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |

- Unique `uq_payroll_lines_employee`: `UNIQUE (run_id, employee_id)`
- Index `ix_payroll_lines_employee_id`: `btree (employee_id)`
- Index `ix_payroll_lines_run_id`: `btree (run_id)`

### payroll_reopen_requests

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `run_id` | uuid | yes |  | FK → `payroll_runs(id)`, on delete cascade |
| `version_before` | integer | yes |  |  |
| `reason` | character varying(500) | yes |  |  |
| `requested_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `requested_at` | timestamp with time zone | yes |  |  |
| `status` | payroll_reopen_status | yes | `'pending'::payroll_reopen_status` | enum [`payroll_reopen_status`](#enum-payroll_reopen_status) |
| `decided_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `decided_at` | timestamp with time zone |  |  |  |
| `decision_note` | character varying(500) |  |  |  |
| `changed_employees` | jsonb |  |  |  |

- Index `ix_payroll_reopen_requests_run_id`: `btree (run_id)`

### payroll_run_events

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `run_id` | uuid | yes |  | FK → `payroll_runs(id)`, on delete cascade |
| `action` | character varying(40) | yes |  |  |
| `note` | text |  |  |  |
| `actor_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `id` | uuid | yes |  | **PK** |

- Index `ix_payroll_run_events_run_id`: `btree (run_id)`

### payroll_runs

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `month` | date | yes |  | UQ |
| `status` | payroll_run_status | yes |  | enum [`payroll_run_status`](#enum-payroll_run_status) |
| `version` | integer | yes |  |  |
| `created_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `finalized_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `finalized_at` | timestamp with time zone |  |  |  |
| `calculated_at` | timestamp with time zone |  |  |  |
| `settings` | jsonb | yes |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `submitted_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `submitted_at` | timestamp with time zone |  |  |  |
| `verified_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `verified_at` | timestamp with time zone |  |  |  |
| `approved_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `approved_at` | timestamp with time zone |  |  |  |
| `paid_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `paid_at` | timestamp with time zone |  |  |  |
| `transfer_date` | date |  |  |  |
| `bank_reference` | character varying(100) |  |  |  |

### payslips

What was released to the employee when a run was finalised. A correction adds a new version.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `run_id` | uuid | yes |  | FK → `payroll_runs(id)`, on delete restrict |
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `month` | date | yes |  |  |
| `version` | integer | yes |  |  |
| `data` | jsonb | yes |  |  |
| `released_at` | timestamp with time zone | yes | `now()` |  |
| `id` | uuid | yes |  | **PK** |

- Unique `uq_payslips_version`: `UNIQUE (run_id, employee_id, version)`
- Index `ix_payslips_employee_id`: `btree (employee_id)`
- Index `ix_payslips_run_id`: `btree (run_id)`

### salary_components

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `name` | character varying(80) | yes |  |  |
| `code` | character varying(20) | yes |  |  |
| `kind` | salary_component_kind | yes |  | enum [`salary_component_kind`](#enum-salary_component_kind) |
| `method` | salary_component_method | yes |  | enum [`salary_component_method`](#enum-salary_component_method) |
| `value` | numeric(14,4) |  |  |  |
| `base_code` | character varying(20) |  |  |  |
| `base_cap` | numeric(14,2) |  |  |  |
| `gross_limit` | numeric(14,2) |  |  |  |
| `slabs` | jsonb |  |  |  |
| `prorate` | boolean | yes |  |  |
| `applies_by_default` | boolean | yes |  |  |
| `is_active` | boolean | yes |  |  |
| `position` | integer | yes |  |  |
| `description` | character varying(300) |  |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

## Training

### training_assignment_events

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `assignment_id` | uuid | yes |  | FK → `training_assignments(id)`, on delete cascade |
| `action` | character varying(40) | yes |  |  |
| `note` | character varying(500) |  |  |  |
| `actor_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `created_at` | timestamp with time zone | yes | `now()` |  |

- Index `ix_training_assignment_events_assignment_id`: `btree (assignment_id)`

### training_assignments

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `program_id` | uuid | yes |  | FK → `training_programs(id)`, on delete restrict |
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `source` | training_assign_source | yes |  | enum [`training_assign_source`](#enum-training_assign_source) |
| `assigned_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `assigned_at` | timestamp with time zone | yes | `now()` |  |
| `due_date` | date |  |  |  |
| `started_at` | timestamp with time zone |  |  |  |
| `completed_at` | timestamp with time zone |  |  |  |
| `completed_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `completion_note` | character varying(500) |  |  |  |
| `id` | uuid | yes |  | **PK** |
| `extra_attempts` | integer | yes | `0` |  |
| `overdue_reminded_at` | timestamp with time zone |  |  |  |
| `overdue_escalated_at` | timestamp with time zone |  |  |  |
| `evidence_key` | character varying(300) |  |  |  |
| `evidence_name` | character varying(255) |  |  |  |
| `evidence_type` | character varying(120) |  |  |  |
| `evidence_size` | bigint |  |  |  |
| `refresher_reason` | character varying(500) |  |  |  |

- Index `ix_training_assignments_employee_id`: `btree (employee_id)`
- Index `ix_training_assignments_program_id`: `btree (program_id)`

### training_programs

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `title` | character varying(150) | yes |  |  |
| `description` | text |  |  |  |
| `status` | training_program_status | yes |  | enum [`training_program_status`](#enum-training_program_status) |
| `for_new_joiners` | boolean | yes |  |  |
| `due_days` | integer |  |  |  |
| `created_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `is_mandatory` | boolean | yes | `false` |  |
| `pass_mark_percent` | integer | yes | `80` |  |
| `max_attempts` | integer | yes | `3` |  |

### training_quiz_attempts

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `assignment_id` | uuid | yes |  | FK → `training_assignments(id)`, on delete cascade |
| `step_id` | uuid | yes |  | FK → `training_steps(id)`, on delete cascade |
| `attempt_number` | integer | yes |  |  |
| `score_percent` | integer | yes |  |  |
| `passed` | boolean | yes |  |  |
| `submitted_at` | timestamp with time zone | yes | `now()` |  |

- Index `ix_training_quiz_attempts_assignment_id`: `btree (assignment_id)`

### training_recommendations

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `manager_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete cascade |
| `topic` | character varying(200) | yes |  |  |
| `reason` | character varying(500) | yes |  |  |
| `status` | training_recommendation_status | yes | `'pending'::training_recommendation_status` | enum [`training_recommendation_status`](#enum-training_recommendation_status) |
| `decided_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `decided_at` | timestamp with time zone |  |  |  |
| `decision_note` | character varying(500) |  |  |  |

- Index `ix_training_recommendations_employee_id`: `btree (employee_id)`

### training_step_progress

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `assignment_id` | uuid | yes |  | FK → `training_assignments(id)`, on delete cascade |
| `step_id` | uuid | yes |  | FK → `training_steps(id)`, on delete cascade |
| `done_at` | timestamp with time zone | yes | `now()` |  |
| `id` | uuid | yes |  | **PK** |

- Unique `uq_training_step_progress`: `UNIQUE (assignment_id, step_id)`
- Index `ix_training_step_progress_assignment_id`: `btree (assignment_id)`
- Index `ix_training_step_progress_step_id`: `btree (step_id)`

### training_steps

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `program_id` | uuid | yes |  | FK → `training_programs(id)`, on delete cascade |
| `position` | integer | yes |  |  |
| `kind` | training_step_kind | yes |  | enum [`training_step_kind`](#enum-training_step_kind) |
| `title` | character varying(150) | yes |  |  |
| `body` | text |  |  |  |
| `url` | character varying(1000) |  |  |  |
| `file_key` | character varying(300) |  |  |  |
| `file_name` | character varying(255) |  |  |  |
| `file_type` | character varying(120) |  |  |  |
| `file_size` | bigint |  |  |  |
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `quiz_questions` | jsonb |  |  |  |

- Index `ix_training_steps_program_id`: `btree (program_id)`

## Notifications

### notifications

In-app notification for a signed-in user; unread when read_at is null.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `user_id` | uuid | yes |  | FK → `users(id)`, on delete cascade |
| `kind` | character varying(40) | yes |  |  |
| `area` | character varying(20) | yes |  |  |
| `text` | character varying(300) | yes |  |  |
| `link` | character varying(300) |  |  |  |
| `entity_type` | character varying(50) |  |  |  |
| `entity_id` | character varying(64) |  |  |  |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `read_at` | timestamp with time zone |  |  |  |

- Index `ix_notifications_user_read_created`: `btree (user_id, read_at, created_at DESC)`

## Settings, email and audit

### app_settings

Settings HR can change while the system runs (e.g. when the onboarding reminder goes out).

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `key` | character varying(80) | yes |  | **PK** |
| `value` | jsonb | yes |  |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `updated_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |

### audit_logs

Append-only record of security events and important data changes.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | bigint | yes |  | **PK** |
| `occurred_at` | timestamp with time zone | yes | `now()` |  |
| `actor_user_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `action` | character varying(80) | yes |  |  |
| `entity_type` | character varying(50) |  |  |  |
| `entity_id` | character varying(64) |  |  |  |
| `ip` | character varying(64) |  |  |  |
| `user_agent` | character varying(300) |  |  |  |
| `details` | jsonb | yes |  |  |

- Index `ix_audit_logs_action`: `btree (action)`
- Index `ix_audit_logs_actor_user_id`: `btree (actor_user_id)`
- Index `ix_audit_logs_occurred_at`: `btree (occurred_at)`

### email_logs

Every email the system tries to send. The body is never stored.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `to_address` | character varying(254) | yes |  |  |
| `template` | character varying(50) | yes |  |  |
| `subject` | character varying(200) | yes |  |  |
| `status` | character varying(20) | yes |  |  |
| `attempts` | integer | yes |  |  |
| `last_error` | text |  |  |  |
| `sent_at` | timestamp with time zone |  |  |  |
| `related_user_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `id` | uuid | yes |  | **PK** |

- Index `ix_email_logs_related_user_id`: `btree (related_user_id)`

## Other

### document_requests

HR asks a current employee for a document: after deleting one, or for one never uploaded (15 Dec 2026).

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete cascade |
| `document_type_id` | uuid |  |  | FK → `document_types(id)`, on delete restrict |
| `category` | document_category | yes |  | enum [`document_category`](#enum-document_category) |
| `title` | character varying(150) | yes |  |  |
| `reason` | character varying(500) | yes |  |  |
| `status` | document_request_status | yes |  | enum [`document_request_status`](#enum-document_request_status) |
| `document_id` | uuid |  |  | FK → `employee_documents(id)`, on delete set null |
| `requested_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `uploaded_at` | timestamp with time zone |  |  |  |
| `closed_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `closed_at` | timestamp with time zone |  |  |  |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

- Index `ix_document_requests_employee_id`: `btree (employee_id)`
- Index `uq_document_requests_one_open`: `btree (employee_id, lower((title)::text)) WHERE (status = ANY (ARRAY['open'::document_request_status, 'uploaded'::document_request_status]))`

### letter_texts

A saved starting text for letters HR writes (3 Dec 2026). HR picks one to start from and can change anything.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `name` | character varying(120) | yes |  | UQ |
| `content` | jsonb | yes |  |  |
| `created_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `created_at` | timestamp with time zone | yes | `now()` |  |

### monthly_timesheet_events

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `monthly_timesheet_id` | uuid | yes |  | FK → `monthly_timesheets(id)`, on delete cascade |
| `action` | character varying(40) | yes |  |  |
| `actor_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `note` | character varying(500) |  |  |  |
| `created_at` | timestamp with time zone | yes | `now()` |  |

- Index `ix_monthly_timesheet_events_monthly_timesheet_id`: `btree (monthly_timesheet_id)`

### monthly_timesheets

One person's monthly timesheet from Jan 2027 onwards.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete restrict |
| `month` | date | yes |  |  |
| `status` | monthly_timesheet_status | yes | `'draft'::monthly_timesheet_status` | enum [`monthly_timesheet_status`](#enum-monthly_timesheet_status) |
| `submitted_at` | timestamp with time zone |  |  |  |
| `submitted_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `due_date` | date |  |  |  |
| `manager_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `manager_action_at` | timestamp with time zone |  |  |  |
| `manager_note` | character varying(500) |  |  |  |
| `reviewed_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `reviewed_at` | timestamp with time zone |  |  |  |
| `review_note` | character varying(500) |  |  |  |
| `reopened_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `reopened_at` | timestamp with time zone |  |  |  |
| `reopen_reason` | character varying(500) |  |  |  |
| `day_rows_snapshot` | jsonb |  |  |  |
| `deadline_reminded_at` | timestamp with time zone |  |  |  |

- Unique `uq_monthly_timesheets_employee_month`: `UNIQUE (employee_id, month)`
- Index `ix_monthly_timesheets_status_month`: `btree (status, month)`

### offer_letter_drafts

The offer letter HR is writing for one new hire; saved as HR works so they can leave and come back.

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete cascade · UQ |
| `content` | jsonb | yes |  |  |
| `based_on_id` | uuid |  |  | FK → `letter_texts(id)`, on delete set null |
| `updated_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `updated_at` | timestamp with time zone | yes | `now()` |  |

### reimbursement_claims

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `updated_at` | timestamp with time zone | yes | `now()` |  |
| `employee_id` | uuid | yes |  | FK → `employees(id)`, on delete cascade |
| `claim_type` | reimbursement_type | yes |  | enum [`reimbursement_type`](#enum-reimbursement_type) |
| `expense_date` | date | yes |  |  |
| `amount` | numeric(12,2) | yes |  |  |
| `business_purpose` | character varying(500) | yes |  |  |
| `project_client` | character varying(200) | yes |  |  |
| `pre_approved_by` | character varying(120) |  |  |  |
| `pre_approved_on` | date |  |  |  |
| `status` | reimbursement_status | yes | `'submitted'::reimbursement_status` | enum [`reimbursement_status`](#enum-reimbursement_status) |
| `manager_reviewer_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `manager_reviewed_at` | timestamp with time zone |  |  |  |
| `manager_note` | character varying(500) |  |  |  |
| `finance_reviewer_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `finance_reviewed_at` | timestamp with time zone |  |  |  |
| `finance_note` | character varying(500) |  |  |  |
| `payout_mode` | reimbursement_payout_mode |  |  | enum [`reimbursement_payout_mode`](#enum-reimbursement_payout_mode) |
| `payroll_month` | date |  |  |  |
| `payroll_component_id` | uuid |  |  | FK → `salary_components(id)`, on delete set null |
| `payroll_run_id` | uuid |  |  | FK → `payroll_runs(id)`, on delete set null |
| `paid_at` | timestamp with time zone |  |  |  |
| `paid_by_id` | uuid |  |  | FK → `users(id)`, on delete set null |
| `payment_date` | date |  |  |  |
| `bank_reference` | character varying(100) |  |  |  |

- Check `ck_reimbursement_claims_reimbursement_amount_positive`: `CHECK ((amount > (0)::numeric))`
- Index `ix_reimbursement_claims_employee_id`: `btree (employee_id)`
- Index `ix_reimbursement_claims_status`: `btree (status)`

### reimbursement_receipts

| Column | Type | NN | Default | Keys and notes |
|---|---|---|---|---|
| `id` | uuid | yes |  | **PK** |
| `created_at` | timestamp with time zone | yes | `now()` |  |
| `claim_id` | uuid | yes |  | FK → `reimbursement_claims(id)`, on delete cascade |
| `file_key` | character varying(300) | yes |  |  |
| `file_name` | character varying(200) | yes |  |  |
| `file_type` | character varying(80) | yes |  |  |
| `file_size` | integer | yes |  |  |

- Index `ix_reimbursement_receipts_claim_id`: `btree (claim_id)`

## Enum types

### enum attendance_mode

Values, in order: `office`, `remote`

Used by: `attendance_days.mode`

### enum attendance_request_kind

Values, in order: `correction`, `work_from_home`, `on_duty`

Used by: `attendance_requests.kind`

### enum attendance_request_status

Values, in order: `pending`, `approved`, `rejected`, `cancelled`, `manager_approved`

Used by: `attendance_requests.status`

### enum document_category

Values, in order: `id_proof`, `address_proof`, `education`, `experience`, `photo`, `other`, `offer_letter`, `exit_letter`

Used by: `document_requests.category`, `document_types.category`, `employee_documents.category`

### enum document_request_status

Values, in order: `open`, `uploaded`, `done`, `cancelled`

Used by: `document_requests.status`

### enum employment_status

Values, in order: `active`, `exited`

Used by: `employees.employment_status`

### enum employment_type

Values, in order: `full_time`, `intern`, `contract`, `consultant`

Used by: `employees.employment_type`

### enum exit_status

Values, in order: `requested`, `scheduled`, `completed`, `cancelled`

Used by: `exit_cases.status`

### enum exit_type

Values, in order: `resignation`, `termination`, `contract_end`, `other`, `absconding`

Used by: `exit_cases.exit_type`

### enum gender

Values, in order: `female`, `male`, `non_binary`, `prefer_not_to_say`

Used by: `employees.gender`

### enum leave_carry_forward

Values, in order: `none`, `all`, `capped`

Used by: `leave_types.carry_forward`

### enum leave_credit_method

Values, in order: `yearly`, `monthly`, `none`, `quarterly`

Used by: `leave_types.credit_method`, `leave_types.next_credit_method`

### enum leave_half_day

Values, in order: `first`, `second`

Used by: `leave_requests.half_day`

### enum leave_ledger_kind

Values, in order: `credit`, `carry_forward`, `lapse`, `adjustment`, `leave`, `refund`

Used by: `leave_ledger.kind`

### enum leave_status

Values, in order: `pending`, `approved`, `rejected`, `cancelled`, `manager_approved`

Used by: `leave_requests.status`

### enum monthly_timesheet_status

Values, in order: `draft`, `submitted`, `manager_approved`, `returned`, `approved`

Used by: `monthly_timesheets.status`

### enum onboarding_status

Values, in order: `invited`, `in_progress`, `submitted`, `offer_released`, `offer_signed`, `returned`, `active`, `cancelled`

Used by: `employees.onboarding_status`

### enum payroll_reopen_status

Values, in order: `pending`, `approved`, `refused`

Used by: `payroll_reopen_requests.status`

### enum payroll_run_status

Values, in order: `draft`, `finalized`, `submitted`, `verified`, `approved`, `paid`, `returned`

Used by: `payroll_runs.status`

### enum reimbursement_payout_mode

Values, in order: `payroll`, `separate`

Used by: `reimbursement_claims.payout_mode`

### enum reimbursement_status

Values, in order: `submitted`, `manager_approved`, `returned`, `rejected`, `verified`, `paid`, `withdrawn`

Used by: `reimbursement_claims.status`

### enum reimbursement_type

Values, in order: `mobile_internet`, `business_travel`, `client_meeting`, `other_pre_approved`

Used by: `reimbursement_claims.claim_type`

### enum review_status

Values, in order: `pending`, `verified`, `rejected`

Used by: `employee_documents.review_status`

### enum salary_approval_status

Values, in order: `waiting`, `approved`, `returned`

Used by: `employee_salaries.approval_status`

### enum salary_component_kind

Values, in order: `earning`, `employer`, `deduction`

Used by: `salary_components.kind`

### enum salary_component_method

Values, in order: `fixed`, `percent_ctc`, `percent_of`, `percent_gross`, `remainder`, `slab`, `manual`

Used by: `salary_components.method`

### enum timesheet_status

Values, in order: `draft`, `submitted`, `approved`, `rejected`, `manager_approved`

Used by: `timesheets.status`

### enum training_assign_source

Values, in order: `person`, `department`, `new_joiner`

Used by: `training_assignments.source`

### enum training_program_status

Values, in order: `draft`, `published`, `archived`

Used by: `training_programs.status`

### enum training_recommendation_status

Values, in order: `pending`, `assigned`, `not_now`

Used by: `training_recommendations.status`

### enum training_step_kind

Values, in order: `document`, `link`, `text`, `quiz`

Used by: `training_steps.kind`

