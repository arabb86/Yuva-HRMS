# YUVA HRMS: business rules

> **Status: on `main`, updated 24 Dec 2026** for the Director's policies of 17 Dec 2026 and everything built from them up to 21 Dec 2026.

What the system is meant to do, as approved by YUVA, in one place. It describes behaviour, not screens or history:

- **Why and when** a rule was decided: [DECISIONS.md](DECISIONS.md) (the central decision history).
- **What each screen looks like**: [FEATURES.md](FEATURES.md).
- **How it is built**: [TECH_STACK.md](TECH_STACK.md) and [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md).

Where this file and the code disagree, the code is wrong or the rule is not yet decided. Implemented behaviour is never treated as approved.

---

## 0. Conventions and glossary

### Status of a rule

| Status | Meaning |
| --- | --- |
| **APPROVED** | YUVA decided it. Recorded as "Confirmed" in DECISIONS.md, or by a decision ID (D1–D10, PA1–PA10), or by a named owner decision. |
| **PROPOSED** | A recommendation, or a default the system uses today, that YUVA has not confirmed. Configurable where the code allows. |
| **PENDING** | A question nobody has answered. No answer is assumed. Each one is listed in section 11. |
| **SUPERSEDED** | Replaced by a later decision. Listed in section 12, with what replaced it. |

A rule that is only partly decided is split into rows, one per status. A split row keeps its ID with a letter added (BR-AT-11a, BR-AT-11b). Items that could not be checked against their original source are listed in section 11 as UV items. UV is not a status: it marks something the owner still has to confirm, and nothing in it is treated as approved.

### How to read a row

Each row has an ID (`BR-LV-01`: area and number), the rule in plain words, its status and its source.

Sources are written as: a decision ID (`D1`, `PA3`, `P17-05`); a Director policy and section (`POL-001 §5`, policies in [policies/](policies/README.md)); `DEC: <row title> (<date>)` for an existing row in DECISIONS.md; or `Proj: <document>` for a supporting document in the Claude Project that is not yet in DECISIONS.md. Where a row title appears twice in DECISIONS.md, the area is added in brackets.

**Proposed technical solutions** are kept apart from business rules, in their own labelled blocks. They describe how a rule might be built, and are never approvals of the rule.

### Glossary

| Term | Meaning |
| --- | --- |
| **HR-level approver** | Anyone holding the module's administer-and-approve permission: `leave.manage`, `timesheets.manage` or `attendance.manage`. Includes custom roles such as CEO or CTO. |
| **Reporting manager** | The one person (at most) HR sets on an employee's profile. Must be an active employee with the Manager role. |
| **Reporting scope** | The direct reports of a manager. A manager sees and acts only inside it. |
| **Designated approver** | The person the System Admin chooses to decide HR employees' own requests. |
| **Post-approval action** | A change to an already approved record: cancel, shorten, correct, reverse or reopen. Not an approval stage. |
| **Finalised period** | Before 20 Dec 2026: a payroll month HR had finalised. Now read it as a **locked** run (sent for verification or later); payslips are released only when it is **paid** (BR-PY-48 to BR-PY-52). |
| **Locked run** | A payroll run from "Send for verification" onwards (`submitted`, `verified`, `approved`, `paid`). Its numbers can't change. |
| **Finance / Director** | Whoever holds `payroll.verify` / `payroll.approve` through a custom role (BR-RL-18). |
| **Historical correction** | An approved leave or attendance correction that affects a finalised period. |
| **Adjustment** | The calculated money difference of a historical correction, carried into a later payroll cycle. |
| **System Admin** | The role this document and the code call System Admin. The original brief calls it Super Admin (see HK-08). |

---

## 1. Leave

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-LV-01 | HR adds leave types and sets each type's rules in the app. Nothing is preset. | APPROVED | DEC: Leave policy (10 Nov) |
| BR-LV-02 | A type's rules cover: days a year with yearly or monthly credit, or "HR grants when needed"; pro-rating on joining; carry forward none, all or capped; half days; whether weekly offs and holidays count; whether the balance may go negative; days of backdating; a document required above N days; which employment types it applies to. | PROPOSED | DEC: Leave rules per type |
| BR-LV-03 | Apart from Sick Leave (BR-LV-04), the actual leave types and their values are for the company to decide, checked against the Telangana Shops and Establishments Act. | PENDING | DEC Open: Leave types and their rules (OD-10) |
| BR-LV-04 | Sick Leave credit is monthly: 1.5 days a month, 18 a year, posted on the 1st and never twice for the same month. HR must switch the type to monthly in Leave policy. Until 31 Dec 2026 only; replaced by BR-LV-29 from 1 Jan 2027. | SUPERSEDED | Proj: Leave rules 25 Nov, Confirmed rules 1 (heading, first and last bullets) |
| BR-LV-05 | (Monthly credit, which no YUVA type uses from 1 Jan 2027; see BR-LV-30 for quarterly.) For monthly credit: a new joiner gets no credit in the joining month (credit starts on the 1st of the next month); earlier months are not backfilled; a monthly credit never stacks on a full yearly credit already posted for that leave year. | APPROVED | Proj: Leave rules 25 Nov, Confirmed rules 1 (third to fifth bullets) |
| BR-LV-06 | For yearly credit: joining by the 15th earns that month, later joiners start from the next month; yearly credits round to the nearest half day. Monthly credit is a twelfth of the yearly days, to two decimals. (BR-LV-05 and BR-LV-06 are for different credit methods.) | PROPOSED | DEC: Pro-rating; Monthly credit |
| BR-LV-07 | The leave year is January to December by default. HR can change it until leave is taken or a balance adjusted. | PROPOSED | DEC: Leave year |
| BR-LV-08 | Carry forward at year end is chosen by HR per leave type: none, all or capped. | APPROVED | Proj: Leave rules 25 Nov, Confirmed rules 2 |
| BR-LV-09 | What isn't carried forward lapses and is shown in history. A negative balance always carries into the next year. | PROPOSED | DEC: Year end |
| BR-LV-10 | A balance is never stored. It is the sum of ledger lines: credits, carry forward, lapses, HR adjustments, leave booked and refunds. Waiting requests are held and reduce what is available. | PROPOSED | DEC: Balance |
| BR-LV-11 | Days counted are the days the person's shift works, minus holidays, unless the type counts weekly offs and holidays. | PROPOSED | DEC: Day count |
| BR-LV-12 | Whether a Saturday (a half-day shift) counts as a half day of leave. Today it counts as one day. | PENDING | DEC Open (OD-09) |
| BR-LV-13 | Half days are morning or afternoon, on one date only. A request cannot cross the end of the leave year. | PROPOSED | DEC: Half days; Leave years |
| BR-LV-14 | The approver sees, beside each waiting request: the balance free now and left if approved (flagged when not enough); other staff away on those days, approved or waiting; and the weekly offs and holidays inside the dates that are not counted. | APPROVED | DEC: Leave approval (12 Nov) |
| BR-LV-15 | A document is optional on any leave. | PROPOSED | DEC: Documents (leave) |
| BR-LV-16 | When a leave type requires a document, a request without one may be approved only by an explicit document waiver with a written justification (BR-LV-17). Approving with a plain note, as before, no longer counts. | APPROVED | D10 |
| BR-LV-17 | The reporting manager (in scope) and an HR-level approver have equal authority to waive a required document. The justification is mandatory and is recorded as the audit event `leave.document_waived` (section 9). HR has a report of waivers. The waiver never bypasses any other validation. | APPROVED | D10 |
| BR-LV-18 | An employee can withdraw a leave request while it is waiting for a decision, and only then. | APPROVED | Proj: Leave rules 25 Nov, Confirmed rules 4 (Employee bullet) |
| BR-LV-19a | An employee cannot cancel leave once HR has approved it. | APPROVED | Proj: Leave rules 25 Nov, Confirmed rules 4 (Employee bullet) |
| BR-LV-19b | Whether the same applies once the reporting manager has approved, now that either approver can decide (D1). The source says "once HR has approved" and predates D1. Not confirmed. | PENDING | Proj: Leave rules 25 Nov, Confirmed rules 4; D1 (OD-37) |
| BR-LV-20 | HR can cancel an approved leave at any time, including after the leave date, with a reason. The days are refunded, and leave under way is cancelled from a chosen date. The reporting manager (in scope) can also cancel or shorten approved leave (BR-PO-02). | APPROVED | Proj: Leave rules 25 Nov, Confirmed rules 4 (HR bullet) for HR; D9 for the reporting manager and for shortening |
| BR-LV-21 | If an employee checks in on a day of approved full-day leave, the day counts as worked. The leave day is restored by a refund. A leave that covered only that day ends as cancelled; a longer leave loses just that day. | APPROVED | Proj: Leave rules 25 Nov, Confirmed rules 3 (first two bullets) |
| BR-LV-22 | Half-day leave is not refunded when the person checks in, because someone on half-day leave is expected to work the other half. | APPROVED | Proj: Leave rules 25 Nov, Confirmed rules 3 (third bullet) |
| BR-LV-23 | Approved full-day leave shows as "On leave", not absent. Half-day leave plus at least the half-day hours worked counts as present, and a morning off is not a late start. | PROPOSED | DEC: Leave and attendance |
| BR-LV-24 | HR can add or remove leave days on someone's balance, in half days, with a reason. Not on their own balance. | PROPOSED | DEC: HR adjustments |
| BR-LV-25 | Approved leave of unpaid types reduces pay in the payroll run (see BR-PY-11). | PROPOSED | DEC: Unpaid days in a run |
| BR-LV-26 | Whether half-day leave is ever refunded automatically: never, or 0.5 at check-out if a full shift was worked. | PENDING | Proj: Leave rules 25 Nov, Still open (first bullet) (OD-06) |
| BR-LV-27 | When a type is switched from yearly to monthly credit part-way through a year, whether a partial yearly credit (someone who joined mid-year) is guarded against stacking. Full yearly credits are guarded. | PENDING | Proj: Leave rules 25 Nov, Still open (second bullet) (OD-07) |
| BR-LV-28 | Approving a leave for today after the person has already checked in does not refund the day. Whether that is acceptable is undecided. | PENDING | Proj: Leave rules 25 Nov, Still open (third bullet) (OD-08) |
| BR-LV-29 | From 1 Jan 2027 Sick Leave and Casual Leave (12 days a year each) are credited quarterly: 3 days on 1 Jan, 1 Apr, 1 Jul and 1 Oct, posted once per quarter. December 2026 stays on the old rule. | APPROVED | POL-001 §5; P17-05 |
| BR-LV-30 | A new joiner gets 1 day per month left in the joining quarter (for a 12-day type), counting the joining month only if they join by the 15th. | APPROVED | P17-05 (18 Dec) |
| BR-LV-31 | When HR changes a type's credit method, HR chooses whether it applies now or from the next leave year; from the next year, this year's credits stay. | APPROVED | P17-06 |
| BR-LV-32 | Ordinary leave is approved by the reporting manager alone, and that decision is final. With no active manager, HR decides. HR can still step in on a waiting request. HR's own leave goes to the designated approver. | APPROVED | POL-001 §9; P17-07 |
| BR-LV-33 | An exception (more days than available, or starting before today) is no longer refused for low balance: the manager approves first, then HR decides. The type's limit on backdating still applies. | APPROVED | POL-001 §9; P17-08 |
| BR-LV-34 | On HR's approval of an exception, the balance covers the first days and the rest becomes Leave Without Pay, unpaid in payroll. The balance never goes below zero. The unpaid days are the last days of the leave, counted by date in each month's payroll; a partial cancel removes unpaid days before paid ones. | APPROVED | POL-001 §4; P17-08 |
| BR-LV-35 | Each type has a minimum notice ("Apply at least N days before"): Casual Leave 1 day, Sick Leave 0. Breaking it is refused. | APPROVED | POL-001 §7, §9; P17-09 |
| BR-LV-36 | The reporting manager can cancel a direct report's approved leave with a reason, as HR can (leave under way from a chosen date); the days come back and the employee is notified. | APPROVED | POL-001 §11; P17-10 |
| BR-LV-37 | HR's count of leave waiting for a decision includes only requests HR must decide. | APPROVED | P17-11 |
| BR-LV-38 | An approved leave change (cancel, shorten) for a month whose payroll is locked doesn't change that run; the pay difference goes into the next open run (BR-PY-53). | APPROVED | P17-24 |
| BR-LV-39 | Statutory earned leave, maternity leave days and eligibility, and leave encashment at separation wait for the company's CA or lawyer. | PENDING | POL-001 §4, §8, §12 (OD-38) |

---

## 2. Attendance

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-AT-01 | Check-in is allowed only from an approved office network. | APPROVED | DEC: Attendance (4–5 Nov) |
| BR-AT-02 | HR maintains the office network values. The ACT public addresses are the starting values; HR enters the new static IP when it arrives and switches the old one off. | APPROVED | DEC: Office network (11 Nov) |
| BR-AT-03 | Waiting on ACT: the static IP address has not been received. This is an outside dependency, not a decision. | PENDING | DEC Open (OD-13) |
| BR-AT-04 | Check-in and check-out both need an active office network. A VPN counts only if it exits through the office IP. | PROPOSED | DEC: Network check |
| BR-AT-05 | General shift: Monday to Friday 10:00 am – 7:00 pm, Saturday 10:00 am – 2:00 pm (half day), Sunday weekly off. Saturday replaced by BR-AT-20. | SUPERSEDED | DEC: General shift |
| BR-AT-06 | HR can create other shifts and assign one to any employee. Everyone else follows the default. | APPROVED | DEC: Other shifts |
| BR-AT-07 | HR adds and removes holidays. None are preset. | APPROVED | DEC: Holidays |
| BR-AT-08 | Before an employee's joining date check-in is switched off; it opens on the joining date. | APPROVED | DEC: Check-in before joining (20 Nov) |
| BR-AT-09 | Late means checking in more than the shift's grace period after the start (30 minutes by default on General shift; updated 12 Dec 2026). If the day still reaches full-day hours, the late mark is cancelled ("Late, covered"). | APPROVED | DEC: Late |
| BR-AT-09a | Overtime is time worked beyond the day's full-day hours, recorded per day and as a monthly total in the attendance report (12 Dec 2026). | APPROVED | DEC: Overtime |
| BR-AT-09b | Every 3 counted late marks in a month add half an unpaid day in the monthly payroll run (covered late marks do not count). Applies only on calculate/recalculate; finalised runs do not change (12 Dec 2026). | APPROVED | DEC: Late-mark penalty |
| BR-AT-09c | Absent days with no leave are unpaid by default (`absent_as_unpaid = True`), but only once the employee could correct them (BR-AT-23). Before sending the run for verification, HR (with pay access, not on their own pay) can remove auto-counted unpaid days for one person with a reason; recorded in the audit log (12 Dec 2026). | APPROVED | DEC: Absent days unpaid |
| BR-AT-10 | Full day and half day follow the time between check-in and check-out, breaks included: weekdays 9 h (updated 12 Dec 2026) and 4 h, Saturday 4 h and 2 h. Less is absent. | APPROVED | DEC: Full day / half day |
| BR-AT-11a | Leaving early is always recorded. It is flagged only when HR switches that on (allowance 15 minutes). | PROPOSED | DEC: Left early |
| BR-AT-11b | Whether leaving early should be flagged. | PENDING | DEC Open (OD-12) |
| BR-AT-12 | A past day with a check-in and no check-out shows "No check-out" until corrected. There is no automatic check-out. | PROPOSED | DEC: Missing check-out |
| BR-AT-13 | One check-in a day. Check-out may be repeated and the latest counts. Nothing is recorded before the joining date. | PROPOSED | DEC: Check-in rules |
| BR-AT-14 | A day's status (present, late, half day, absent and so on) is worked out when read and never stored, so a rule change applies to past days too. A day keeps the shift times it had when first recorded. | PROPOSED | DEC: Statuses |
| BR-AT-15 | A correction request is allowed for the current or previous calendar month only, with no monthly limit (replaces the 60-day rule, 12 Dec 2026); refused once the timesheet is approved (BR-AT-21). Approved times replace the recorded ones. If that month's payroll run is locked, the correction is still approved and its pay difference goes into the next open run (BR-PY-53); it is no longer refused. | APPROVED | DEC: Corrections (attendance requests) |
| BR-AT-16 | Work from home is one day per request and off by default until HR switches on "Allow work from home requests" (12 Dec 2026); waiting or approved WFH requests stay valid and excused if switched off. Client site (formerly "On duty", `on_duty`) is one day per request and always available (12 Dec 2026). Approved days count as present without a check-in; check-in outside the office network is allowed only for Work from home. Any attendance request may include one optional PDF/JPG/PNG file up to 10 MB (12 Dec 2026), readable only by the requester, reporting manager (for direct reports), and HR. | APPROVED | DEC: Work from home / Client site |
| BR-AT-17 | HR can set or clear any day's times with a note (not their own days). If that month's payroll run is locked, the change doesn't touch it; the pay difference goes into the next open run (BR-PY-53). | APPROVED | DEC: HR corrections; P17-24 |
| BR-AT-18 | Who decides attendance requests: section 4 (parallel approvers, first action wins; implemented 12 Dec 2026). Manager and HR are emailed on submission; employee is emailed on approval or rejection with reason (12 Dec 2026, D7). Correcting or reversing approved records: section 8. | APPROVED | D1–D3, D7, D9 |
| BR-AT-19 | Attendance feeds payroll only when HR has switched on "absence counts as unpaid" (BR-PY-11). | PROPOSED | DEC: Unpaid days in a run |
| BR-AT-20 | Saturday is a full working day on the General shift: 10:00 am – 7:00 pm, full day 9 h, half day 4 h, late after 30 minutes. Other shifts and HR's own edits are kept. | APPROVED | POL-002 §3; P17-01 |
| BR-AT-21 | An employee's correction is refused once the timesheet covering that day is approved: the day's timesheet up to 31 Dec 2026, the month's from 1 Jan 2027 ("This month's timesheet is approved. Ask HR to correct it."). | APPROVED | POL-002 §8; P17-02 |
| BR-AT-22 | HR chooses who approves attendance requests: "Manager or HR, whoever acts first" (default), "Manager only" (HR for people without an active manager) or "HR only". The setting applies to new requests; waiting ones keep their approvers. | APPROVED | POL-002 §8; P17-03 |
| BR-AT-23 | A month's absences are deducted only after the employee could correct them: after the 3rd working day of the next month; from January 2027, once that month's timesheet is approved. Until then the payroll line shows them as "Absent, still correctable". | APPROVED | POL-002 §11; P17-04 |

---

## 3. Timesheets

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-TS-01 | Timesheets are daily. Time is logged against projects and task categories, both set up by HR. For days up to 31 Dec 2026 only; then BR-TS-11. | APPROVED | DEC: Timesheets (10–11 Nov) |
| BR-TS-02 | Flow: draft, then sent (locked), then approved (final) or sent back with a comment. Every step is shown as the day's history. | APPROVED | DEC: Timesheets (10 Nov) |
| BR-TS-03 | The employee can recall a sent day before it is decided. | PROPOSED | DEC: Timesheet flow |
| BR-TS-04 | Entries are in 15-minute steps, at most 24 hours a day. Every entry has a category and a description; a project is optional. | PROPOSED | DEC: Timesheet entries |
| BR-TS-05 | A day can be filled in for today and up to 30 days back, within the employment dates, never in the future. | PROPOSED | DEC: Timesheet window |
| BR-TS-06 | Who decides timesheets: section 4. Reopening an approved day: section 8. | APPROVED | D1–D3, D9 |
| BR-TS-07 | No new emails for daily timesheet submissions. Waiting days show in the app. | APPROVED | D7 |
| BR-TS-08 | Timesheets and attendance are compared when read and never forced to match. A day is flagged when logged hours and office time differ by more than the limit (1 hour as first recorded; an HR setting, default 60 minutes), when time is logged with no check-in or no check-out, or on a day of full leave. Approved remote days are not compared. | PROPOSED | DEC: Timesheets (the 1-hour flag); Matching attendance |
| BR-TS-09 | The full relationship between timesheets and attendance has not been finalised. | PENDING | Original brief (OD-14) |
| BR-TS-10 | A past day with a check-in (or an approved remote day) and nothing sent counts as "not sent". Up to 31 Dec 2026. | PROPOSED | DEC: Missing timesheets |
| BR-TS-11 | From January 2027 the timesheet is monthly, built by the system after each month from attendance, leave and holidays: one row per day with its status, check-in, check-out and office hours. Employees can't edit these; a wrong day is fixed by an attendance correction. Days up to 31 Dec 2026 stay daily and become read-only. | APPROVED | POL-002 §4; P17-12 |
| BR-TS-12 | Employees record daily activities: description, time in 15-minute steps, category, project optional. They can edit any day of the month until it is submitted; not future dates. A day whose activities differ from office time by more than 1 hour (HR setting), or a worked day with none, is flagged but doesn't block. | APPROVED | POL-002 §5; P17-13 |
| BR-TS-13 | The month is submitted by the 3rd working day of the next month (Monday–Saturday, not holidays). Open problems are warnings, not blockers. After submitting, the month is locked for the employee. | APPROVED | POL-002 §6; P17-14 |
| BR-TS-14 | Approval per month: the manager, then HR (`manager_approved` in between). Either returns it with a required comment (`returned`); the employee fixes and resubmits. No active manager: HR alone. HR's own month goes to the designated approver. Approval saves a snapshot of the month. | APPROVED | POL-002 §7; P17-15, P17-17 |
| BR-TS-15 | Emails go to the manager on submit, to HR after the manager approves, to the employee when returned or approved, and to employees who haven't submitted on the deadline (built, but not yet scheduled to run: OD-40). After the deadline, unsubmitted months are listed for the manager and HR. Late timesheets never cut pay by themselves. | APPROVED | POL-002 §11; P17-15, P17-16 |
| BR-TS-16 | A month never approved is a "check" problem in the payroll run, not a blocker; HR decides. | APPROVED | P17-16 |
| BR-TS-17 | HR can reopen an approved month with a reason; it goes back to the employee, and every step is kept in the month's history and the audit log. | APPROVED | POL-002 §8; P17-17 |
| BR-TS-18 | A leaver's final month is due by their last working day. They can submit it before the month ends; if they don't, HR can submit it for them with a note. | APPROVED | P17-18 |
| BR-TS-19 | Timesheet reports (hours per person, project and category, CSV) use approved months from January 2027 and approved days before it. | APPROVED | Brief 18 Dec (C8) |

---

## 4. Approval workflows

One model for leave, attendance requests and timesheets, as decided on 26 Nov. Since the Director's policies of 17 Dec each module has its own rule (BR-AP-17 to BR-AP-21); where they differ, the module rule wins.

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-AP-01 | Approval is single-level. The reporting manager (in scope, with `team.approve`) and the HR-level approvers are parallel approvers. Either can approve or reject a request. | APPROVED | D1 |
| BR-AP-02 | If the employee has no reporting manager, HR-level approvers decide directly. | APPROVED | D1 |
| BR-AP-03 | The first valid decision, approval or rejection, wins. The other approver cannot change or override it. This holds even when two people act at the same moment. | APPROVED | D2 |
| BR-AP-04 | Manager and HR run the same mandatory validations. Only the scope of their authority differs. | APPROVED | D3 |
| BR-AP-05 | Nobody decides their own request. HR employees' requests go to the designated approver only. | APPROVED | D5; DEC: HR's own requests |
| BR-AP-06a | The designated approver is chosen by the System Admin (until chosen, the System Admin). They see only HR employees' requests. | APPROVED | DEC: HR's own requests |
| BR-AP-06b | The designated approver's own requests go to HR like anyone else's. (Kept as the source states it.) | APPROVED | DEC: HR's own requests |
| BR-AP-06c | A custom role can be named designated approver even if it also has HR access. The only HR person cannot be named. | PROPOSED | DEC: Built-in vs custom roles |
| BR-AP-06d | How BR-AP-06b fits with D5 (HR-level employees' requests go to the designated approver only), and what happens when the designated approver is also HR-level, has not been decided. | PENDING | D5; DEC: HR's own requests (OD-36) |
| BR-AP-07 | Rejecting a request needs a reason. Sending a timesheet back needs a comment. | PROPOSED | DEC: Leave approver; Approver; Timesheet approver |
| BR-AP-08 | A request stays waiting (pending, or sent for timesheets) until the first decision. The intermediate "manager approved / waiting for HR" state is retired. No new request can enter it. Since 18 Dec it is used again for leave exceptions (BR-LV-33) and monthly timesheets (BR-TS-14). | SUPERSEDED (in part) | D1; P17-08, P17-15 |
| BR-AP-09 | Leave days stay held while a request is waiting and are deducted when it is approved, by whoever decides first. | PROPOSED | consequence of D1 (was the 20 Nov rule) |
| BR-AP-10 | Existing records in the retired "manager approved" state are audited first. Nothing is converted, approved, modified or deleted without explicit approval. | APPROVED | D6 |
| BR-AP-11 | How those records are handled until the audit and any reconciliation are done is an operational detail for the implementation plan (section 11, technical items). | PENDING | (OD-31, technical) |
| BR-AP-12 | Each employee has at most one reporting manager, set by HR. Only active employees with the Manager role can be chosen. Nobody reports to themselves. | APPROVED | DEC: Manager role & two-step approvals (20 Nov) |
| BR-AP-13 | Managers can add and remove active employees from their team (`team.manage`). Each change is audited. | APPROVED | DEC: Manager role & two-step approvals (20 Nov) |
| BR-AP-14 | Where a manager's own leave, attendance and timesheet requests go has not been confirmed. D1 describes parallel approval by the reporting manager and the HR-level approvers, and D5 settles only HR employees' requests. The 20 Nov rule ("their reporting manager, then HR") describes the two-step flow that D1 retires. | PENDING | (OD-01) |
| BR-AP-15 | When an employee's reporting manager changes, their waiting requests move to the new manager. | APPROVED | DEC: Manager role & two-step approvals (20 Nov); whether it still holds under D1: UV-04 |
| BR-AP-16 | When a reporting manager becomes inactive, loses the Manager role or is removed: what happens to waiting requests, and whether a new manager is told about requests moved to them. | PENDING | (OD-02) |
| BR-AP-17 | An employee has an **active** manager only when the reporting manager is set, their account is on, they haven't left and they still hold the Manager role. Otherwise HR decides and is notified; a request never has nobody to act. | APPROVED | AGENTS.md §4 (standing rule) |
| BR-AP-18 | Leave: the manager alone for ordinary leave (HR can step in); manager then HR for exceptions. | APPROVED | BR-LV-32, BR-LV-33 |
| BR-AP-19 | Attendance requests: as HR sets in Attendance settings (default: whoever acts first). | APPROVED | BR-AT-22 |
| BR-AP-20 | Monthly timesheets from January 2027: manager then HR. Daily timesheets up to 31 Dec 2026 keep BR-AP-01. | APPROVED | BR-TS-14 |
| BR-AP-21 | Reimbursement claims: only the active manager when there is one (HR is refused); HR when there isn't; then Finance verifies. | APPROVED | BR-RE-03 |

### Proposed technical solution (not a business rule)

For BR-AP-03, each decision would run in one transaction: lock the request row, re-check that it is still waiting, run authorisation and validation, apply the effects and write the audit entry and notifications. A late second decision gets a 409 naming the earlier decision. Leave locks in order: request row, then the per-employee balance lock. Bulk timesheet actions lock rows in id order.

---

## 5. Roles and permissions

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-RL-01 | One organisation, YUVA Intelli AI Solutions. Not multi-tenant. | APPROVED | DEC: Scope |
| BR-RL-02 | Built-in roles: System Admin, HR Admin, Employee and Manager. | APPROVED | DEC: Roles; Manager role & two-step approvals (20 Nov) |
| BR-RL-03 | The System Admin handles user accounts, roles and the audit log only. No employee records, onboarding, offboarding, attendance, leave, timesheets, payroll or training. They are left out of staff lists unless also given the Employee role. | APPROVED | DEC: Roles and approvals (11 Nov); Who appears in HR's lists (11 Nov) |
| BR-RL-04 | HR Admin handles everything to do with employees and their work. How requests are decided is set by section 4, not by the 11 Nov wording. | APPROVED | DEC: Roles and approvals (11 Nov) |
| BR-RL-05 | Employees have self-service. They may edit only their mobile, address and emergency contacts; everything else is HR-only. | PROPOSED | DEC: Employee self-edit |
| BR-RL-06 | The Manager role carries `team.read`, `team.approve` and `team.manage` plus self-service. Managers keep the Employee role. | APPROVED | DEC: Manager role & two-step approvals (20 Nov) |
| BR-RL-07 | Custom roles (for example CEO, CFO) are created and changed only by the System Admin, who chooses what each can see and do, in any module. | APPROVED | DEC: Custom roles |
| BR-RL-08 | HR ticks a new hire's roles when adding them, and can change them during onboarding. | APPROVED | DEC: HR chooses a new hire's roles (23 Nov) |
| BR-RL-09 | Employees see only the information they are entitled to. Managers see and act only on direct reports, and the server hides documents, bank details, PAN, date of birth, address, emergency contacts, pay and training progress from them. | APPROVED | DEC: Manager role & two-step approvals (20 Nov); project instructions |
| BR-RL-10 | Permissions are checked by the server on every protected operation, never only in the screen. | APPROVED | project instructions |
| BR-RL-11 | Post-approval actions need a new, separate permission. `team.approve` is not reused. | APPROVED | D9 |
| BR-RL-12 | The proposed permission name is `team.post_approval`. D9 already says managers (in scope) and HR-level users can perform these actions. How the new permission is granted to each is a technical choice for the implementation plan. | PROPOSED | (OD-29, technical) |
| BR-RL-13 | Nobody changes their own roles, including the System Admin. Only a System Admin can grant the System Admin role, or any role that can manage users or roles. | PROPOSED | DEC: Nobody changes their own roles; System Admin role |
| BR-RL-14 | The System Admin cannot create users or resend invites. HR adds and onboards people. The System Admin keeps assigning roles, switching accounts on or off and unlocking them. The page is renamed "User access". Recorded in the project documents as "decided, not built". | PROPOSED | Proj: Progress Log and Features, 26 Nov (not yet in DEC). The owner decision behind it is not established (HK-01). |
| BR-RL-15 | Who acts on the Home tile "invite emails failed" after that change. | PENDING | Proj: Features, 26 Nov (OD-34) |
| BR-RL-16a | Payroll access: the System Admin has none. | APPROVED | DEC: Who runs payroll |
| BR-RL-16b | HR Admin holds `payroll.read` and `payroll.manage`. | PROPOSED | DEC: Payroll access |
| BR-RL-18 | Finance and the Director are not built-in roles. The System Admin creates custom roles with `payroll.verify` (verify a run, record payment, approve a reopen, verify reimbursements) or `payroll.approve` (approve a run, approve a reopen, approve salary changes), plus `payroll.read`, and gives them to anyone; more than one person can hold each. | APPROVED | P17-20 |
| BR-RL-19 | `training.escalations` lets the holder receive training non-compliance escalated by HR (meant for the Director). | APPROVED | P17-39 |
| BR-RL-17 | Role name: this document says "System Admin". "Super Admin" in the original brief is treated as the same role. | PROPOSED | (OD-33; see HK-08) |

---

## 6. Notifications

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-NT-01 | When a request is submitted, both approvers are notified: the reporting manager and the HR-level approvers. | APPROVED | D4 |
| BR-NT-02 | When a request is approved or rejected, the employee is notified. | APPROVED | D4 |
| BR-NT-03 | When a request has been decided, the other approver is told it has been actioned. | APPROVED | D4 |
| BR-NT-04 | In-app notifications cover Leave, Attendance and Timesheets. | APPROVED | D7 |
| BR-NT-05 | Existing email rules are preserved: for leave, the approvers when it is requested, and the employee when it is approved, rejected or cancelled by someone else. | APPROVED | D7; DEC: Leave emails |
| BR-NT-06 | Who gets the leave-requested email once approvals run in parallel. | PENDING | (OD-03) |
| BR-NT-07 | No new emails for daily timesheet submissions. | APPROVED | D7 |
| BR-NT-08 | Notices that describe the retired two-step flow (manager approved, waiting for HR) are retired. | APPROVED | D7 |
| BR-NT-09 | When an approved record is changed by a post-approval action, the employee gets an in-app notification. | APPROVED | D7 |
| BR-NT-10 | Recipients are everyone who holds the module's HR-level approval permission, including custom roles such as CEO and CTO. For an HR employee's own request, only the designated approver is notified. | APPROVED | D8 |
| BR-NT-11 | Attendance requests send no email today (checked: no attendance template or send call in the code on `main` or on either unmerged branch; `DECISIONS.md` says they show in the app only). D7 preserves existing email rules and adds in-app notices, but does not say whether attendance email should be added. | PENDING | DEC Open: Email notifications for attendance requests (OD-05) |
| BR-NT-12 | Email is sent from hr@yuva-ai.com, shown as "YUVA HR", through Microsoft 365. Every email's footer reads "For any questions, please contact HR." | APPROVED | DEC: Email account (24 Nov); Email wording (20 Nov) |
| BR-NT-13 | The employee gets an email when a payslip is released, which is when the run is paid. | APPROVED | DEC: Finalising; P17-23 |
| BR-NT-15 | Each payroll step emails and notifies the people who act next: Finance on "Send for verification", the Director after verifying, Finance after approval, then employees at payment. A reopen request goes to Finance and the Director. No pay amounts in any email or notification. | APPROVED | P17-19, P17-25; AGENTS.md §4 |
| BR-NT-16 | Reimbursement steps email and notify the next approver and the employee, with no amounts. | APPROVED | P17-33, P17-34 |
| BR-NT-17 | Training: an email on assignment; an overdue reminder to the employee; the escalation 7 days later to the active manager and HR; HR's escalations to `training.escalations` holders. | APPROVED | P17-38, P17-39 |
| BR-NT-14 | Whether the employee is told when a payroll adjustment is approved. | PENDING | (OD-04) |

Proposed technical solution: in-app notifications are kept for 90 days and refreshed every 60 seconds (branch `Rizwana/feature`, not yet in `main`).

---

## 7. Payroll

### 7.1 General

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-PY-01 | Payroll is monthly and everything in it is configurable. | APPROVED | DEC: Payroll (4–5 Nov) |
| BR-PY-02 | HR Admin prepares and finalises each run. There is no separate approval step for a run. Replaced by BR-PY-48. | SUPERSEDED | DEC: Who runs payroll (10 Nov) |
| BR-PY-03 | Payroll covers a calendar month and can be run any time after it. Payslips are released as soon as HR finalises. The release part is replaced by BR-PY-50. | SUPERSEDED (in part) | DEC: Payroll month and payslips (10 Nov) |
| BR-PY-04 | A run can be started for the current or an earlier month, never a later one. | PROPOSED | code behaviour (see HK-04) |
| BR-PY-05 | Nobody changes their own salary or their own pay line. Viewing someone's salary and downloading the bank file are logged. | PROPOSED | DEC: Payroll access |

### 7.2 Calculation

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-PY-06 | Salary basis: the employee record holds the yearly CTC. CTC minus employer contributions is gross; gross minus employee deductions is net pay; the whole breakdown is stored and shown on the payslip. | PROPOSED | DEC: Salary basis (10 Nov, recorded as a tech lead decision) |
| BR-PY-07 | HR defines salary components: earning, employer contribution or deduction, worked out as a fixed amount, a percentage of CTC, of another earning or of gross, the rest of the CTC, a gross-range slab, or entered each month; reduced for unpaid days or not; on for everyone or per employee. | PROPOSED | DEC: Salary components |
| BR-PY-08 | The component structure and proportions are for YUVA to decide. The built-in example is only a starting point. | PENDING | DEC Open (OD-17) |
| BR-PY-09 | PF, ESI, Professional Tax and TDS are built but switched off until HR or the accountant confirms and enters the rates. | APPROVED | DEC: Statutory deductions (10 Nov) |
| BR-PY-10 | Which statutory items apply, and at what rates. | PENDING | DEC Open (OD-16) |
| BR-PY-11 | Unpaid days in a run: approved leave of unpaid types, counted as leave counts it; Leave Without Pay days from leave exceptions, by date (BR-LV-34); days HR adds; absences only if HR switches that on, and only once they can no longer be corrected (BR-AT-23). Joining and leaving dates prorate the month. | PROPOSED | DEC: Unpaid days in a run |
| BR-PY-12 | Unpaid-day basis is calendar days by default (monthly pay divided by the days in the month). HR can switch to working days. Replaced by BR-PY-54. | SUPERSEDED | DEC: Unpaid days (10 Nov) |
| BR-PY-13 | The month is calculated in full first, then prorated; all amounts are in whole rupees, rounded half up. | PROPOSED | DEC: Calculation |
| BR-PY-14 | A salary revision is dated and cannot start inside a locked month. A mid-month change uses the new salary for the whole month and is flagged; HR adds a manual amount for any difference. | PROPOSED | DEC: Salary revisions |
| BR-PY-15 | A run covers everyone employed that month with a salary. HR can recalculate, add manual amounts and extra unpaid days, or hold someone. "Must fix" problems block sending the run for verification unless the person is held; "check" problems do not (a salary waiting for approval, a timesheet month never approved). | PROPOSED | DEC: Payroll run |
| BR-PY-16 | Leave encashment and overtime pay are entered as manual items for now. Reimbursements are built (section 7.7); there are no advances (BR-PY-57). | PENDING | DEC Open (OD-11) |
| BR-PY-17 | The calculation rules (BR-PY-06 and BR-PY-12 in particular) are awaiting YUVA's confirmation. | PENDING | (OD-18) |

### 7.3 Run steps, payslips and reopening

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-PY-18 | Finalising locks the month and releases a frozen payslip to each person paid. Replaced by BR-PY-48 and BR-PY-50. | SUPERSEDED | DEC: Finalising |
| BR-PY-19 | Reopening a finalised month is reserved for genuine payroll-run errors. Reopening remains an HR action, never a manager's. Since 20 Dec HR asks and Finance or the Director approves (BR-PY-51). | APPROVED (amended) | PA10; D9; P17-25 |
| BR-PY-20 | Reopening needs a reason, goes latest finalised month first, keeps the released payslips, and releases a new version marked "corrected" when finalised again. Replaced by BR-PY-51. | SUPERSEDED | DEC: Corrections (payroll) |
| BR-PY-21 | No correction and no reopening may result in a duplicate financial adjustment. | APPROVED | PA10 |
| BR-PY-22 | Register CSV is available any time. The bank-transfer CSV from the moment the Director approves the run (BR-PY-50). | APPROVED | DEC: Payroll files; P17-23 |
| BR-PY-48 | A run goes through four steps: HR prepares (`draft`) and clicks Send for verification (`submitted`); Finance verifies (`verified`); the Director approves (`approved`); Finance records the payment with the transfer date (today or earlier) and bank reference (`paid`). Finance or the Director can return it to HR with a note at any step before payment (`returned`, editable like a draft). | APPROVED | POL-003 §6; P17-19 |
| BR-PY-49 | Prepare, verify and approve need three different people on one run; the same Finance person may verify and pay. Finance and the Director may verify and approve a run that includes their own pay, since nobody can change a line after it is sent. | APPROVED | POL-003 §6; P17-21, P17-22 |
| BR-PY-50 | From Send for verification the run is locked: no recalculation, line edits or holds. Payslips and payslip emails are released only when it is paid. The bank file is available from approval. Salary is due on the 5th of the next month, shown on the run. A run that has been sent or paid can't be deleted. | APPROVED | POL-003 §5, §6; P17-23 |
| BR-PY-51 | A paid run is reopened only for mistakes in the payroll itself: HR asks with a reason, and Finance or the Director approves (one is enough) or refuses with a note; nobody approves their own request. Employees keep the old payslip until the run is paid again, which releases a new version and records an adjustment record (reason, who asked and approved, whose lines changed). | APPROVED | POL-003 §12; P17-25 |
| BR-PY-52 | Send for verification is refused when a late-correction adjustment or a reimbursement waiting for this run isn't in its calculated lines ("Recalculate first"). Paying a run settles only the adjustments and claims that were in its lines; anything else keeps waiting. | APPROVED | P17-31 |

### 7.4 Historical corrections and adjustments

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-PY-23a | When an approved leave or attendance correction affects a finalised period, the finalised payroll is never silently modified. Its money difference is calculated automatically and carried forward as an adjustment. The difference can be an addition or a deduction. | APPROVED | PA10, PA1; PA6 (positive and negative adjustments) |
| BR-PY-23b | A carried-forward adjustment enters the next open run (draft or returned); if that run is already locked, the one after. (The cycle after a partial deduction, BR-PY-31, is not built: OD-39.) | APPROVED | P17-24 (answers OD-23) |
| BR-PY-24 | Historical corrections are settled by carry-forward, not by reopening and re-finalising the month. | APPROVED | PA10 |
| BR-PY-25 | Managers cannot independently change records that affect a finalised payroll period. HR must authorise the correction workflow. | APPROVED | PA10 |
| BR-PY-26 | How a manager's request reaches HR in those cases. | PENDING | (OD-27) |
| BR-PY-27 | The original finalised payroll stays historically traceable. | APPROVED | PA10 |
| BR-PY-28 | The system calculates the difference automatically. HR does not calculate or enter the amount. | APPROVED | PA1 |
| BR-PY-29 | The calculation uses the salary structure, payroll rules and calculation basis of the original month, never the employee's current salary structure. | APPROVED | PA2 |
| BR-PY-30 | Every calculated adjustment needs HR review and approval before it can affect payroll. HR approves or rejects the whole adjustment. There is no partial approval. If the calculation looks wrong, HR asks for a correction and a fresh calculation and cannot change the amount by hand. Pending or rejected adjustments never affect payroll.  Not built yet (BR-PY-59). | APPROVED | PA3 |
| BR-PY-31 | If a negative adjustment is bigger than the employee's available net payable salary: net pay never goes negative, only what can be recovered in the cycle is deducted, and the rest carries to the next cycle until the balance is settled.  Not built yet (BR-PY-59). | APPROVED | PA4 |
| BR-PY-32 | On exit, outstanding positive and negative adjustments are considered in Full & Final settlement, with recoveries and payments subject to applicable employment and payroll law. Each adjustment is shown separately in the F&F statement. Nothing is silently written off. | APPROVED | PA5 |
| BR-PY-33 | With several approved adjustments, the system works out their net effect and may settle the net amount in payroll. It keeps every individual record with its original month, reason, amount and approval history. Only HR-approved adjustments take part in netting. | APPROVED | PA6 |
| BR-PY-34 | Outstanding adjustments carry forward indefinitely. They are never automatically expired, deleted or written off. HR can view outstanding balances. | APPROVED | PA7 |
| BR-PY-35 | Employees can see their own adjustments, read-only: original month, reason, amount added or deducted, approval status, amount already settled, outstanding balance and the month it was settled in. Only authorised HR users review and approve.  Not built yet (BR-PY-59). | APPROVED | PA8 |
| BR-PY-36 | Every settled adjustment is identifiable on the payslip: amount, original month, reason and a reference to the underlying leave or attendance correction. It is never silently merged into an ordinary salary component.  Not built yet (BR-PY-59). | APPROVED | PA9 |
| BR-PY-37 | Confirmed business principles for adjustments: no duplicate adjustment for one correction; the original, approved, settled and outstanding amounts are tracked for every adjustment; calculations, corrections, approvals, rejections and settlements can be audited. The technical mechanisms are classified in section 7.6. | APPROVED | PA10, PA3, PA4, PA6, PA8; safeguards stated with PA1–PA9 (principles only) |
| BR-PY-38 | Open points on adjustments are listed in section 11: OD-19 to OD-27, OD-35 and OD-39. | PENDING | |
| BR-PY-53 | **As built (20–21 Dec 2026).** When an approved attendance or leave change for a locked month changes someone's unpaid days, an adjustment is saved: the person, the month it belongs to, the days (+ or −, half days allowed), the cause and when. Its amount is that month's per-day amount: for each earning reduced for unpaid days, the monthly amount ÷ that month's working days, times the days. The next open run adds it to the person's line as "Adjustment for <Month YYYY>: N day(s)"; deductions are then worked out on the line as normal; it is settled when that run is paid. Someone who has left with no later run is listed for HR to settle by hand. | APPROVED | POL-003 §12; P17-24 |
| BR-PY-59 | What is not built yet against the confirmed adjustment rules: HR approval of each adjustment (BR-PY-30, PA3); carrying forward what can't be recovered instead of blocking a negative net (BR-PY-31, PA4); an employee page for their adjustments (BR-PY-35, PA8); the reason and a reference to the correction on the payslip (BR-PY-36, PA9, in part). Build them, or decide what replaces them. | PENDING | (OD-39) |

### 7.4a Pay basis, salary changes and who is paid

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-PY-54 | Unpaid days are on a working-day basis from go-live (monthly pay ÷ that month's scheduled working days). Holidays and weekly offs are never unpaid. | APPROVED | POL-003 §7; P17-28 |
| BR-PY-55 | Every salary change is saved as waiting for approval; someone with `payroll.approve` approves it or returns it with a note. Payroll uses only approved salaries; a waiting one is a "check" problem on the run. Nobody approves their own. Salaries existing on 20 Dec 2026 were marked approved. | APPROVED | POL-003 §10; P17-26 |
| BR-PY-56 | HR can mark a person "Not paid through payroll" (the Director, whose pay the CA handles). Payroll skips them: no salary needed, no line, no payslip, not listed as missing a salary. Setting it is audited. | APPROVED | P17-27 |
| BR-PY-57 | No salary advances or loans, and no fixed increment cycle. | APPROVED | POL-003 §9, §10; P17-29 |
| BR-PY-58 | Tracking statutory bonus and gratuity eligibility is a later phase; the CA handles them for now. | PENDING | POL-003 §8; P17-30 |

### 7.5 Final settlement

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-PY-39 | Today the leaver is paid for their days in their last month's run (the exit date prorates it), and anything extra, such as leave encashment or a notice-period recovery, is a manual item in that run. | PROPOSED | DEC: Final settlement |
| BR-PY-40 | The exit checklist includes "Final settlement to payroll". The settlement status is only tracked until payroll handles it. A full F&F statement does not exist yet. How much to build is undecided. | PENDING | DEC: Exit checklist; (OD-22) |

### 7.6 Technical requirements and proposed solutions for adjustments (not approved business rules)

The safeguards stated with PA1–PA9 were given to be assessed, not approved mechanism by mechanism. The business principles are in BR-PY-37. The mechanisms below are proposed or pending.

| ID | Requirement | Status | Source |
| --- | --- | --- | --- |
| BR-PY-41 | Concurrent payroll processing must not be able to settle the same adjustment twice. | PROPOSED | safeguards stated with PA1–PA9 |
| BR-PY-42 | The adjustment audit trail should be immutable, enforced by the system and not only by convention. (That it can be audited is approved: BR-AU-06.) | PROPOSED | safeguards stated with PA1–PA9 |
| BR-PY-43 | Recalculating a draft run, or reopening and re-finalising a run, must never duplicate a settled adjustment. (The principle is approved: BR-PY-21.) | PROPOSED | safeguards stated with PA1–PA9 |
| BR-PY-44 | Changes to the employee's salary, department or designation after the original month must not alter the adjustment or the details shown for it. | PROPOSED | safeguards stated with PA1–PA9 |
| BR-PY-45 | Adjustments and their allocation use whole-rupee, half-up rounding, as the rest of payroll does (BR-PY-13). | PROPOSED | safeguards stated with PA1–PA9 |
| BR-PY-46 | How adjustments are handled when employment status changes (exit, deactivation, rehire under a new Employee ID), beyond the F&F statement PA5 requires. | PENDING | safeguards stated with PA1–PA9 (OD-35) |
| BR-PY-47 | Statutory deduction logic, Indian payroll requirements and recovery limits for adjustments. | PENDING | safeguards stated with PA1–PA9 (OD-19, OD-20) |

Proposed solutions:

- Three new tables: the adjustments, an append-only events table, and a settlement ledger of signed amounts (reversal rows when a run is reopened).
- Each adjustment is unique on its correction reference, original month and employee.
- The amount comes from the frozen payslip of the original month: each prorated earning's full-month amount divided by the period days, times the days changed. This leaves statutory deductions out until OD-19 is settled.
- Lifecycle: pending, approved or rejected (or returned for recalculation), included in a draft run, settled when that run is finalised. A pending or approved adjustment is voided, with an audit entry, if its correction is reversed first.
- Changes to salary, department or designation after the original month do not touch an adjustment, because its amount and details come from the frozen payslip of that month (BR-PY-44).
- At finalise, adjustment rows are locked in id order and re-checked, so two runs cannot settle the same one.
- When a source month is reopened, its pending and approved adjustments are voided first, so the recalculation does not count them twice.
- A reopen recalculates the draft line in place, so the line's values before recalculation would be kept as a snapshot. That keeps the original finalised figures traceable even for people who were on hold and so have no released payslip.
- A netted amount is allocated back to individual records oldest original month first (OD-21).
- A database trigger would block updates and deletes on the events table.
- Bank file, register CSV, totals and the dashboard would use net payable (net pay plus adjustments).

### 7.7 Reimbursements

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-RE-01 | Employees claim money spent on company work: mobile and internet, business travel, client meetings, or other expenses approved beforehand. | APPROVED | POL-003 §11 |
| BR-RE-02 | A claim needs the type, the date of the expense (today or earlier), the amount, the business purpose, the project or client and at least one bill (PDF, JPG or PNG, checked by content, up to 10 MB each). "Other pre-approved" also needs who approved it and when. The employee can edit or withdraw a claim until someone acts on it, and fix and resend a returned one. | APPROVED | POL-003 §11; P17-32 |
| BR-RE-03 | The active reporting manager approves, returns or rejects first, and only that manager when there is one. With no active manager, HR decides. HR's own claims go to the designated approver. Nobody approves their own. Managers see only their direct reports' claims. | APPROVED | POL-003 §11; P17-33 |
| BR-RE-04 | Finance (`payroll.verify`) then verifies, returns or rejects. When verifying, Finance chooses: through payroll (a month whose run isn't locked, under a manual component HR set up) or paid separately (payment date and reference). A claim is paid when that run is paid or the separate payment is recorded. | APPROVED | POL-003 §11; P17-34 |
| BR-RE-05 | No limits per category and no separate budget owners for now. | APPROVED | P17-35 |
| BR-RE-06 | Statuses: submitted, manager approved, returned, rejected, verified, paid, withdrawn. Every step is audited; emails carry no amounts. HR can list all claims and export a CSV. | APPROVED | Brief 20 Dec (E4) |

---

## 8. Post-approval actions

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-PO-01 | The reporting manager (in scope) and HR-level users can perform post-approval actions. They are separate actions, not approval stages. | APPROVED | D9 |
| BR-PO-02 | Leave: cancel or shorten approved leave, including after the leave dates have passed. | APPROVED | D9 |
| BR-PO-03 | Attendance: correct or reverse approved records. | APPROVED | D9 |
| BR-PO-04 | Timesheets: reopen approved timesheets. | APPROVED | D9 |
| BR-PO-05 | Every action needs a mandatory reason and an audit entry with actor, timestamp, action and reason. | APPROVED | D9 |
| BR-PO-06 | A separate new permission is required (BR-RL-11). | APPROVED | D9 |
| BR-PO-07 | The employee gets an in-app notification when an approved record changes. | APPROVED | D7 |
| BR-PO-08 | For records in a period that is not finalised, BR-PO-01 to BR-PO-07 apply as written. If the affected record falls in a finalised payroll period, the manager cannot change it independently and HR must authorise it (BR-PY-25). The money effect is carried forward as an adjustment (BR-PY-23a). D9's sequence for that case (HR reopens payroll, authorises, recalculates, re-finalises) is replaced by this carry-forward route. The reopening process itself stays available for genuine payroll-run errors (BR-PY-19). The reason, audit and notification requirements apply in every case. | APPROVED | D9, PA10 |
| BR-PO-09 | HR can reopen an approved timesheet with a reason. HR can set or clear an attendance day's times with a note. These exist today for HR only. | PROPOSED | DEC: Timesheet flow; HR corrections |
| BR-PO-10 | Nobody performs a post-approval action on their own record. Those for HR employees go to the designated approver. | PROPOSED | extends D5 |
| BR-PO-11 | How to reverse an approved attendance correction. The original times were not kept, so they cannot be restored for existing approvals. | PENDING | (OD-28) |

---

## 9. Audit requirements

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-AU-01 | Important HR operations are logged with who did what and when. | APPROVED | project instructions |
| BR-AU-02 | Records are kept indefinitely. Nothing is deleted. | APPROVED | DEC: Record retention |
| BR-AU-03 | Team membership changes are audited. | APPROVED | DEC: Manager role & two-step approvals (20 Nov) |
| BR-AU-04 | Every post-approval action has an audit entry with actor, timestamp, action and reason. | APPROVED | D9 |
| BR-AU-05 | A document waiver is the audit event `leave.document_waived`, written in the same transaction as the approval. HR gets a report of waivers. The audit reader permission stays with the System Admin. | APPROVED | D10 |
| BR-AU-06 | The calculation, correction, approval, rejection and settlement of payroll adjustments can be audited. | APPROVED | safeguards stated with PA1–PA9 (principle) |
| BR-AU-07 | Only the System Admin reads the audit log. Payroll entries show without amounts to anyone without payroll access. | PROPOSED | DEC: Audit log and pay |
| BR-AU-08 | Revealing a full PAN is logged. | PROPOSED | DEC: PAN |
| BR-AU-09 | Today the audit log is append-only by convention in the code, not enforced by the database. Immutability of the adjustment trail is a proposed technical requirement (BR-PY-42). How to enforce it, and whether to extend it to the whole audit log, is a technical choice for the implementation plan. | PENDING | (OD-32, technical) |

---

## 10. Validations and edge cases

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-VD-01a | Nobody decides their own request. | APPROVED | D5 |
| BR-VD-01b | Nobody changes their own pay line or salary. | PROPOSED | DEC: Payroll access |
| BR-VD-02 | When two people decide at once, exactly one decision stands. | APPROVED | D2 |
| BR-VD-03 | The same mandatory validations apply to the manager and to HR. | APPROVED | D3 |
| BR-VD-04 | A document waiver never bypasses any other validation. | APPROVED | D10 |
| BR-VD-05a | A reason is mandatory for post-approval actions and document waivers. | APPROVED | D9, D10 |
| BR-VD-05b | A reason is mandatory for rejections and for reopening payroll. | PROPOSED | DEC: Corrections (payroll); Leave approver; Approver |
| BR-VD-06 | A leave request is checked for overlap when it is applied. Whether to check again when it is decided (so two waiting requests for the same days cannot both be approved) is a technical choice for the implementation plan. | PENDING | (OD-30, technical) |
| BR-VD-07 | The approver is warned when the balance is not enough. Whether a balance can go negative is a rule of each leave type. | PROPOSED | DEC: Leave approval; Leave rules per type |
| BR-VD-08 | Date windows: daily timesheets today and 30 days back (to 31 Dec 2026); monthly activities any day of the month, never in the future; attendance corrections the current or previous month; work from home 31 days (from 30 days back to 90 ahead); nothing before the joining date; a leave request cannot cross a leave year. | PROPOSED | see Sections 1 to 3 |
| BR-VD-09 | "Must fix" payroll problems block sending a run for verification. A run can't be sent with nobody paid. | PROPOSED | DEC: Payroll run |
| BR-VD-10 | A payroll adjustment may not be created twice for one correction. | APPROVED | PA10; safeguards stated with PA1–PA9 (principle) |
| BR-VD-11 | Edge cases awaiting a decision: a manager's own requests (OD-01), a reporting manager who leaves (OD-02), the designated approver's own requests (OD-36) and the handling of legacy "manager approved" records (OD-31). | PENDING | |

---

## 11. Outstanding decisions index

Nothing here has an assumed answer. Where a recommendation was made earlier in the review, it is a recommendation, not a decision. IDs are never reused: items answered or reclassified while drafting keep their ID and appear in the last two tables.

### Business decisions still open

| ID | Question | Section |
| --- | --- | --- |
| OD-01 | Where do a manager's own leave, attendance and timesheet requests go? (D1 describes parallel approval, but nothing confirms the routing for managers. D5 covers only HR employees.) | 4 |
| OD-02 | If a reporting manager becomes inactive, loses the Manager role or is removed: what happens to waiting requests, and is a new manager told about requests moved to them? (A change of manager is settled: BR-AP-15.) | 4 |
| OD-03 | Who receives the leave-requested email once approvals are parallel? | 6 |
| OD-04 | Is the employee told when a payroll adjustment is approved? | 6, 7 |
| OD-05 | Should attendance requests send email? None do today (verified). D7 does not decide it. | 6 |
| OD-06 | Is half-day leave ever refunded automatically: never, or 0.5 at check-out after a full shift? (No refund at check-in is settled: BR-LV-22.) | 1 |
| OD-07 | Guard against a monthly credit stacking on a partial yearly credit when a type is switched mid-year? | 1 |
| OD-08 | Approving leave for today after the person already checked in does not refund. Acceptable? | 1 |
| OD-09 | Does a Saturday count as a half day of leave? | 1 |
| OD-10 | Leave types and values other than Sick Leave (check against the Telangana Shops and Establishments Act). Sick Leave is settled: BR-LV-04. | 1 |
| OD-11 | Leave encashment and overtime pay. Manual items cover them until needed. (Reimbursements are built; there are no advances.) | 7 |
| OD-12 | Should leaving early be flagged? | 2 |
| OD-14 | The full relationship between timesheets and attendance. | 3 |
| OD-16 | Which statutory deductions apply, and their rates (accountant). | 7 |
| OD-17 | Salary component structure and proportions. | 7 |
| OD-18 | Confirm or change the calculation rules recorded as proposed: salary basis and unpaid-day basis. | 7 |
| OD-19 | How adjustments affect PF wages, ESI eligibility, PT slabs and TDS (accountant). | 7 |
| OD-20 | The legal limit on monthly recovery, and any time limits for final dues (counsel or accountant). PA5 settles only that F&F is subject to applicable law. | 7 |
| OD-21 | The order in which a netted amount is allocated to individual adjustments. | 7 |
| OD-22 | How much of the Full and Final settlement process to build, beyond the statement of adjustments that PA5 requires. | 7 |
| OD-24 | Who writes the reason text that employees and payslips show, and may it contain leave or attendance details? (That employees see approval status is settled: BR-PY-35.) | 7 |
| OD-25 | May the person who made a correction also approve its adjustment? How is an HR employee's own adjustment approved? | 7 |
| OD-26 | Where the adjustment section sits on the payslip and how it relates to net payable. That each adjustment is identifiable and never silently merged is settled: BR-PY-36. | 7 |
| OD-27 | How a manager's request reaches HR for a finalised period (the mechanics of BR-PY-25). | 7, 8 |
| OD-28 | Reversing an approved attendance correction when the original times were not kept. | 8 |
| OD-34 | Who acts on the "invite emails failed" tile once the System Admin cannot create users. | 5 |
| OD-35 | What happens to outstanding adjustments when employment status changes (exit, deactivation, rehire under a new Employee ID), beyond the F&F statement PA5 requires. | 7 |
| OD-36 | How the designated approver's own requests (which go to HR) fit with D5, and what happens when the designated approver is HR-level. | 4 |
| OD-37 | Does an employee's inability to cancel approved leave also apply once the reporting manager has approved? | 1 |
| OD-38 | Statutory earned leave, maternity leave days and eligibility, and leave encashment at separation (company's CA or lawyer; POL-001 §4, §8, §12). | 1 |
| OD-39 | Build PA3, PA4, PA8 and the rest of PA9 for the late-correction adjustments, or record a decision that replaces them (BR-PY-59). | 7 |
| OD-40 | The monthly timesheet deadline reminder (BR-TS-15) is built but no background job runs it. Schedule it before the first deadline, 3 Feb 2027 (a fix, not a business decision). | 3 |

### Technical items for the implementation plan (not business decisions)

| ID | Item | Section |
| --- | --- | --- |
| OD-29 | Name of the post-approval permission and how it is granted to managers and HR-level users. | 5 |
| OD-30 | Re-check overlap when a leave request is decided. | 10 |
| OD-31 | How "manager approved" legacy records are handled until the audit and reconciliation are done. | 4 |
| OD-32 | How to enforce audit immutability, and whether to extend it beyond adjustments. | 9 |

### Answered or reclassified while drafting

| ID | Outcome |
| --- | --- |
| OD-13 | The new static IP is an outside dependency (waiting on ACT), not a decision. BR-AT-03. |
| OD-15 | Withdrawn. No decision or requirement links timesheets to payroll. |
| OD-33 | A naming question for the documents, not a business decision. Now HK-08. |
| OD-23 | Answered 20 Dec 2026: the next open run (BR-PY-23b, P17-24). |

### Documentation housekeeping (not business decisions)

| ID | Item |
| --- | --- |
| HK-01 | The 25 Nov leave decisions are now recorded in DECISIONS.md (merged from `leave-rules-25nov`). The 26 Nov System Admin decision (BR-RL-14) is also only in project documents, and the owner decision behind it must be established before it is recorded. |
| HK-02 | Done 24 Dec 2026: FEATURES.md describes each module's approval as built. |
| HK-03 | PROJECT_CONTEXT.pdf (v2) contradicts itself on reporting managers and approval levels, and predates every decision since 21 Nov. |
| HK-04 | DECISIONS.md says "run any time after the month" for payroll, while the code allows the current month (BR-PY-04). |
| HK-05 | Done: DATABASE_SCHEMA.md is regenerated with each schema change (migration 0052 on 21 Dec 2026). Before that it described migration 0014. Both branches are now merged: 0015 (leave worked dates) and 0016 (notifications, renumbered from 0015). The schema document needs regenerating. |
| HK-06 | Progress Log (project copy, 26 Nov) cites a commit that git shows as a different change, and the documented test counts disagree with the code. |
| HK-07 | The 25 Nov leave document lists fixes that refer to the retired "manager approved" state (the Waiting counters and the attendance calendar). They describe two-step behaviour and become obsolete once D1 is built. |
| HK-08 | The repo and all decisions say System Admin; the original brief and the project instructions say Super Admin. Use one name in every document (OD-33). |

### Unverified items (UV): the owner needs to confirm these

These could not be checked against their original source while preparing the drafts. They are not approved rules and are not resolved here.

| ID | Item |
| --- | --- |
| UV-01 | The wording of D1–D10 against the original messages. Riskiest: D1, D7, D9, D10. |
| UV-02 | The wording of PA1–PA10 against the original messages. |
| UV-03 | The "Replaces or affects" column of the decisions file, including which parts of the 20 Nov row are said to stand under D1. The quoted row titles exist; the scope statements are the drafter's reading. |
| UV-04 | Whether BR-AP-15 (waiting requests move to the new reporting manager) still holds under parallel approval. |
| UV-05 | HK-06 (Progress Log commit and test counts) has not been re-verified. |
| UV-06 | The scenarios (A and B) and the netting example in the 26 Nov payroll message could not be re-read, so the examples were removed from BR-PY-23a and BR-PY-33. Add them back only from the original message. |

---

## 12. Superseded rules

| Old rule | Where it was | Replaced by | Scope |
| --- | --- | --- | --- |
| No Manager role and no reporting manager | DEC: Roles and approvals (11 Nov) | Manager role & two-step approvals (20 Nov) | Whole |
| HR approves everyone's leave, timesheets and attendance requests; "Leave: one approval level, HR approves"; "HR approves" timesheets | DEC: Roles and approvals (11 Nov); Leave; Timesheets (10–11 Nov) | D1 | The approver part only |
| Two-step approval: manager first ("manager approved", "Waiting for HR"), then HR; rejection at either step ends it; HR can step in, recorded as "Skipped by HR" | DEC: Manager role & two-step approvals (20 Nov); FEATURES | D1, D2 | The approval flow only. The Manager role, reporting manager and privacy parts stand. |
| Leave days deducted only on HR's final approval | DEC: Manager role & two-step approvals (20 Nov) | BR-AP-09 (proposed) | Timing only |
| A manager's own requests go to their reporting manager, then HR | DEC: Manager role & two-step approvals (20 Nov); Proj: Features | Undecided (OD-01) | The two-step sequence is retired by D1. The routing of a manager's own requests is not yet confirmed. |
| Approving a leave without a required document needs only a note | DEC: Documents (leave) | D10 | Whole |
| The employee can cancel approved leave before it starts; HR cancels from a chosen date once started | DEC: Cancelling leave | Proj: Leave rules 25 Nov, D9 | The employee part and the limits on approvers |
| After the end date nobody can cancel approved leave | Behaviour on `main` | D9 | Whole |
| Notices for the manager-approved and waiting-for-HR states | DEC: Leave emails; FEATURES | D7 | Whole |
| Reopen a finalised month with a reason as the way to correct payroll | DEC: Corrections (payroll) | PA10 | Reopen stays, for genuine payroll-run errors only |
| D9's sequence for finalised payroll: HR reopens, authorises, recalculates, re-finalises | D9 | PA10 | The route for historical corrections only. The manager restriction, HR authority, reason, audit and notification requirements stand. The reopen process stays for genuine run errors. |
| No separate approval step in payroll | DEC: Who runs payroll (10 Nov) | PA3 (refinement) | Refined, not replaced. Runs still have no approval step; adjustments do. |
| Final settlement is only the last month's run plus manual items | DEC: Final settlement | PA5 | Extended: outstanding adjustments are added |
| HR finalises payroll alone; payslips released at once; HR reopens alone | DEC: Who runs payroll; Finalising; Corrections (payroll) | P17-19, P17-23, P17-25 (BR-PY-48, BR-PY-50, BR-PY-51) | Whole |
| Calendar-day basis for unpaid days | DEC: Unpaid days | P17-28 (BR-PY-54) | Whole |
| Approving an attendance correction in a finalised month is refused; HR corrections need payroll reopened | DEC: Corrections; HR corrections | P17-24 (BR-AT-15, BR-AT-17, BR-PY-53) | The money goes to the next run instead |
| Saturday is a half day on the General shift | DEC: General shift | P17-01 (BR-AT-20) | Whole |
| Absent days unpaid as soon as the run is calculated | DEC: Absent days unpaid | P17-04 (BR-AT-23) | Timing only |
| Sick Leave 1.5 days a month; no credit in the joining month | Leave rules 25 Nov (BR-LV-04, BR-LV-05) | P17-05 (BR-LV-29, BR-LV-30) | From 1 Jan 2027 |
| Either approver decides leave; leave beyond the balance refused | D1; DEC: Leave rules per type | P17-07, P17-08 (BR-LV-32 to BR-LV-34) | Leave only |
| Daily timesheets with hours typed, one approval | DEC: Timesheets; D1 | P17-12 to P17-17 (BR-TS-11 to BR-TS-17) | From January 2027 |
| HR marks training complete with a note | DEC: Training completion | P17-40 (BR-TR-05) | Whole |
| A completed course can't be assigned again | DEC: Training assignment | P17-42 (BR-TR-07) | Completed courses only |

---

## 13. Training

The course builder, assigning (to people, departments and new joiners), ticking steps and the overdue count are as recorded in DECISIONS.md (Training programs, steps, assignment, new joiners, access). The Director's policy of 17 Dec adds:

| ID | Rule | Status | Source |
| --- | --- | --- | --- |
| BR-TR-01 | A course can be marked mandatory; a mandatory course can't be published without a quiz step. | APPROVED | POL-004 §4, §6; P17-36 |
| BR-TR-02 | A quiz has multiple-choice questions with one correct answer each. Per course, HR sets the pass mark (% correct) and the number of attempts. The server marks the answers; correct answers are never sent to the browser. Every attempt is kept (number, score, passed, when). A pass ticks the step. | APPROVED | POL-004 §6; P17-37 |
| BR-TR-03 | After the last failed attempt the quiz locks; HR can allow another attempt with a reason. | APPROVED | POL-004 §6; P17-37 |
| BR-TR-04 | The day after the due date, an unfinished course sends the employee a reminder; 7 days later the active reporting manager and HR are emailed, each once. The manager's email names only the person, the course and the due date. | APPROVED | POL-004 §7; P17-38 |
| BR-TR-05 | HR marks a course complete only with a reason and an evidence file (PDF, JPG or PNG), which only HR can download. The company issues no certificates. | APPROVED | POL-004 §6, §8; P17-40 |
| BR-TR-06 | On an open course HR can change the due date (the reminder and escalation start again), require a retake (resets the quiz) or escalate to the Director (`training.escalations`), each with a reason and an audit entry. | APPROVED | POL-004 §7; P17-39 |
| BR-TR-07 | HR can assign a completed course again as a refresher, with a reason; the old record stays. Not while the same course is still open. | APPROVED | POL-004 §5; P17-42 |
| BR-TR-08 | Managers can recommend training for direct reports (topic and reason); HR marks it Assigned or Not now with a note, and the manager sees only that status. Managers still don't see training progress or scores, and can't create or assign courses. | APPROVED | POL-004 §3; P17-41 |
| BR-TR-09 | HR's tracker shows, per person: assigned, due and completed dates, quiz result, attempts used and any HR override. | APPROVED | POL-004 §8 |
