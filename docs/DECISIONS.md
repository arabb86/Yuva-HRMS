# Decision log

Business rules and architecture choices, with their status. **Confirmed** = decided by YUVA.
**Proposed** = recommended, in use as a configurable default until confirmed. **Open** = not decided;
the code does not assume an answer.

## Confirmed (4–5 Nov 2026)

| Topic | Decision |
| --- | --- |
| Scope | Single organization, not multi-tenant |
| Roles | System Admin, HR Admin, Employee, and (from 20 Nov 2026, being built) Manager. On 11 Nov the Manager role was removed; on 20 Nov it was brought back (see "Manager role") |
| Username | The Employee ID, format `YIS0001`, sequential, never reused |
| Invite | Email with Employee ID, a temporary password and the portal link |
| Adding someone (12 Nov 2026) | The mobile number is required when HR adds an employee or new hire |
| Work locations (12 Nov 2026) | YUVA has one office, so work location is removed everywhere: the add form, profiles, the directory filter and the Organisation page. Existing data stays in the database, unused |
| Company name (12 Nov 2026) | Legal name "YUVA Intelli AI Solutions Pvt Ltd" on payslips, emails and the sign-in page; "YUVA Intelli AI Solutions" in the app’s tight spaces (menu, page text) |
| First sign-in | Temporary password must be replaced before anything else |
| Email | Sent through SMTP |
| Documents | Configurable document types; which are mandatory and who verifies them is decided later |
| Onboarding reminder | One reminder at a configurable offset from the joining date; HR can also flag manually |
| Offboarding | In scope |
| Access after exit | No sign-in after the last working day; HR sends payslips and documents on (confirmed 5 Nov 2026) |
| Who starts an exit | HR starts exits; employees can submit a resignation, which HR must accept |
| Notice period | Recorded only (asked-for vs agreed last day, notice date); no automatic rules |
| Rehire | A new Employee ID; the old record is kept |
| Record retention | Kept indefinitely; nothing is deleted |
| Office | One office: Synosoft Building, 2nd floor, Lakdipul, near Chicha's Restaurant (6 Nov 2026) |
| Office network | Public IP from ACT Fibernet: 183.83.38.235 and the IPv6 range 2406:b400:d13:4434::/64, entered as starting values; HR can change them. A static IP is being bought from ACT (11 Nov 2026); HR enters it in Attendance → Settings and switches the old address off |
| General shift | Monday to Friday 10:00 am – 7:00 pm; every Saturday 10:00 am – 2:00 pm (half day); Sunday weekly off |
| Other shifts | HR can create shifts and assign one to any employee; everyone else follows the default |
| Shift form (13 Nov 2026) | “Same hours for every working day” fills start, end, full day and half day once and copies them to every ticked day; HR then changes any day that differs (a shorter Saturday). A day’s full and half day follow its new times unless HR had set them differently. An end time before the start is flagged |
| Holidays | HR adds and removes them; none are preset |
| Salary basis | The employee record holds the yearly CTC. Payroll: CTC − employer contributions = gross; gross − employee deductions = net pay; the full breakdown is stored and shown on the payslip (tech lead, 10 Nov 2026) |
| Statutory deductions | PF, ESI, Professional Tax and TDS are all built, switched off until HR or the accountant confirms and enters the rates (10 Nov 2026) |
| Unpaid days | Calendar-day basis by default (monthly pay ÷ days in the month); HR can switch to working days (10 Nov 2026) |
| Who runs payroll | HR Admin prepares and finalises. No separate approval step: the brief's approval stage was removed. System Admin has no payroll access (10 Nov 2026) |
| Payroll month and payslips | Calendar month, run any time after it; payslips released as soon as HR finalises (10 Nov 2026) |
| Timesheets | Daily; time logged against projects and task categories (both set up by HR); HR approves (11 Nov 2026); a day is flagged when its hours and the time in the office differ by more than 1 hour; the standard draft / sent / approved / sent back flow (10 Nov 2026) |
| Roles and approvals (11 Nov 2026) | Three built-in roles. **System Admin**: user accounts, roles and the audit log only; no employee records, onboarding, offboarding, attendance, leave, timesheets, payroll or training. **HR Admin**: everything to do with employees and their work, and approves everyone's leave, timesheets and attendance requests. **Employee**: self-service. No Manager role and no reporting manager: managers don't stand between HR and employees. This replaces the brief's "reporting manager approves" rule. **Replaced 20 Nov 2026** by the Manager role (see "Manager role") |
| HR's own requests | Go to one specific person the System Admin chooses; until someone is chosen, the System Admin. That person sees only HR's requests. Their own requests go to HR like anyone else's |
| Custom roles | The System Admin can add roles (CEO, CFO, ...) and choose what each can see and do, including every module. Only the System Admin creates or changes roles |
| Training | Content not decided yet, so it's built flexibly: HR adds any mix of documents, links and text, assigns to people or departments and tracks completion. New joiners get the trainings marked for them automatically when onboarding is completed. Employees tick off each step; HR can mark complete by hand; due date optional, overdue highlighted; email on assignment (10 Nov 2026) |
| HR dashboard (11 Nov 2026) | HR's Home is the HR dashboard; there is no separate page. Payroll part: last finalised month (people paid, gross, deductions, net, employer cost), the status of the month due (not started / in progress / finalised, with problems to fix) and gross and net for the last 6 months, shown only with pay access |
| Employee Home (11 Nov 2026) | Adds the latest payslip (month and net pay) and how many past days' timesheets haven't been sent |
| Menu (11 Nov 2026) | One entry per module (Employees, Onboarding, Offboarding, Attendance, Leave, Timesheets, Payroll, Training, HR's requests, Administration), each holding its pages, with the person's own page first (Leave: My leave, Requests, Calendar, Balances, Leave policy). Resting the mouse on a module opens it; a click or the keyboard also opens it. The module you're in stays open. Each person sees only the pages they may use; a module with just one (an employee's My leave) is a plain link |
| Employee menu names (12 Nov 2026) | An employee’s menu drops “My”: Home, My profile, Attendance, Leave, Timesheets, Payslips, Training. Inside HR’s modules the personal page keeps “My” (My leave beside Requests, Calendar, …) so it stands apart from HR’s pages |
| Leave approval (12 Nov 2026) | Beside each waiting request, the approver sees: balance free now and left if approved (flagged when it isn’t enough), other staff away on any of those days (approved or waiting), and the weekly offs and holidays inside the dates that aren’t counted |
| Leave type short code (13 Nov 2026) | HR doesn’t enter or see a short code. Leave types are shown by name (balances table, apply list) and colour (calendar). The system keeps an internal code made from the name (Sick leave → SL) |
| Form errors (13 Nov 2026) | When a form is rejected, the message names each field and what’s wrong (“Personal email: This is required.”), never just “Some fields need attention” |
| Email account (14 Nov 2026) | YUVA sends from its Gmail account, yuvasolutions.info@gmail.com (smtp.gmail.com, port 587, App Password). Real SMTP settings live only in the private backend/.env, never in Git. The local stack uses Mailpit unless that file exists. Links in emails need the hosted address before real new joiners can use them (Phase 11) |
| Leavers locked out on time (16 Nov 2026) | Besides the hourly job, a leaver whose last working day has passed is switched off at their next sign-in, session renewal or click, so a late or sleeping server never leaves them signed in |
| Phones (12 Nov 2026) | A bar fixed to the bottom of the screen: Home, Attendance, Leave, Payslips, More (opens the full menu). Each tab shows only with the person’s access; someone with only Home keeps the menu button instead |
| Home layout (12 Nov 2026) | Everyone (13 Nov 2026): their own check-in card sits at the top, full width, under the greeting. Then what’s waiting on you (timesheets, training, HR’s requests) on the left, and leave balances, next holiday and latest payslip on the right; when nothing is waiting, those cards spread across the page. No quick actions for any role (the menu and cards link everywhere; change password is in the top-right menu) |
| Home in YUVA colours (16 Nov 2026) | Section icons tinted indigo, orange or teal; attendance shown as one split bar (on time, late, on leave, not in yet) with “N of M in”; counts needing action get a tint and an orange edge, zeros fade to grey; an orange strap on Payroll and on waiting tiles; the logo’s node network faintly beside the Y and on empty pages; headcount bars in an indigo gradient with the latest month in orange; numbers count up and waiting tiles lift on hover (off with reduced motion) |
| Indigo icon tiles (17 Nov 2026) | The indigo section icons (People, Attendance today, Leave, Today) use a stronger lavender tile (#e0e4f7) and the brighter chart indigo, because the old pale tile read as grey beside the orange and teal ones |
| System Admin's Home: access review (18 Nov 2026) | Replaces “People and access”. **Needs your attention**: leavers who can still sign in (red), locked accounts, failed invite emails, people not signed in yet. **Access review**: leavers still switched on, with a Switch off button; how many hold each role; everyone with strong powers (manages users and roles, sees pay, sees all employee records). **Sign-ins**: last-24-hour counts, wrong passwords per account over 7 days, never signed in, no sign-in for 30+ days. Access data only, nothing about employees' work or pay. Names open the Users list searched for that person. **Order:** greeting → Needs your attention (HR's requests are a tile here, first after leavers) → Access review | Sign-ins. **Recent activity removed from Home** (it's in the Audit log). An approver of HR's requests who isn't a System Admin still gets the HR's requests card |
| Your own picture (16 Nov 2026) | Your own circle (Home greeting, top-right menu, your own profile) shows a profile icon (Lucide “UserRound”, the system’s icon set) instead of initials. Lists keep initials so people can be told apart. Flaticon icons were not used: they need a visible credit line or a paid plan |
| Look (11 Nov 2026) | YUVA's own brand from yuva-ai.com: YUVA Indigo #454E87 is the signature colour (buttons, current page, links); YUVA Orange #FF9E01 is a light accent (logo, today's date, the current-page marker, charts), never under white text. White and light-grey workspace, as the leading HR platforms use. Waiting and late are yellow-gold so they aren't confused with the orange. Headings in Outfit, text in Inter, as on the website. Light mode only: dark mode was removed at YUVA's request (12 Nov 2026). Every colour pair checked for contrast and colour blindness. Brand touches (12 Nov 2026): the Employee ID shown as an ID badge (indigo tint, orange strap); Home greets you on a slim indigo banner with the YUVA mark; initials avatars in brand-family colours; emails and payslip PDFs carry an indigo header with an orange strap. The sign-in page shows the real YUVA logo (frontend/public/brand: normal and white versions). YUVA has no physical ID badges (12 Nov 2026), so the sign-in page shows help beside the form (first sign-in, forgot password, contact HR) instead of a badge picture, and the form says "Sign in with your Employee ID, for example YIS0001". Pop-up confirmations (12 Nov 2026): soft, light shadow with a faint YUVA-orange glow (#FF9E01 at 25%) on a warm white; error pop-ups use a faint red glow instead. Browser tab icon (12 Nov 2026): the Y from the YUVA logo (network and orange stroke) on a white circle, as on yuva-ai.com; the menu, the new-hire page, emails and payslip PDFs use the same mark (in emails it travels inside the message). Background (12 Nov 2026): the yuva-ai.com wash, used lightly: a faint warm orange glow at the top-right of every page; the sign-in page and Home also get faint diagonal bands. Tables and forms stay on plain grey. Home greeting (12 Nov 2026): “Good afternoon, Name” types itself out (motion library, orange caret) once per sign-in; later Home visits, screen readers and reduced-motion users get the full text at once |
| Dates (11 Nov 2026) | Every date shows as "11 Nov 2026" and every month as "October 2026", picked from YUVA's own calendar (the browser's differs per computer). Weeks start on Monday |
| Who appears in HR's lists (11 Nov 2026) | Staff only: people whose account has self-service (the Employee role, or a role that includes it). The System Admin is left out of the directory, attendance, leave, timesheets, payroll, training and the dashboard unless also given the Employee role |
| Leave policy | Decided later by the company. HR adds leave types and sets each one's rules in the app; nothing is preset (10 Nov 2026) |
| Leave | One approval level; HR approves (11 Nov 2026) |
| Payroll | Monthly; everything configurable |
| Training | Internal only |
| Attendance | Check-in only from an approved office network |
| Stack | React + TypeScript frontend, FastAPI + PostgreSQL backend, modular monolith |
| Offer letter before a new hire is active (19 Nov 2026, confirmed) | After HR verifies a new hire's details and documents, HR clicks **Release offer letter**: the standard letter, with only the hire's name and the release date filled in, is emailed to them as a PDF and kept on their onboarding page. The hire signs it digitally and uploads the signed PDF on the portal. HR approves it (**Approve and activate**) and only then is the account active; or asks them to upload it again with a note. From submitting until HR approves, the hire can't change any details or documents and sees only the onboarding page. Employees HR asks to update their details don't get an offer letter. Defaults (not yet confirmed): the signed copy must be a PDF; HR can preview the letter before releasing it; the letter's wording is a placeholder marked SAMPLE until YUVA's standard letter arrives. HR reads the offer letter, the signed copy and every onboarding document inside the page (a viewer, with Download one click away), so nothing has to be downloaded to check it |
| My Space in HR's portal (19 Nov 2026, confirmed) | HR's own pages leave the modules and sit together under **My Space**, right after Home: Overview, Profile, Attendance, Leave, Timesheets, Payslips, Training. The modules keep only the pages for managing everyone (Employees: Directory, Organisation; Leave: Requests, Calendar, Balances, Leave policy; and so on). HR's own cards (check-in, leave balance, latest payslip, next holiday, timesheets to send, training) moved from Home to **My Space → Overview**; Home is the HR overview. Applies to anyone whose menu would mix their own pages with pages for managing everyone (HR, or a custom role like CEO); employees and the System Admin keep their menus. Navigation only: pages, data, permissions and rules unchanged. The pages keep their addresses (/me/leave and so on, shared with employees), so nothing needed redirecting; My Space's overview is /me. Resigning has no page of its own: it's **Submit resignation** in the Actions menu of one's own profile, so for HR it sits in My Space → Profile |
| Relieving and experience letter (19 Nov 2026, confirmed) | One combined letter (separate letters later if needed). **Never automatic:** HR releases it by hand from the exit page with **Release letter**, from the last working day on (also after the exit is complete). It's emailed as a PDF to the leaver's personal email (they can't sign in after leaving) and kept on the exit and in their Documents. Filled in from their record: name, Employee ID, designation, department, joining date, last working day, issue date. Unticked checklist items are shown as a warning, not a block: HR's call. HR can preview it first, **Email again**, or **Reissue** (new letter with today's date; the old one stays in Documents). New **Letter to send** filter in People leaving. Defaults (not yet confirmed): available from the last working day, not before; HR can't release their own letter; the wording is a placeholder marked SAMPLE until YUVA's letter arrives (app/services/exit_letter_pdf.py) |
| Manager role (20 Nov 2026, confirmed; not built yet) | A **Manager** role is added back. **Who:** the System Admin creates the role, sets what it can do and gives it to people, as with every role; the System Admin never handles employees directly. **Reporting manager:** each employee has at most one, set by HR on the profile; a manager can also add anyone to their own team, with no limit (every change is in the audit log). **Team-only:** a manager sees and acts only on the people who report to them. **What a manager sees:** their team's work details (name, Employee ID, department, designation, joining date, work email, mobile), check-in and check-out, leave and timesheets, and upcoming joiners and leavers (view only). **Hidden:** documents, bank and PAN, date of birth, address, emergency contacts, and pay. **Approvals, two steps:** the manager approves first, then HR, for leave, timesheets and attendance requests. With no reporting manager: HR alone, one step. A manager's own requests go to their own manager, then HR; nobody approves their own. HR staff's own requests still go to the chosen approver. **My team:** a section on the manager's Home and a team page: who's in today, who's on leave, requests waiting |
| Check-in before joining (20 Nov 2026, confirmed) | Before an employee's joining date, the check-in card on Home stays visible, looking exactly like the normal card (same layout as HR's), with **Check in** switched off, a "Starts" badge, that day's shift, and the bottom bar saying when check-in opens (the joining date). The profile says "Joining" instead of "Joined" until the date arrives. Checking in before the joining date is still refused by the server |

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
| System Admin role | Users, roles and the audit log only; only a System Admin can grant it, or any role that can manage users or roles; at least one must stay active | `app/core/permissions.py` |
| Nobody changes their own roles | Including the System Admin, so nobody can give themselves pay or HR access | `app/services/users.py` |
| Audit log and pay | Anyone without payroll access (the System Admin) sees payroll entries without amounts | `app/api/v1/admin.py` |
| Built-in vs custom roles | The three built-in roles are fixed. Custom roles can be changed any time and deleted when nobody holds them. A custom role can be named approver of HR's requests even if it also has HR access; the only HR person can't be named (nobody could then approve their own) | `app/services/roles.py`, `app/services/approvals.py` |
| Who counts as HR for approvals | Anyone holding the module's "administer and approve" permission (leave, timesheets or attendance). Their requests go to the chosen person | `app/services/approvals.py` |
| Hosting | Docker on Google Cloud Run | Phase 11 |
| Employment types | Full-time, Intern, Contract, Consultant | `EmploymentType` in `app/models/employee.py` |
| Employee self-edit | Mobile, address, emergency contacts (up to 3); everything else HR-only | `SELF_FIELDS` in `app/services/employees.py` |
| HR editing themselves | May edit their own contact details, never their own employment details | `app/services/employees.py` |
| Departments, designations, locations | Start empty; HR adds them. Items in use are switched off, never deleted | Organisation page |
| PAN | Optional; stored encrypted, shown masked (`XXXXX1234X`); full value only for HR and the employee, and every reveal is logged | `app/core/crypto.py` |
| Aadhaar | Not collected until the legal basis is confirmed | — |
| Documents | PDF, JPG or PNG up to 10 MB, checked by file content; removal hides the file but keeps it until a retention rule is set | `MAX_UPLOAD_MB`, `app/services/employees.py` |
| New hires vs existing staff | Adding an employee starts onboarding by default; "Already works here" skips it for current staff | Add employee form |
| Onboarding steps | Date of birth, mobile, address, at least one emergency contact and bank details are needed to submit; gender and PAN optional | `checklist()` in `app/services/onboarding.py` |
| Document types | PAN card, Address proof, Education certificate, Photo, Previous employment letter; all optional until HR marks them required | Onboarding settings |
| Document verification | HR only; every uploaded file must be verified or rejected before activation; rejection needs a reason | `app/services/onboarding.py` |
| Activation | Only after the new hire submits; every required document verified | `activate()` |
| Reminder | One email, 2 days before joining by default, only if onboarding isn't finished; changeable from 30 days before to 60 days after | Onboarding settings |
| HR flag | HR can ask an active employee to complete onboarding again; they get an email and are limited to onboarding screens until HR verifies | Profile, "Ask to complete onboarding" |
| Employee uploads | Employees upload their own documents during onboarding only; afterwards only HR uploads | `app/services/onboarding.py` |
| Bank details | Account number (9 to 18 digits, encrypted, masked), IFSC (checked for format), bank name; editable by HR, or by the employee during onboarding | `app/schemas/employees.py` |
| Nobody reviews themselves | HR can't verify, send back, activate or flag their own onboarding | `app/services/onboarding.py` |
| Exit checklist | Knowledge handover, Return laptop and equipment, Return ID card, Remove system access, Exit interview, Final settlement to payroll; all ticked by HR; copied onto each exit when it is scheduled | Offboarding, Checklist |
| Cut-off | The hourly job completes exits the day after the last working day: sign-in off, sessions ended, marked exited. HR can also complete from the last day itself | `complete_due_exits()` in `app/services/offboarding.py` |
| Resignation date | Must be today or later; the last working day can't be before the joining date | `app/services/offboarding.py` |
| Withdrawing | The employee can withdraw until HR accepts; after that only HR can cancel (with a reason) | `app/services/offboarding.py` |
| Final settlement | The leaver is paid for their days in their last month's payroll run (the exit date prorates it); anything extra, such as leave encashment or a notice-period recovery, is added as a manual item in that run | Payroll run |
| Nobody processes their own exit | HR can resign, but another HR admin accepts and runs the exit | `app/services/offboarding.py` |
| Network check | Check-in and check-out both need an active office network; a VPN counts only if it exits through the office IP | `app/services/attendance.py` |
| Real client address | Taken from the connection; `X-Forwarded-For` is read only from `TRUSTED_PROXIES`, right to left | `TRUSTED_PROXIES`, `app/core/client_ip.py` |
| Late | Check-in more than the shift's grace period (15 minutes) after the start | Shift settings |
| Full day / half day | Time between check-in and check-out, breaks included: weekdays 8 h full, 4 h half; Saturday 4 h full, 2 h half; less is absent | Shift settings |
| Left early | Recorded always, flagged only when HR switches it on (allowance 15 minutes). Can apply to a half or absent day too | Attendance → Settings → Rules |
| Missing check-out | A past day with a check-in and no check-out shows "No check-out" until corrected; no automatic check-out | `app/services/attendance.py` |
| Check-in rules | One check-in a day; check-out can be repeated and the latest counts; nothing before the joining date | `app/services/attendance.py` |
| Work from home / on duty | A request for up to 31 days, from 30 days back to 90 days ahead. Once approved the days count as present even without a check-in, and check-in works from any network | `app/services/attendance.py` |
| Corrections | For today or up to 60 days back; one waiting request per day; approved times replace the recorded ones | `app/services/attendance.py` |
| Approver | HR (attendance admins); HR's own go to the chosen person. Rejecting needs a reason. Nobody approves their own | `can_review()` |
| HR corrections | HR can set or clear any day's times with a note; not their own days | Employee attendance page |
| Statuses | Worked out when read, never stored, so rule changes apply to past days too. A day keeps the shift times it had when first recorded | `build_day()` |
| Leave rules per type | Days a year with yearly or monthly credit, or "HR grants when needed"; pro-rating on joining; carry forward none / all / capped; half days; counting weekly offs and holidays; negative balance; days of backdating; document above N days; employment types | Leave → Leave policy |
| Leave year | January–December by default; HR can change it until leave is taken or a balance adjusted (automatic credits are redone) | Leave → Leave policy |
| Pro-rating | Joining by the 15th earns that month; later, from the next month. Yearly credits rounded to the nearest half day | `ensure_credits()` in `app/services/leave.py` |
| Monthly credit | A twelfth of the yearly days on the first of each month, to two decimals | `ensure_credits()` |
| Year end | Carry forward per type; the rest lapses (shown in history). A negative balance always carries into the next year | `_carry()` |
| Balance | Never stored: the sum of ledger lines (credits, carry forward, lapses, HR adjustments, leave taken, refunds). Waiting requests are "booked" and reduce what's available | `app/services/leave.py` |
| Day count | Days the person's shift works, minus holidays, unless the type counts weekly offs and holidays. Saturday counts as one working day on the General shift | `count_days()` |
| Half days | Morning or afternoon, one date only. Two halves of one day can be separate requests | `app/schemas/leave.py` |
| Leave years | A request can't cross the end of the leave year; apply for each year separately | `_validate()` |
| Leave approver | HR admins; HR's own go to the chosen person. Nobody decides their own. Rejecting needs a reason | `can_review()` |
| Documents | Optional on any leave; when a type needs one above N days, approving without it needs a note explaining why | `decide()` |
| Cancelling leave | Waiting: the employee. Approved, not started: the employee or HR (HR gives a reason); days returned. Started: HR cancels from a chosen date; earlier days stay | `cancel()` |
| HR adjustments | Add or remove days with a reason, in half days; not on their own balance | Employee leave page |
| Leave emails | The approvers (every HR admin, or the chosen person for HR's own) when leave is requested; the employee when it's approved, rejected or cancelled by someone else | `LEAVE_EMAILS` in `app/services/email.py` |
| Leave and attendance | Approved full-day leave shows "On leave" instead of absent. Half-day leave plus at least the half-day hours worked is present; a morning off isn't a late start | `build_day()` in `app/services/attendance.py` |
| Timesheet entries | Hours in 15-minute steps, at most 24 hours a day; a category and a description on every entry, a project optional | `app/schemas/timesheets.py` |
| Timesheet window | Today and up to 30 days back, within the employment dates; not the future | `EDIT_DAYS_BACK` in `app/services/timesheets.py` |
| Timesheet flow | Draft → sent (locked) → approved (final) or sent back with a comment. The employee can recall a sent day before it's decided. HR can reopen an approved day with a reason. Every step is shown as the day's history | `app/services/timesheets.py` |
| Timesheet approver | HR (one day or many at once); HR's own go to the chosen person. Nobody decides their own. Sending back needs a comment. No emails: daily emails would be noise, so waiting days show in the app | `can_review()` |
| Matching attendance | Compared when read, never forced to match. Flagged: hours differ from office time by more than the limit (HR setting, default 60 minutes); time logged with no check-in or no check-out; time logged on a day of full leave. Approved remote days aren't compared | `flag_for()` |
| Missing timesheets | A past day with a check-in (or an approved remote day) and nothing sent is counted as "not sent" | `_rows()` |
| Timesheet reports | Hours sent and approved per person against office time; hours by project and by category (sent and approved days); CSV of every entry | Timesheets → Report |
| Salary components | HR defines each: earning, employer contribution or deduction; worked out as a fixed amount, % of CTC, % of another earning (with an optional cap on the base), % of gross (with an optional gross limit), the rest of the CTC, by gross range, or entered each month; reduced for unpaid days or not; on for everyone or only where switched on per employee | Payroll → Salary components |
| Example structure | Optional, one click when there are no components: Basic 50% of CTC, HRA 40% of Basic, Special allowance = the rest, a manual bonus; employer PF 12% of Basic up to 15,000, employer ESI 3.25% up to 21,000 gross, PF 12%, ESI 0.75%, Telangana PT slabs, manual TDS, all statutory items switched off and marked "confirm with your accountant" | `TEMPLATE` in `app/services/payroll.py` |
| Calculation | Full-month structure first (employer costs that are % of gross are solved exactly so earnings + employer costs = CTC), then the month: prorated earnings plus manual amounts = gross; employer costs and deductions on actual amounts; gross-limit eligibility on the full-month gross. Whole rupees, half up | `app/services/payroll_calc.py` |
| Unpaid days in a run | Approved leave of unpaid types (counted as leave counts them) plus days HR adds; absences only if HR switches that on. Joining and leaving dates prorate the month | `_inputs()` |
| Salary revisions | Dated; a revision can't start inside a finalised month. A mid-month change uses the new salary for the whole month and is flagged (add a manual amount for the difference). An unused revision can be removed | `add_salary()` |
| Payroll run | One per month, for anyone employed that month with a salary (others are listed). HR can recalculate, add manual amounts and extra unpaid days, or hold someone. "Must fix" problems (e.g. deductions above gross) block finalising unless held; "check" ones (e.g. no bank account) don't | `app/services/payroll.py` |
| Finalising | Locks the month, releases a frozen payslip to each person paid and emails them. A never-finalised draft can be deleted | `finalize()` |
| Corrections | Reopen with a reason (latest finalised month first). Released payslips stay until the month is finalised again, which releases a new version marked "corrected" | `reopen()` |
| Payroll access | HR Admin (payroll.read, payroll.manage). Nobody changes their own salary or their own line. Viewing someone's salary is logged; so is downloading the bank file | `app/core/permissions.py` |
| Payroll files | Register CSV (every component as a column) any time; bank-transfer CSV (full account numbers) only once finalised | Run page |
| Training programs | Draft → published (can be assigned) → archived (no new assignments; people already assigned can finish; can be restored). Publishing needs at least one step. A program with anyone assigned can't go back to draft or be deleted | `update_program()` |
| Training steps | Document (PDF, Word, Excel, PowerPoint, JPG or PNG, checked by content, up to 10 MB), link (http/https) or text. Reorderable. Adding a step to a published training adds it for everyone still going; removing one completes anyone who has ticked all the rest. Completed training is never reopened | `app/services/training.py` |
| Training assignment | Only active employees; a department means its active members at that moment (later joiners to the department aren't added automatically). Anyone who already has it is skipped. Due date: the one HR picks, else the training's "days to finish" from the day assigned, else none. One email per person per assignment | `assign()` |
| New joiners | Published trainings marked "for new joiners" are assigned when HR completes onboarding. Employees added as existing staff (skipping onboarding) aren't treated as new joiners; HR assigns those by hand. Marking a training for new joiners later doesn't reach people already onboarded | `assign_new_joiner()` |
| Training completion | Complete when every step is ticked (by the employee), or when HR marks it complete with a note (not for themselves). HR can remove an unfinished assignment; finished ones stay on record | `tick()`, `complete()` |
| Training access | HR manages and tracks training. Employees see only their own, and files only of trainings assigned to them | `app/api/v1/training.py` |
| Dashboard parts | Each part follows the viewer's permissions: waiting requests per module they approve, people (employee records), attendance today, onboarding and exits, training, payroll (pay access). A custom role with the dashboard sees only the parts its permissions cover. Worked out when asked; refreshed every minute while open | `app/services/dashboard.py` |
| Dashboard numbers | Active = employed now; "have left" counts everyone who has ever left. Headcount per month = employed at the month's end (today for this month). The payroll month due is the last full calendar month. Attendance "expected" excludes people on leave | `app/services/dashboard.py` |
| Unsent timesheets | Past days in the 30-day fill-in window when the person was at work (checked in, or an approved remote day), not on leave, with nothing sent | `unsent_timesheets()` |
| Turned-away attempts | Every refused check-in is logged with its address; HR sees the last 7 days to spot a changed office IP | Attendance → Settings |

## Open

| Topic | Needed by |
| --- | --- |
| Whether Aadhaar is collected, and on what legal basis | Before go-live |
| The new static IP address from ACT, to be entered by HR | Before go-live |
| Should "left early" be flagged? (switched off until decided) | Any time |
| Email notifications for attendance requests (today they show in the app only) | Any time |
| Leave types and their rules (HR enters them in the app; check against the Telangana Shops and Establishments Act) | Before go-live |
| Should a Saturday (half-day shift) count as a half day of leave? Today it counts as one day | Any time |
| Statutory rates and which apply (PF, ESI, PT, TDS): confirm with your accountant, then switch them on | Before the first payroll |
| Salary component structure and proportions (the example is only a starting point) | Before the first payroll |
| What the trainings contain (HR adds them in the app when decided) | Any time |
| Training reminders before the due date (today: one email on assignment, overdue shown in the app) | Any time |
| The System Admin's own record: if they're also a member of staff, another System Admin gives their account the Employee role too (for their own leave, attendance and payslips); until then they're left out of HR's lists | Before go-live |
| Leave encashment, overtime, reimbursements, advances | When needed (manual items cover them for now) |
