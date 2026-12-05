# YUVA HRMS: features at a glance

The HR system built for YUVA Intelli AI Solutions Pvt Ltd. Short summary of what it does today (19 Nov 2026).
Business rules and their reasons are in the decision log (docs/DECISIONS.md).

## Who uses it

- **System Admin:** user access (no user creation, no resending invites), roles and the audit log. No HR data, no pay.
  - Home shows what needs attention (leavers who can still sign in, strong roles HR gave during onboarding, locked accounts, HR's requests), an access review (who holds which role and strong powers) and sign-in health (wrong passwords per account, unused accounts).
- **HR Admin:** everything about employees and their work. Approves everyone's leave, timesheets and attendance requests (step 2 if the employee has a manager, or step 1 if no manager).
- **Manager:** built-in role for team leaders (`team.read`, `team.approve`, `team.manage`). Views own direct reports, manages team members, and approves team leave, timesheets, and attendance requests before final HR sign-off.
- **Employee:** self-service for their own profile, attendance, leave, timesheets, payslips and training.
- **Custom roles:** the System Admin can add roles (for example CEO or CFO) and choose exactly what each can see and do.
- **HR's own requests:** go to one person the System Admin chooses (System Admin by default). Managers' own requests go to their reporting manager, then HR.

## Manager & Team

- **My team:** direct reports list showing work details only (name, Employee ID, designation, department, joining date, contact, today's attendance status).
- **Building a team:** managers can add active employees to their team or remove them (`team.manage`), audited with change history.
- **Two-step approvals:** when an employee has a reporting manager, leave, timesheets, and attendance requests go to the manager first (status moves to `manager_approved`, "Waiting for HR"). HR gives the final approval. If an employee has no manager, HR approves in a single step.
- **Data privacy:** managers see and act only on direct reports. Personal details (documents, bank info, PAN, DOB, address, emergency contacts, pay/salary, training progress) are strictly hidden on the server and never returned in API responses.
- **Manager Home:** dedicated "My team" section showing team size, present today, on leave today, and pending approval requests.
- **Team views:** attendance register for direct reports, team leave overview, and submitted team timesheets.

## Signing in and security

- Sign in with the Employee ID (YIS0001, YIS0002…) and a password.
- New people get an invite email with their Employee ID and a temporary password, and must choose their own password first.
- Forgot password: a reset link by email, valid for 30 minutes.
- Account locks for 15 minutes after 5 wrong passwords.
- Short sessions that renew while you use the app. Everyone sees only what their role allows, checked on the server.
- Sensitive details (PAN, bank account) are encrypted and shown masked. Every full view is logged.
- Every important action is recorded in the audit log.

## Home

- **Everyone:** a greeting with the Employee ID badge. Employees have their own check-in card at the top; HR's is in My Space.
- **HR:** a dashboard showing what's waiting (leave, timesheets, attendance requests, onboardings, resignations), today's attendance, payroll status, joiners and leavers.
- **Employee:**
  - Anything to do: timesheets not sent, training to finish
  - Leave balances, the next holiday and the latest payslip

## Employees

- Employee directory with search, filters (department, employment type, status) and sorting.
- Full profile: personal, contact, address, emergency contacts, job, bank details and documents.
- Employees edit their own mobile, address and emergency contacts. Everything else is HR-only.
- Departments and designations set up by HR on the Organisation page.
- Documents (PDF, JPG, PNG up to 10 MB) are stored securely, and every download is permission-checked.

## Onboarding

- HR adds a new hire, and the system creates their Employee ID and emails the invite.
- HR chooses the new hire's role(s) when adding them (Employee by default; any role except System Admin) and can change them until onboarding is complete. After that, only the System Admin changes roles. Strong roles HR gives (for example HR Admin) are flagged on the System Admin's Home to check.
- The new hire fills in their details and uploads documents online, then sends it to HR.
- HR verifies or rejects each document and sends it back with a note if anything needs fixing.
- When everything is correct, HR releases the offer letter: emailed to the new hire as a PDF with their name and the date.
- The new hire signs it digitally and uploads it; HR approves the signed copy and the account becomes active. Until then the account is temporary and locked.
- One reminder email before the joining date, if onboarding isn't finished (the timing can be changed).
- **Invites (5 Dec 2026):** for anyone who hasn't signed in yet (new hires and "Already works here" staff), HR sees the invite status on the profile and onboarding page and can **Send a reminder** (no password; the first one keeps working) or **Send a new invite** (replaces the password, confirmed first while it still works). Failed invite emails are listed on HR's Home.
- HR decides which document types are required.
- Trainings marked for new joiners are assigned automatically when onboarding is completed.

## Offboarding

- Employees can submit a resignation, and HR accepts or declines it. HR can also start an exit.
- Records the notice date, asked-for and agreed last working day.
- Exit checklist (handover, laptop, ID card, system access, exit interview, final settlement), ticked by HR.
- Sign-in switches off automatically after the last working day.
- **Relieving and experience letter:** HR releases it by hand from the last working day; it's emailed to the leaver's personal email as a PDF and kept in their documents. HR can preview, email it again or reissue it.
- Records are never deleted. A rehire gets a new Employee ID.

## Attendance

- Check-in and check-out only from the office network (the office's public IP, set by HR).
- Shifts: General shift by default (Mon–Fri 10:00–19:00, Sat 10:00–14:00). HR can create other shifts.
- Late marks, hours worked, and a day view of who's in, late, on leave or remote.
- **Employee requests:** correct a missed check-in or out, work from home, or on duty (client site or travel). HR approves.
- Holidays added by HR.
- Monthly attendance report.

## Leave

- HR creates leave types and sets each one's rules:
  - Paid or unpaid; yearly or monthly credit; prorated for new joiners
  - Carry forward with a cap
  - Half days; weekends and holidays counted or not
  - Below-zero balance allowed or not; how far back people can apply
  - Proof document needed after a number of days
  - Which employment types a leave type applies to
- Employees apply, attach documents and see balances and history. They can withdraw a request while it is waiting; once HR has
  approved it only HR can cancel it (with a reason, at any time).
- Monthly credits: no credit in the joining month, the first one on the 1st of the next month.
- Checking in on a day of approved full-day leave gives that day back automatically; the day counts as worked.
- HR approves or rejects, seeing:
  - the balance before and after
  - who else is away on those days
  - the holidays inside the dates
- Leave calendar, balances for everyone, HR adjustments, and a full history of every change.
- Approved unpaid leave flows into payroll automatically.

## Timesheets

- Daily timesheets: hours logged against projects and task categories (both set up by HR).
- Draft, sent, approved or sent back. Days can be filled in up to 30 days back.
- Days where the logged hours differ from time in the office by more than 1 hour are flagged.
- HR reviews and approves, with a timesheet report by person and project.

## Payroll

- Each employee's yearly CTC is the basis.
- Salary components set up by HR (earnings, employer contributions, deductions), with fixed, percentage or slab rules.
- PF, ESI, Professional Tax and TDS are built in, switched off until HR enters the confirmed rates.
- Monthly run:
  - Prorates joiners and leavers, and takes unpaid leave into account
  - Allows manual additions or deductions and holding someone's pay
  - Flags problems before finalising
- HR finalises, and payslips are released to employees at once.
- Payslip PDF with the company name and logo. Corrections create a new payslip version.
- Payroll is visible only to people with pay access. The System Admin sees no amounts.

## Training

- HR builds trainings from any mix of documents, links and text steps.
- Assigns them to people or departments, with an optional due date. Overdue items are highlighted.
- Employees tick off each step. HR tracks progress and can mark complete.
- Email when a training is assigned.

## HR's requests and administration

- **HR's requests:** the chosen approver sees and decides HR staff's own leave, timesheets and attendance requests.
- **User access:** view logins (read-only), assign or change roles, deactivate/reactivate and unlock accounts. Adding people and resending invites belong to HR.
- **Roles:** built-in roles plus custom roles with fine-grained permissions.
- **Audit log:** who did what and when, filtered by area. Pay amounts are hidden from people without pay access.

## Emails sent by the system

- Invites, password resets and onboarding emails (reminder, sent back, asked to redo, offer letter, signed copy needed again, completed), and the relieving and experience letter.
- Leave requested, approved, rejected or cancelled; payslip ready; training assigned.
- Sent from **YUVA HR <hr@yuva-ai.com>** (Microsoft 365), so replies reach HR.
- Branded with the YUVA logo, colours and the company's legal name.

## Notifications

- **In-app bell:** in the top bar for every signed-in user (Employee, Manager, HR Admin, System Admin and custom roles), showing an orange badge with the unread count (`9+` above 9). Each person sees only their own notifications.
- **Panel & full page:** clicking the bell opens the latest 20 notifications with area icons, relative timestamps and "Mark all as read". Clicking a row marks it read and opens the page it points to. A dedicated `/notifications` page loads 50 at a time with "Load more" and an "Unread only" filter.
- **Live toasts:** polls the unread count every 60 seconds and on window focus (no WebSockets); when new items arrive during an active session, up to 3 clickable toasts appear bottom-right (none on first sign-in).
- **Events covered:** leave (requested, manager approved, waiting for HR, approved/rejected, cancelled), payslips ready or corrected, training assigned, onboarding updates (submitted, sent back, offer released, signed offer uploaded/returned, flagged, completed), timesheet decisions, attendance requests (created and reviewed), and offboarding (resignation submitted, accepted, cancelled). Emails stay unchanged.
- **Privacy & retention:** no pay amounts, PAN, bank details or leave reasons appear in notification text; nobody is notified about their own action; notifications are pruned after 90 days by the hourly background job.

## Look and ease of use

- YUVA brand colours (indigo and orange), YUVA logo, and fonts from yuva-ai.com. Light mode only.
- Menu grouped by module. Each person sees only their pages. Search or jump to any page with Ctrl K.
- **My Space** (HR): HR's own profile, attendance, leave, timesheets, payslips and training in one place, apart from the pages for managing everyone. Its overview holds HR's check-in and own cards.
- Works on phones, with a bottom tab bar (Home, Attendance, Leave, Payslips, More).
- Dates shown as "11 Nov 2026". Keyboard and screen-reader friendly, with colours checked for contrast.

## Not yet done

- **Production readiness (Phase 11):** hosting, backups, monitoring and a security review. Waiting on the hosting decision.
  Real email through Microsoft 365 is set up and works from the local system; links in emails open the portal only once it's hosted.
- **Check-in from the new office static IP:** HR adds it once ACT provides it.
