# YUVA HRMS: progress log

What changed each day, in plain words. Built from the project's Git history (every change is a commit),
so dates and items match what was actually done. Days with no changes aren't listed. Newest first.

Status: everything below is in `main`.

Why each decision was made is in [DECISIONS.md](DECISIONS.md); what the system does today is in [FEATURES.md](FEATURES.md).

---

## Thu 24 Dec 2026

- **Documentation brought up to date:** DECISIONS.md (the Director's policies and the 18, 20 and 21 Dec decisions, P17-01 to P17-42, plus the gaps against PA3, PA4, PA8 and PA9), BUSINESS_RULES.md (rules for each module as built, Reimbursements 7.7, Training 13), FEATURES.md and this log.

## Mon 21 Dec 2026

- **Payroll, Part D of the 17 Dec payroll policy** (`Rizwana/payroll`, merged `b15b92c`): Finance (`payroll.verify`) and Director (`payroll.approve`) permissions; run steps draft → sent for verification (locked) → verified → approved → paid, with return to HR; three different people prepare, verify and approve; payslips and their emails only once paid; bank file from approval; reopening a paid run needs Finance or the Director; salary changes need the Director's approval; "Not paid through payroll"; unpaid days on working days; late attendance and leave corrections carried into the next open run as adjustments. Review fix: only adjustments in a run's lines are settled when it is paid, and a run that changed since it was calculated can't be sent ("Recalculate first").
- **Reimbursements, Part E** (`Rizwana/reimbursements`, merged `ad843f6`): claims with bills; the active manager approves (HR when there's none), then Finance verifies and pays through payroll or separately; lists for employees, managers, Finance and HR, with a CSV. Review fixes: only the active manager can approve when there is one; claims are marked paid only if they were in the paid run's lines.
- **Training, Part F** (`Rizwana/training`, merged `a28477d`): mandatory courses, quiz steps with pass mark and attempts, overdue reminder and escalation, HR due-date change, retake and Director escalation, evidence needed to mark complete, manager recommendations, refreshers, and the HR screens for them. Review fixes: escalation uses the active-manager check; evidence must be PDF, JPG or PNG.
- Database migrations 0041–0052; schema doc regenerated.
- Test fix: the attendance approvals test uses last week's Monday and Tuesday, so it passes on Mondays (`860a881`).

## Sun 20 Dec 2026

- **Leave, Part B of the 17 Dec policies** (`Rizwana/leave`, merged `013d099`): quarterly credit with joiner rule; switching a type's credit method now or from the next leave year; the manager alone approves ordinary leave; exceptions (beyond the balance, backdated) go to the manager then HR, with the extra days as Leave Without Pay; minimum notice per type; the manager can cancel approved leave. Review fixes: unpaid days counted by date across months, partial cancel removes unpaid days first, HR's waiting counter counts only what HR must decide.
- **Timesheets, Part C** (`Rizwana/timesheets`, merged `b9ad6a5`): monthly timesheet from January 2027 built from attendance, daily activities, submission by the 3rd working day, manager then HR approval with return, deadline reminder and late list, HR reopen, payroll check for unapproved months, reports; a leaver's final month due by their last working day. Review fixes: no activities for future dates; another team's manager gets "not found".
- The Director's four approved policies added in `docs/policies/`; `AGENTS.md` now requires every business rule to match them (`afa32f4`).
- Schema doc regenerated for migrations 0036–0040; date-dependent tests fixed for Sundays and for the hours after midnight India time.

## Fri 18 Dec 2026

- **Attendance, Part A of the 17 Dec policies** (`Rizwana/attendance`, merged `2e41cab`): Saturday a full working day; corrections locked once the timesheet is approved; HR chooses who approves attendance requests; absent days deducted only after the correction deadline.
- **Standing rules for every task:** `AGENTS.md` and `CLAUDE.md` (`eda3b67`).

## Tue 15 Dec 2026

- **Attendance and payroll rules of 12 Dec** (`Rizwana/attendance`, merged `454a5c3`): General shift with 30-minute grace and 9-hour weekdays; overtime, and late marks covered by full hours; monthly late-mark penalty; absent days unpaid by default with HR removal and a reason; parallel approvers for attendance requests with emails; corrections limited to the current or previous month; work from home switched off by default, Client site (was On duty) one day per request; optional supporting file on requests.
- **Document requests** (`93b0cb6`): HR deletes or requests documents, the employee uploads, HR verifies; HR views documents in the app only.
- **"Ask to complete onboarding" removed** (`d2c18b2`).

## Mon 14 Dec 2026

- **Safety net for local data** (`4232679`): tests refuse to run unless the database name ends in `_test`; Docker volumes are external so `docker compose down -v` can't delete them; README backup and restore steps.

## Sat 12 Dec 2026

- **Offboarding changes from the Director's decisions** (`Rizwana/feature`, merged `ca587bc`): managers and HR accept resignations; 60-day notice period with buy-out; withdrawal request after acceptance; absconding exit type with a 7-day absence flag; 8-item checklist with owners and files; separate relieving and experience letters with the Director's signature; email on acceptance; final settlement due in 60 days with an HR Home alert; rehire of former employees with an eligibility check, always through onboarding.

## Fri 11 Dec 2026

- Fixed extra scrollbars on drawers and dialogs (`afd3b1f`).

## Sat 5 Dec 2026

- **HR invite reminder and new invite (branch `claude/invite-reminder`, on top of `Rizwana/feature`):**
  - `POST /api/v1/onboarding/{id}/invite-reminder` (`onboarding.manage`): emails a reminder with no password; refused (409) once signed in, after the 72 hours, or when the invite email failed. Audit action `user.invite_reminder.sent`.
  - Invite state (`invite`) on the employee detail and onboarding view, for HR only.
  - Profile and onboarding page: Send a reminder / Send a new invite, with a confirm dialog before replacing a password that still works. Works for "Already works here" staff too.
  - Failed invite emails listed on HR's Home; removed from the System Admin's Home. "Users" link there renamed "User access".
  - Tests: `backend/tests/test_invites.py` (5), `frontend/src/features/onboarding/InviteActions.test.tsx` (4).

## Thu 26 Nov 2026

- **System Admin portal: removed user creation and resend-invite; Users renamed to User access (branch `Rizwana/feature`):**
  - Deleted `POST /api/v1/users` and `POST /api/v1/users/{user_id}/resend-invite` from `backend/app/api/v1/admin.py` (kept `user_service.create_user` and `user_service.resend_invite` for HR's Add employee, onboarding resend-invite, and seed).
  - Renamed the Users page and sidebar link to **User access** (`/admin/users` unchanged), removed the Add user button/drawer, `?new=1` handling, Resend invite action, Ctrl K "Add a user" shortcut, and `createUser`/`resendInvite` API helpers; updated EmployeesPage empty-state wording.
  - Updated `backend/tests/test_admin.py` to verify `POST /api/v1/users` and `POST /api/v1/users/{id}/resend-invite` are refused for System Admin and custom `users.write` roles, while HR's Add employee with roles and onboarding resend-invite continue working end to end.
- **In-app notifications (branch `Rizwana/feature`):**
  - Added `notifications` table (migration `0016_notifications.py`), backend module (`models/notification.py`, `schemas/notifications.py`, `services/notifications.py`, `api/v1/notifications.py`), and 90-day retention pruning in the hourly background job.
  - Hooked notifications (in the same DB transaction, without changing existing emails) into Group A events (leave requested/manager-approved/waiting-HR/decided/cancelled, payslips finalised/corrected in one bulk insert, training assigned, onboarding updates), Group B events (timesheet decisions, attendance request decisions, resignation accepted/cancelled), and Group C events (attendance requests raised, resignations submitted, onboardings/signed offers submitted; daily timesheets excluded).
  - Added top-bar notification bell with unread count badge (`9+` above 9), keyboard-accessible dropdown panel (latest 20, full-width on phones), clickable pop-up toasts for new notifications arriving during an active session, and `/notifications` page (50 per page with Load more and Unread only filter).
  - Added backend tests (`tests/test_notifications.py`) covering service rules, transaction rollback, 90-day pruning, per-user isolation (404 on other users' notifications), and domain events; regenerated `docs/DATABASE_SCHEMA.md`.

## Wed 25 Nov 2026

- **Leave rules (owner decisions of 25 Nov):**
  - Monthly credit: nothing in the month someone joins, the first credit on the 1st of the next month; a monthly credit never
    stacks on a full yearly credit already posted for the year.
  - Checking in on a day of approved full-day leave gives that day back (refund line, day counts as worked; attendance and
    payroll follow). Half-day leave is not refunded automatically.
  - After HR approves, the employee can no longer cancel; HR can, at any time, with a reason. A waiting request can still be
    withdrawn by the employee.
  - Wording: credits read "Monthly credit · Dec 2026" (no yearly or pro-rated text), the card says "1.5 a month", and an approved
    leave's ledger line says "Leave booked".
  - Fixes: HR's "Waiting for a decision" and the Requests count now include requests the manager approved; the attendance calendar
    shows manager-approved leave as waiting.
- **Security review** of the whole app (checklist in the go-live task): no high-severity findings; 3 medium and 4 low.
- **Fixed from it** (all tests passed):
  - sign-in and Forgot password limited per network address, so nobody can lock everyone out or try passwords on every account
  - an unknown Employee ID answers exactly like a real one
  - signing out cancels the sign-in token at once
  - CSV exports are safe to open in Excel (text starting with = no longer runs as a formula)
  - oversized uploads refused before they're read; the API sends Content-Security-Policy (and HSTS over HTTPS)
- **Managers no longer see a team member's personal email** (only HR and the person do); work email and mobile stay.
- **Frontend tests:** the screens now have automated tests too.
  - Quick tests (`npm test`, 34): the form checks for mobile, PAN, bank account and IFSC, and the new hire's onboarding
    form (required fields, saved PAN masked, nothing lost between steps). They run in GitHub's checks on every push.
  - Browser tests (`npx playwright test`, 4 flows in Chrome): sign in, new-hire onboarding, leave applied and approved
    with the balance going down, and a timesheet sent and approved. Run by hand against the local app; see
    `frontend/e2e/README.md`. Test accounts are named "E2E …".

## Tue 24 Nov 2026

- **Real email through Microsoft 365:** emails go out as **YUVA HR <hr@yuva-ai.com>**. The HRMS signs in to Microsoft
  with the YUVA HRMS Mailer app and a short-lived token instead of a password (Microsoft switches password sign-in
  off by default from the end of December 2026). The app may send only from hr@yuva-ai.com.
  - Microsoft setup by the admin (20–24 Nov): SMTP on for the mailbox, the app in Entra with send permission,
    access to hr@ only, and DKIM and DMARC for yuva-ai.com so emails don't go to spam
  - the test email command explains Microsoft's errors in plain words (wrong or expired secret, SMTP switched off,
    missing permission)
  - the client secret expires after 24 months and must be renewed before then
  - tested for real: the test email arrived in a Gmail inbox (not spam) from YUVA HR <hr@yuva-ai.com>
- Emails: the footer now says "For any questions, please contact HR." instead of "Please don't reply to it", which
  clashed with the relieving letter; the sender name is **YUVA HR**.
- **Merged into main:** Rizwana's onboarding form fixes (all tests passed on the combined code):
  - moving between steps saves what was typed first, so nothing is lost; saved PAN and bank account show masked
  - required fields marked with \* on every step, and Save and continue stays on the step until they're filled
  - PAN stops at 10 characters in capitals; mobile numbers are 10 digits starting 6–9 everywhere (+91 or 0 in front
    is removed); bank account is digits only (9–18) with a Re-enter account number box; IFSC stops at 11 characters
- Fixed: typing a mobile number with +91 in front, key by key, kept "91" as its first digits.
- Timesheets: more than 24 hours in a day now says "A day can't have more than 24 hours."
- Swagger (developer API page, not in production): the Authorize button works with a sign-in token.

## Mon 23 Nov 2026

- **Merged into main:** the Manager role and two-step approvals (Rizwana's branch), after fixing code-style errors and an
  out-of-date test (all tests passed on the combined code).
- Developer setup: the database port on your own computer is 5432 unless you set `DB_PORT` in a git-ignored `.env`
  next to `docker-compose.yml`.
- **HR chooses a new hire's roles:** a Role section in Add employee (Employee by default; any role except System Admin),
  and Change role on the onboarding page until onboarding is complete; after that, only the System Admin can.
  Strong roles HR gives (for example HR Admin) show on the System Admin's Home until they click Looks right.

## Sat 21 Nov 2026

- **Merged into main:** the new Employee Home (all tests passed on the combined code).
- Employee Home: the Getting started card highlights open training, with each training's due date, steps done and a
  Start/Continue button.
- **Manager role reviewed** on Rizwana's branch (`Rizwana/feature`, not merged): it follows the agreed rules, but needs a
  few fixes before merging (no new tests yet, one existing test to update, code-style errors, a small migration mismatch).

## Fri 20 Nov 2026

- **Employee Home:** This week (each day's attendance and timesheet), My requests, a fuller Leave card, and an organised
  two-column layout; before joining, a Getting started card.
- **Manager role and two-step approvals built (branch `preview/manager-role`):**
  - Built-in `manager` role added with `team.read`, `team.approve`, `team.manage` and self-service permissions.
  - Reporting manager relationship added to employees; HR assigns managers; employees cannot self-manage.
  - Team management: managers can add and remove active direct reports (`team.manage`), audited with change history.
  - Two-step approvals: leave, timesheets, and attendance requests from employees with a manager go to the manager first (status moves to `manager_approved`, "Waiting for HR"). Once manager-approved, HR gives final approval. If an employee has no manager, HR decides alone in one step. HR can step in to decide requests waiting on a manager.
  - Server-enforced data privacy: direct reports' sensitive fields (documents, bank details, PAN, DOB, address, emergency contacts, pay, training progress) are hidden from managers.
  - UI screens: added `Team` module (`/team`, `/team/approvals`, `/team/attendance`, `/team/leave`, `/team/timesheets`), Manager Home widget, reporting manager selector in profile, and manager filter in HR directory.
  - Alembic migration `0014_manager_role.py` created and applied.
- **Database schema document:** all 43 tables and 23 enum types, generated straight from the live database so it's exact
  (docs/DATABASE_SCHEMA.md).
- **Merged into main:** the relieving and experience letter (all tests passed on the combined code).
- **Before joining:** the check-in card stays visible on Home with Check in switched off, saying when it opens; the profile
  says "Joining" until the date.

## Thu 19 Nov 2026

- **Onboarding: offer letter step.** After HR verifies a new hire's details and documents, HR releases the offer letter
  (name and date filled in), emailed as a PDF. The new hire signs it digitally and uploads it; HR approves it and only then
  is the account active. Until then the account is temporary and locked.
- Onboarding fixes and polish:
  - the Signed offer and Offer sent tabs failed to load (fixed)
  - HR views the offer letter, signed copy and every document inside the page, without downloading
  - the In progress tab was removed
- **My Space (HR portal):** HR's own pages (profile, attendance, leave, timesheets, payslips, training) moved into one
  module right after Home, with an overview holding HR's check-in and own cards. Other modules keep only the pages for
  managing everyone.
- **Merged into main:** the System Admin Home, the offer letter step and My Space, tested together (all tests passed).
  GitHub's automatic check, failing since 16 Nov on code style, was fixed and passes again.
- **Offboarding: relieving and experience letter** (merged into main on 20 Nov). One combined letter, released by HR by hand from the last
  working day; emailed to the leaver's personal email as a PDF and kept in their documents. Preview, Email again,
  Reissue, and a Letter to send tab.
- Docs: Features updated; decision log corrected (resigning is in the profile's Actions menu).

## Wed 18 Nov 2026

- **System Admin Home redesigned around access:**
  - Needs your attention: leavers who can still sign in, HR's requests, locked accounts, failed invites,
    people not signed in yet
  - Access review: who holds which role and strong powers, with a Switch off button for leavers
  - Sign-ins: wrong passwords per account, never signed in, no sign-in for 30+ days
- Recent activity removed from Home (it's in the Audit log); HR's requests became a tile at the top.

## Tue 17 Nov 2026

- Home: indigo icon tiles made stronger so they no longer look grey next to the orange and teal ones.

## Mon 16 Nov 2026

- **Leavers are switched off at their next request**, not only by the hourly job (a leaver could stay signed in while
  the computer slept).
- Greeting: the typing caret stays on the line and disappears when typing ends.
- **Home in YUVA colours:**
  - tinted section icons and an attendance split bar
  - highlighted counts and numbers that count up
  - a network motif and a gradient headcount chart
- Your own picture shows a profile icon instead of your initials.

## Sat 14 Nov 2026

- **Email:** a private settings file for a real email account (kept out of Git), and a command to send a test email.

## Fri 13 Nov 2026

- Docs: features at a glance, and the technical overview (tech stack).
- Shift form: "same hours for every working day" quick fill; fields aligned.
- Holidays: clearer message for a duplicate date, and the list jumps to that year.
- Leave types: the short code was removed; HR no longer enters or sees it.
- Form errors now name the field, e.g. "Personal email: This is required."
- **Home layout:** today's attendance on top for everyone; quick actions removed for all roles; cards spread out when
  nothing is waiting.

## Thu 12 Nov 2026

- **YUVA branding:**
  - Employee ID badge and Home banner
  - the real YUVA logo on sign-in, in the menu and as the favicon (the Y on a white circle, as on yuva-ai.com)
  - branded emails and payslips
- Light theme only (dark mode removed).
- Sign-in page fits the screen and shows sign-in help.
- Add employee: mobile is required; work location removed everywhere; the legal company name
  (YUVA Intelli AI Solutions Pvt Ltd) on payslips, emails and sign-in.
- Pop-ups: soft shadow with a faint YUVA-orange glow.
- Employee menu: "My" dropped except on My profile.
- Background wash from yuva-ai.com on every page.
- Home: typewriter greeting, once per sign-in.
- **Leave approval** shows the balance before and after, who else is away, and the days not counted.
- **Phones:** bottom tab bar (Home, Attendance, Leave, Payslips, More).
- Home: today first, then what's waiting; balances, next holiday and pay on the right.

## Wed 11 Nov 2026

- **Roles rework:** System Admin, HR Admin and Employee; HR approves everything; no Manager role.
- Project brief (v2) updated to match the confirmed decisions.
- **Phase 10: dashboards.**
- Menu: modules with their pages, opening on hover.
- Decision recorded: office static IP being bought from ACT.
- YUVA brand colours (indigo, orange accent) and the Outfit and Inter fonts.
- UI review:
  - activity in plain words
  - phone layouts
  - an Actions menu on profiles
  - one date picker everywhere
- Developer setup: the web app picks up file changes under Docker on Windows.

## Tue 10 Nov 2026

- **Phase 6: leave.**
- **Phase 7: timesheets.**
- **Phase 8: payroll.**
- **Phase 9: internal training.**

## Fri 6 Nov 2026

- **Phase 5: attendance** (office-network check-in, shifts, holidays, requests).

## Thu 5 Nov 2026

- **Phase 2: employee database.**
- **Phase 3: onboarding.**
- **Phase 4: offboarding.**

## Wed 4 Nov 2026

- **Phase 1: foundation:** sign-in, roles and permissions, audit log, email, and the app shell.
- Fixed an API start-up crash.
- First interface redesign, with a light/dark theme switch (dark mode was later removed, on 12 Nov).

---

Not done yet: **Phase 11, production readiness** (hosting, backups, monitoring, security review; real email works since 24 Nov),
waiting on the hosting decision.
Also not built: HR approval, carry-forward and the employee view for late-correction adjustments (PA3, PA4, PA8, PA9; see DECISIONS.md).
