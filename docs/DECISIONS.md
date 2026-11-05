# Decision log

Business rules and architecture choices, with their status. **Confirmed** = decided by YUVA.
**Proposed** = recommended, in use as a configurable default until confirmed. **Open** = not decided;
the code does not assume an answer.

## Confirmed (4–5 Nov 2026)

| Topic | Decision |
| --- | --- |
| Scope | Single organization, not multi-tenant |
| Roles | Super Admin, HR Admin, Manager, Employee |
| Username | The Employee ID, format `YIS0001`, sequential, never reused |
| Invite | Email with Employee ID, a temporary password and the portal link |
| First sign-in | Temporary password must be replaced before anything else |
| Email | Sent through SMTP |
| Documents | Configurable document types; which are mandatory and who verifies them is decided later |
| Onboarding reminder | One reminder at a configurable offset from the joining date; HR can also flag manually |
| Offboarding | In scope |
| Access after exit | No sign-in after the last working day; HR sends payslips and documents on (confirmed 5 Nov 2026) |
| Who starts an exit | HR starts exits; employees can submit a resignation, which HR must accept |
| Notice period | Recorded only (asked-for vs agreed last day, notice date); no automatic rules |
| Managers and exits | See the exit date and tick the handover task; never see the reason |
| Rehire | A new Employee ID; the old record is kept |
| Record retention | Kept indefinitely; nothing is deleted |
| Leave | One approval level, reporting manager as approver |
| Payroll | Monthly; everything configurable |
| Training | Internal only |
| Attendance | Check-in only from an approved office network |
| Stack | React + TypeScript frontend, FastAPI + PostgreSQL backend, modular monolith |

## Proposed (in use as defaults)

| Topic | Default | Where to change |
| --- | --- | --- |
| Temporary password lifetime | 72 hours | `TEMP_PASSWORD_HOURS` |
| Password rules | 10+ characters, letters and numbers, not containing the Employee ID | `PASSWORD_MIN_LENGTH`, `app/core/security.py` |
| Lockout | 5 failed attempts, 15 minutes | `LOGIN_MAX_ATTEMPTS`, `LOCKOUT_MINUTES` |
| Session | 15-minute access token, 7-day refresh | `ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS` |
| Reset link lifetime | 30 minutes | `RESET_TOKEN_MINUTES` |
| Phase 1 accounts | Created with onboarding already complete (staff who need access before the onboarding module exists) | `app/services/users.py` |
| Duplicate accounts | Two active employees can't share a personal email | `app/services/users.py` |
| Super Admin role | All permissions except payroll; only a Super Admin can grant it; at least one must stay active | `app/core/permissions.py` |
| Leave fallback approver | HR Admin when there is no available manager | Phase 6 |
| Hosting | Docker on Google Cloud Run | Phase 11 |
| Employment types | Full-time, Intern, Contract, Consultant | `EmploymentType` in `app/models/employee.py` |
| Employee self-edit | Mobile, address, emergency contacts (up to 3); everything else HR-only | `SELF_FIELDS` in `app/services/employees.py` |
| HR editing themselves | May edit their own contact details, never their own employment details | `app/services/employees.py` |
| Manager view of reports | Work details and contact only: no date of birth, address, PAN, emergency contacts or documents | `app/services/employees.py` |
| Departments, designations, locations | Start empty; HR adds them. Items in use are switched off, never deleted | Organisation page |
| PAN | Optional; stored encrypted, shown masked (`XXXXX1234X`); full value only for HR and the employee, and every reveal is logged | `app/core/crypto.py` |
| Aadhaar | Not collected until the legal basis is confirmed | — |
| Documents | PDF, JPG or PNG up to 10 MB, checked by file content; removal hides the file but keeps it until a retention rule is set | `MAX_UPLOAD_MB`, `app/services/employees.py` |
| New hires vs existing staff | Adding an employee starts onboarding by default; "Already works here" skips it for current staff | Add employee form |
| Onboarding steps | Date of birth, mobile, address, at least one emergency contact and bank details are needed to submit; gender and PAN optional | `checklist()` in `app/services/onboarding.py` |
| Document types | PAN card, Address proof, Education certificate, Photo, Previous employment letter; all optional until HR marks them required | Onboarding settings |
| Document verification | HR only (Super Admin and HR Admin); every uploaded file must be verified or rejected before activation; rejection needs a reason | `app/services/onboarding.py` |
| Activation | Only after the new hire submits; every required document verified | `activate()` |
| Reminder | One email, 2 days before joining by default, only if onboarding isn't finished; changeable from 30 days before to 60 days after | Onboarding settings |
| HR flag | HR can ask an active employee to complete onboarding again; they get an email and are limited to onboarding screens until HR verifies | Profile, "Ask to complete onboarding" |
| Employee uploads | Employees upload their own documents during onboarding only; afterwards only HR uploads | `app/services/onboarding.py` |
| Bank details | Account number (9 to 18 digits, encrypted, masked), IFSC (checked for format), bank name; editable by HR, or by the employee during onboarding | `app/schemas/employees.py` |
| Nobody reviews themselves | HR can't verify, send back, activate or flag their own onboarding | `app/services/onboarding.py` |
| Exit checklist | Knowledge handover (manager), Return laptop and equipment, Return ID card, Remove system access, Exit interview, Final settlement to payroll (HR); copied onto each exit when it is scheduled | Offboarding, Checklist |
| Cut-off | The hourly job completes exits the day after the last working day: sign-in off, sessions ended, marked exited. HR can also complete from the last day itself | `complete_due_exits()` in `app/services/offboarding.py` |
| Resignation date | Must be today or later; the last working day can't be before the joining date | `app/services/offboarding.py` |
| Withdrawing | The employee can withdraw until HR accepts; after that only HR can cancel (with a reason) | `app/services/offboarding.py` |
| Final settlement | Tracked as "pending payroll" until the payroll phase defines it | Phase 8 |
| Nobody processes their own exit | HR can resign, but another HR admin accepts and runs the exit | `app/services/offboarding.py` |

## Open

| Topic | Needed by |
| --- | --- |
| Payroll reviewer and approver (no role has payroll access until decided) | Phase 8 |
| Whether Super Admin may see salaries | Phase 8 |
| Whether Aadhaar is collected, and on what legal basis | Before go-live |
| Check-out on office network too? Office locations and static IPs; VPN allowed? | Phase 5 |
| Shifts, grace period, breaks, weekly offs, holidays; WFH/travel attendance types | Phase 5 |
| Leave types, allocations, carry-forward, cancellation rules | Phase 6 |
| Timesheet categories and discrepancy threshold | Phase 7 |
| Entire payroll discovery checklist (salary basis, proration, statutory deductions) | Phase 8 |
