# YUVA HRMS: features at a glance

The HR system built for YUVA Intelli AI Solutions Pvt Ltd. Short summary of what it does today (24 Dec 2026; everything below is in `main`). The rules follow the Director's approved policies in docs/policies/.
Business rules and their reasons are in the decision log (docs/DECISIONS.md).

## Who uses it

- **System Admin:** user access (no user creation, no resending invites), roles and the audit log. No HR data, no pay.
  - Home shows what needs attention (leavers who can still sign in, strong roles HR gave during onboarding, locked accounts, HR's requests), an access review (who holds which role and strong powers) and sign-in health (wrong passwords per account, unused accounts).
- **HR Admin:** everything about employees and their work. Decides requests when someone has no active manager, decides leave exceptions and gives the final approval of monthly timesheets. Prepares payroll.
- **Manager:** built-in role for team leaders (`team.read`, `team.approve`, `team.manage`). Views direct reports, manages team members, approves their leave, attendance requests, monthly timesheets and reimbursement claims, and recommends training.
- **Finance and Director:** custom roles the System Admin creates (`payroll.verify` and `payroll.approve`, with `payroll.read`). Finance verifies payroll, records payments and verifies reimbursements; the Director approves payroll and salary changes. Either can approve reopening a paid payroll.
- **Employee:** self-service for their own profile, attendance, leave, timesheets, payslips, reimbursements and training.
- **Custom roles:** the System Admin can add roles (for example CEO or CFO) and choose exactly what each can see and do.
- **HR's own requests:** go to one person the System Admin chooses (System Admin by default).

## Manager & Team

- **My team:** direct reports list showing work details only (name, Employee ID, designation, department, joining date, contact, today's attendance status).
- **Building a team:** managers can add active employees to their team or remove them (`team.manage`), audited with change history.
- **Approvals:** ordinary leave (the manager's approval is final), the first step of leave exceptions and monthly timesheets, attendance requests (as HR sets in Attendance settings) and reimbursement claims. If the manager isn't active (no manager, account off, left or no longer a manager), HR decides and is notified.
- **Data privacy:** managers see and act only on direct reports. Personal details (documents, bank info, PAN, DOB, address, emergency contacts, pay/salary, training progress) are strictly hidden on the server and never returned in API responses. Someone else's record gives "not found".
- **Manager Home:** dedicated "My team" section showing team size, present today, on leave today and pending approvals.
- **Team views:** attendance register for direct reports, team leave overview, team monthly timesheets (with months not submitted after the deadline) and a Recommend training form.

## Signing in and security

- Sign in with the Employee ID (YIS0001, YIS0002…) and a password.
- New people get an invite email with their Employee ID and a temporary password (valid 72 hours), and must choose their own password first.
- Forgot password: a reset link by email, valid for 30 minutes.
- Account locks for 15 minutes after 5 wrong passwords. Sign-in and Forgot password are also limited per network address.
- Short sessions that renew while you use the app. Everyone sees only what their role allows, checked on the server.
- Sensitive details (PAN, bank account) are encrypted and shown masked. Every full view is logged.
- Every important action is recorded in the audit log.

## Home

- **Everyone:** a greeting with the Employee ID badge, and the in-app notification bell.
- **HR:** what's waiting (leave HR must decide, timesheets, attendance requests, onboardings, resignations, document requests), failed invite emails with links to each person, final settlements due, today's attendance, payroll status, joiners and leavers.
- **Employee:** check-in card, this week, my requests, leave balances, training and the latest payslip. Before the joining date, a Getting started card highlights training to do.

## Employees

- Employee directory with search, filters (department, employment type, status, manager) and sorting.
- Full profile: personal, contact, address, emergency contacts, job, bank details, documents and probation end date (new hires).
- Employees edit their own mobile, address and emergency contacts. Everything else is HR-only.
- Departments and designations set up by HR on the Organisation page.
- Documents (PDF, JPG, PNG up to 10 MB) are stored securely (and in SharePoint when that is switched on); every download is permission-checked.
- **Document requests (15 Dec 2026):** HR never uploads for an employee. HR can delete a document (with a reason) and ask for a new one, or request one never uploaded; the employee uploads it and HR verifies or rejects it. HR views documents in the app and can't download them; the employee can view and download their own.

## Onboarding

- **Only HR starts onboarding.** The joining date must be at least 3 days after today. HR chooses Fresher or Experienced (with years and months of experience) and the new hire's roles. The system creates the Employee ID and emails the invite.
- **The new hire fills in** personal, contact, address, emergency, bank details and PAN, and uploads documents. They tick "Address differs from Aadhaar" when it does.
- **Documents:** 14 types. Mandatory: photo, Aadhaar, PAN, 10th, 12th/Diploma, graduation, bank proof; address proof only when the address differs from Aadhaar; previous company offer letter, relieving/experience letter and last 3 payslips for experienced hires only. Optional: post-graduation, UAN, passport.
- **HR verifies** each document and sends it back with a note if anything needs fixing. All documents come before the offer letter.
- **Offer letter:** HR writes it in the editor; it is placed on the YUVA letterhead with the Director's name, designation and scanned signature, and emailed as a PDF.
- **The new hire uploads a signed scanned copy** (PDF, JPG or PNG). New-joiner training is assigned at that moment.
- **HR alone activates**, and only when: the signed copy is approved, a reporting manager is chosen, the yearly CTC is entered, bank details are complete and new-joiner training is finished. The manager gets one email with the new joiner's details.
- **Probation:** 3 months, for new hires who go through onboarding only. HR gets one email 7 days before it ends.
- **Change joining date or cancel** (new hires only): a new date voids the offer letter; cancelling (with a reason) closes the login at once. A cancelled candidate's documents are deleted 7 days later, with a warning to HR 2 days before.
- **Invites:** for anyone who hasn't signed in yet, HR can **Send a reminder** (no password; the first one keeps working) or **Send a new invite** (replaces the password; HR confirms first while it still works). Failed invite emails are listed on HR's Home.
- One reminder email before the joining date, if onboarding isn't finished.

## Offboarding

- Employees submit a resignation from their profile. The manager or HR accepts it (whoever acts first); only HR declines. HR can also start an exit. An email goes out on acceptance.
- **Notice:** 60 days (a setting). An earlier last day is a buy-out request, decided by the manager (HR if there's none).
- After acceptance, the employee can ask to withdraw; HR decides.
- **Absconding:** an exit type, and a flag after 7 working days of absence, counted from the attendance go-live (1 Jan 2027). No letters; never rehired.
- **Exit checklist:** 8 items with owners (Manager, HR, HR after Finance) and required files; the letters only once every item is ticked. HR sees all checklist files, a manager only those on Manager items.
- **Letters:** separate relieving and experience letters with the Director's signature, released by HR and emailed as PDFs.
- **Final settlement** due 60 days after the last working day, with an alert on HR's Home.
- Sign-in switches off automatically after the last working day.
- **Rehire:** a former employee who resigned with full notice or an approved buy-out can be rehired with a new Employee ID, linked to the old record, always through onboarding.
- Records are never deleted (except a cancelled onboarding's documents).

## Attendance

- Check-in and check-out only from the office network (the office's public IP, set by HR).
- Shifts: General shift by default (Monday to Saturday 10:00–19:00, Saturday a full day from 18 Dec 2026). HR can create other shifts.
- Late marks (after 30 minutes on the General shift), overtime, hours worked, and a day view of who's in, late, on leave or remote.
- **Employee requests:** correct a missed check-in or out (current or previous month, until that timesheet is approved), work from home (when HR switches it on) or client site, each with an optional supporting file.
- **Who approves requests:** HR chooses: the manager or HR, whoever acts first (default); the manager only; or HR only.
- Absent days are deducted only once the employee could correct them (after the 3rd working day of the next month; from January 2027 after the month's timesheet is approved).
- A correction approved after that month's payroll is locked goes into the next month's payroll instead of changing the locked one.
- Holidays added by HR. Monthly attendance report.

## Leave

- HR creates leave types and sets each one's rules:
  - Paid or unpaid; yearly, monthly or **quarterly** credit (from now or from the next leave year); prorated for new joiners
  - Carry forward with a cap; half days; weekends and holidays counted or not
  - How far back people can apply, and a **minimum notice** ("apply at least N days before")
  - Proof document needed after a number of days; which employment types a type applies to
- From 1 Jan 2027: Sick and Casual Leave are credited 3 days a quarter; a new joiner gets 1 day per month left in the joining quarter (the joining month counts if they join by the 15th).
- Employees apply, attach documents and see balances and history. They can withdraw a request while it is waiting.
- **Approval:** the manager approves ordinary leave, and that's final (HR can step in). Leave beyond the balance or starting before today goes to the manager, then HR; on HR's approval the extra days become Leave Without Pay.
- The manager or HR can cancel approved leave with a reason; the days come back.
- Checking in on a day of approved full-day leave gives that day back automatically; the day counts as worked.
- Approvers see the balance before and after, who else is away and the holidays inside the dates.
- Leave calendar, balances for everyone, HR adjustments, and a full history of every change.
- Unpaid leave and Leave Without Pay flow into payroll by date.

## Timesheets

- **Up to 31 Dec 2026:** daily timesheets with hours logged against projects and task categories; draft, sent, approved or sent back; now read-only.
- **From January 2027: a monthly timesheet** built by the system from check-ins, leave and holidays (one row per day). Employees don't type hours; a wrong day is fixed by an attendance correction.
- Employees record **daily activities** (what they worked on, time, category, project), for any day of the month until they submit. Days where activities and office time differ by more than 1 hour, or worked days with no activities, are flagged but don't block.
- The month is submitted by the 3rd working day of the next month; open problems show as warnings. A leaver's final month is due by their last working day (HR can submit it with a note).
- The manager approves, then HR; either can return it with a comment. Approved months are frozen; HR can reopen one with a reason.
- Emails to the manager, HR and employee at each step. (The deadline reminder email is built but not yet scheduled to run; see Not yet done.) Late months are listed for the manager and HR; they never cut pay by themselves.
- Reports by person, project and category, with a CSV of every activity.

## Payroll

- Each employee's yearly CTC is the basis.
- Salary components set up by HR (earnings, employer contributions, deductions), with fixed, percentage or slab rules.
- PF, ESI, Professional Tax and TDS are built in, switched off until HR enters the confirmed rates.
- Unpaid days are counted on working days; holidays and weekly offs are never unpaid.
- **Salary changes** wait for the Director's approval before payroll uses them.
- **Monthly run:**
  - Prorates joiners and leavers, takes unpaid leave and absences into account, and adds late-correction adjustments and reimbursements
  - Allows manual additions or deductions and holding someone's pay; flags problems
  - Skips people marked "Not paid through payroll" (the Director)
- **Four steps:** HR sends it for verification (it locks), Finance verifies, the Director approves, Finance records the payment. Three different people must prepare, verify and approve. Finance or the Director can return it to HR.
- **Payslips are released only after payment**, with an email. Salary due on the 5th.
- **Late corrections:** an attendance or leave change for a locked month is paid back or recovered in the next month's payroll, shown as "Adjustment for <month>".
- **Reopening** a paid run (for payroll mistakes only): HR asks with a reason; Finance or the Director approves. Corrected payslips are a new version.
- Payslip PDF with the company name and logo; register CSV; bank-transfer file from approval.
- Payroll is visible only to people with pay access. The System Admin sees no amounts.

## Reimbursements

- Employees claim mobile and internet, business travel, client meetings or other pre-approved expenses, with the bills (PDF, JPG or PNG), purpose and project or client.
- They can edit or withdraw a claim until someone acts on it, and fix a returned one.
- The manager approves first (HR when there's no active manager), then Finance verifies and pays it through payroll or separately.
- My claims for employees, team approvals for managers, Claims to verify for Finance, and a list of all claims with a CSV for HR.

## Training

- HR builds trainings from any mix of documents, links, text and **quiz** steps. A course can be marked **mandatory**, and then needs a quiz.
- Quizzes: multiple choice, a pass mark and a number of attempts per course, marked on the server; HR can allow another attempt.
- Assigns them to people, departments or new joiners, with a due date; HR can assign a finished course again as a refresher.
- Employees tick off each step and take the quizzes. HR tracks progress, quiz results and attempts.
- Overdue: a reminder to the employee the day after the due date; 7 days later an email to the manager and HR. HR can change the due date, require a retake or escalate to the Director.
- HR marks a course complete only with a reason and an evidence file. No certificates are issued.
- Managers can recommend training for their team; HR decides. Managers don't see training progress.
- Email when a training is assigned.

## HR's requests and administration

- **HR's requests:** the chosen approver sees and decides HR staff's own leave, timesheets and attendance requests.
- **User access:** view logins (read-only), assign or change roles, deactivate/reactivate and unlock accounts. Adding people and resending invites belong to HR.
- **Roles:** built-in roles plus custom roles with fine-grained permissions.
- **Audit log:** who did what and when, filtered by area. Pay amounts are hidden from people without pay access.

## Emails sent by the system

- Invites, password resets and onboarding emails (reminder, sent back, asked to redo, offer letter, signed copy needed again, completed), and the relieving and experience letter.
- Leave requested, approved, rejected or cancelled; attendance requests; monthly timesheets (submitted, waiting for HR, returned, approved, deadline reminder).
- Payroll steps (sent for verification, verified, approved, returned, reopen asked and decided); payslip ready (after payment); reimbursement steps; training assigned, overdue and escalated.
- No pay amounts in any email.
- Sent from **YUVA HR <hr@yuva-ai.com>** (Microsoft 365), so replies reach HR.
- Branded with the YUVA logo, colours and the company's legal name.

## Notifications

- **In-app bell:** in the top bar for every signed-in user (Employee, Manager, HR Admin, System Admin and custom roles), showing an orange badge with the unread count (`9+` above 9). Each person sees only their own notifications.
- **Panel & full page:** clicking the bell opens the latest 20 notifications with area icons, relative timestamps and "Mark all as read". Clicking a row marks it read and opens the page it points to. A dedicated `/notifications` page loads 50 at a time with "Load more" and an "Unread only" filter.
- **Live toasts:** polls the unread count every 60 seconds and on window focus (no WebSockets); when new items arrive during an active session, up to 3 clickable toasts appear bottom-right (none on first sign-in).
- **Events covered:** leave (requested, waiting for HR on exceptions, approved/rejected, cancelled), payroll steps, payslips ready or corrected, reimbursement steps, monthly timesheets, training assigned, overdue and escalated, onboarding updates (submitted, sent back, offer released, signed offer uploaded/returned, flagged, completed), timesheet decisions, attendance requests (created and reviewed), and offboarding (resignation submitted, accepted, cancelled). Emails stay unchanged.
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
- **Late-correction adjustments:** HR approval of each adjustment, carrying forward what can't be recovered, an employee page for adjustments, and the reason on the payslip (confirmed on 26 Nov as PA3, PA4, PA8, PA9; not built yet).
- **Timesheet deadline reminder:** the email is built, but the background job doesn't run it yet, so nobody is reminded on the 3rd working day. Needed before 3 Feb 2027.
- **Waiting on the CA or lawyer:** statutory earned leave, maternity leave days, leave encashment at separation, statutory rates, statutory bonus and gratuity tracking.
- **Listed on 5 Dec, not rechecked since:** the Director's signature image and sample offer letter (HR uploads them in Onboarding settings); two small screens (Fresher / experience in the profile edit drawer, and the "Experienced only" and "Address differs" options in document type settings); a walk-through of one onboarding and one invite on a test copy before going live.
