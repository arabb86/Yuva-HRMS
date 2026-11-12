"""Builds docs/PROJECT_CONTEXT.pdf, the HRMS master context, from the content below.

Edit the content here when YUVA approves new rules, then run:
    backend/.venv/bin/python docs/build_project_context.py
Keep it in step with docs/DECISIONS.md (the detailed rule list) and the application itself.
"""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    CondPageBreak, ListFlowable, ListItem, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

OUT = Path(__file__).with_name("PROJECT_CONTEXT.pdf")
REVISED = "11 November 2026"

# Liberation Sans has Helvetica's proportions and the glyphs we need (₹, →, −); fall back to Helvetica.
FONT, BOLD = "Helvetica", "Helvetica-Bold"
for name, f in (("Body", "LiberationSans-Regular.ttf"), ("Body-Bold", "LiberationSans-Bold.ttf")):
    p = Path("/usr/share/fonts/truetype/liberation") / f
    if p.exists():
        pdfmetrics.registerFont(TTFont(name, str(p)))
if "Body" in pdfmetrics.getRegisteredFontNames() and "Body-Bold" in pdfmetrics.getRegisteredFontNames():
    FONT, BOLD = "Body", "Body-Bold"
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body", boldItalic="Body-Bold")

NAVY = colors.HexColor("#1f3b63")
INK = colors.HexColor("#1f2937")
MUTED = colors.HexColor("#6b7280")
LINE = colors.HexColor("#d7dee8")
HEAD_BG = colors.HexColor("#eef2f7")
NOTE_BG = colors.HexColor("#eaf2fb")
NOTE_LINE = colors.HexColor("#b9d0ea")
GOOD_BG = colors.HexColor("#ecf7ef")
GOOD_LINE = colors.HexColor("#b8dfc3")

body = ParagraphStyle("body", fontName=FONT, fontSize=9.6, leading=13.4, textColor=INK, spaceAfter=5)
small = ParagraphStyle("small", parent=body, fontSize=8.6, leading=11.6, textColor=MUTED)
cell = ParagraphStyle("cell", parent=body, fontSize=8.8, leading=12, spaceAfter=0)
cell_b = ParagraphStyle("cellb", parent=cell, fontName=BOLD)
h1 = ParagraphStyle("h1", fontName=BOLD, fontSize=17, leading=22, textColor=NAVY, spaceBefore=12, spaceAfter=7)
h2 = ParagraphStyle("h2", fontName=BOLD, fontSize=12.5, leading=16, textColor=NAVY, spaceBefore=8, spaceAfter=5)
note_t = ParagraphStyle("note", parent=body, fontSize=9.2, leading=12.8, spaceAfter=2)

W = A4[0] - 36 * mm


def P(text, style=body):
    return Paragraph(text, style)


def bullets(items, style=body):
    return ListFlowable([ListItem(P(t, style), leftIndent=12, value="•") for t in items], bulletType="bullet", start="•",
                        leftIndent=12, bulletFontName=FONT, bulletFontSize=8, bulletColor=NAVY, spaceAfter=4)


def numbered(items):
    return ListFlowable([ListItem(P(t), leftIndent=16) for t in items], bulletType="1", leftIndent=16, bulletFontName=BOLD,
                        bulletFontSize=9, bulletColor=NAVY, spaceAfter=4)


def table(head, rows, widths):
    data = [[P(h, cell_b) for h in head]] + [[P(c, cell_b if i == 0 else cell) for i, c in enumerate(r)] for r in rows]
    t = Table(data, colWidths=[W * w for w in widths], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HEAD_BG), ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return [t, Spacer(1, 8)]


def note(title, text, bg=NOTE_BG, line=NOTE_LINE):
    t = Table([[[P(f"<b>{title}</b>", note_t), P(text, note_t)]]], colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("BOX", (0, 0), (-1, -1), 0.6, line),
                           ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    return [t, Spacer(1, 8)]


def confirmed(text):
    return note("Confirmed", text, GOOD_BG, GOOD_LINE)


def section(title):
    return [CondPageBreak(60 * mm), P(title, h1)]


story = []

# ---------------------------------------------------------------- cover
story += [Spacer(1, 60 * mm),
          P("YUVA INTELLI SOLUTIONS", ParagraphStyle("c0", parent=body, alignment=TA_CENTER, fontSize=11, textColor=MUTED)),
          Spacer(1, 10),
          P("HRMS PROJECT<br/>MASTER CONTEXT", ParagraphStyle("c1", fontName=BOLD, fontSize=26, leading=31, alignment=TA_CENTER,
                                                            textColor=NAVY)),
          Spacer(1, 12),
          P("Business requirements • Modules • Workflows • Roles • Architecture • Security • Development plan",
            ParagraphStyle("c2", parent=body, alignment=TA_CENTER, fontSize=11, leading=15, textColor=MUTED)),
          Spacer(1, 18)]
story += note("Purpose", "The business and technical context for building, and continuing to build, an integrated Human Resource "
              "Management System for YUVA Intelli Solutions. Version 2 records the decisions YUVA has confirmed since the first "
              "version and matches the system as built.")
story += [Spacer(1, 6),
          P(f"Prepared: 4 November 2026 &nbsp;•&nbsp; Revised: {REVISED} (version 2)",
            ParagraphStyle("c3", parent=body, alignment=TA_CENTER, fontSize=11)),
          P("Status: requirements baseline, updated with decisions confirmed 4–11 November 2026. Phases 1–10 built.",
            ParagraphStyle("c4", parent=body, alignment=TA_CENTER, fontSize=10.5, textColor=MUTED)),
          PageBreak()]

# ---------------------------------------------------------------- how to use
story += note("How to use this document",
              "This PDF is the primary business-context reference for the HRMS. It lives in the repository at "
              "docs/PROJECT_CONTEXT.pdf and is built from docs/build_project_context.py. The companion file docs/DECISIONS.md "
              "lists every detailed rule, default and open item, and is updated with each phase. When the two differ, the most "
              "recent confirmed decision applies; both are then brought back in line.<br/><br/>"
              "Items marked <b>Open</b> are not decided. The system does not assume an answer for them; where something had to "
              "work, it is built as a setting that is switched off or left for HR to fill in.")

# ---------------------------------------------------------------- 1
story += section("1. Project overview")
story += [P("An end-to-end Human Resource Management System (HRMS) built exclusively for YUVA Intelli Solutions. It runs the "
            "organisation’s internal HR operations and gives every employee a self-service portal. It is not a commercial, "
            "multi-company product."),
          P("It is a working business application, not a dashboard mock-up or UI prototype. Every module shares one set of "
            "employee records, one set of authorisation rules and one audit history."),
          P("Primary objectives", h2),
          bullets([
              "Keep employee information and employment records in one place.",
              "Run onboarding and offboarding, from invite to the last working day.",
              "Record attendance only from the approved office network, with corrections and work-from-home requests.",
              "Manage HR-defined leave types, balances, applications and one-level approvals.",
              "Capture daily timesheets separately from attendance, and flag differences between them.",
              "Run monthly payroll from each employee’s CTC with configurable components, and release secure payslips.",
              "Manage internal training and each employee’s progress.",
              "Give the System Admin, HR and employees the screens and dashboards that fit their role.",
              "Protect personal, employment and financial information with backend-enforced access control and an audit log.",
          ])]

# ---------------------------------------------------------------- 2
story += section("2. Application experiences")
story += [P("One application. What each person sees depends on their role: administration for the System Admin, the HR "
            "portal for HR, and self-service for everyone with the Employee role.")]
story += [P("A. HR portal", h2)]
story += table(["Module", "What HR can do"], [
    ["HR dashboard", "HR’s Home page: what’s waiting in each module, attendance today, headcount with joiners and leavers "
                     "(6-month chart), department and employment-type split, onboarding and exits, training, and a payroll "
                     "overview (the month due, the last finalised month’s totals, gross and net for 6 months) for those with "
                     "pay access."],
    ["Employee database", "Create and manage employee records: Employee ID, personal and contact details, emergency contacts, "
                          "employment details, department, designation, work location, shift, joining date, employment status, "
                          "bank details, encrypted PAN, documents and change history; search, filters and pages. There is no "
                          "reporting manager field."],
    ["Organisation", "Departments, designations and work locations. Items in use are switched off, never deleted."],
    ["Onboarding", "Add a new hire, who gets an invite and fills in a step-by-step form with documents. HR verifies each document, "
                   "sends anything back with a note, and activates the employee. A reminder before joining; HR can ask anyone to "
                   "complete onboarding again."],
    ["Offboarding", "Resignations and HR-started exits, an editable exit checklist ticked off by HR, and automatic sign-in "
                    "cut-off the day after the last working day. Records are kept."],
    ["Attendance", "Office networks, shifts, holidays, the day register, monthly report and CSV, corrections and "
                   "work-from-home / on-duty requests, and direct day corrections."],
    ["Leave", "Leave types and every rule of each, the leave year, balances (as a ledger), approvals, calendar, adjustments "
              "and reports."],
    ["Timesheets", "Projects and task categories, review and approval (one day or many), reopening, and reports by person, "
                   "project and category."],
    ["Payroll", "Salary components, each employee’s yearly CTC with dated revisions, the monthly run, finalising (which releases "
                "payslips), controlled reopening, register and bank files."],
    ["Training", "Build trainings from documents, links and text; assign to people or departments; automatic assignment to new "
                 "joiners; progress tracking and manual completion."],
], [0.22, 0.78])
story += [P("B. Employee self-service", h2)]
story += table(["Module", "What employees can do"], [
    ["Home", "Today’s attendance, leave balances, training to finish, the latest payslip, any timesheets not yet sent, "
             "and anything waiting for them."],
    ["My profile", "See their record; edit mobile, address and emergency contacts; see their own documents."],
    ["My attendance", "Check in and out on the office network; their month; correction and work-from-home requests."],
    ["My leave", "Balances and history; apply with a live day count; cancel eligible requests; attach documents."],
    ["My timesheets", "Fill in each day against projects and categories, save drafts, send, recall, see feedback and history."],
    ["My payslips", "View and download their own released payslips (CTC, employer contributions, gross, deductions, net). Never "
                    "anyone else’s."],
    ["My training", "Open assigned trainings, go through each step and tick it off; see due dates and what’s completed."],
], [0.22, 0.78])
story += [P("C. Administration (System Admin)", h2)]
story += table(["Screen", "Purpose"], [
    ["Users", "Every account that can sign in: add accounts (for example the first HR person), give and take away roles, "
              "deactivate, unlock, resend invites."],
    ["Roles", "The built-in roles, custom roles such as CEO or CFO (created here, with exactly the access ticked), and who "
              "approves HR’s own requests."],
    ["Audit log", "Every important action. Pay amounts are hidden from anyone without payroll access."],
    ["HR’s requests", "For the person chosen to approve HR’s own leave, timesheets and attendance requests (the System Admin "
                      "until someone else is chosen). Shows only HR’s requests."],
], [0.22, 0.78])

# ---------------------------------------------------------------- 3
story += section("3. User roles and authorization")
story += confirmed("Decided 11 November 2026. Three built-in roles; there is no Manager role and no reporting manager. "
                   "Managers do not stand between HR and employees: HR approves everyone’s requests. This replaces the first "
                   "version’s four roles and reporting-manager approvals.")
story += table(["Role", "Responsibilities"], [
    ["System Admin", "Administration only: user accounts, roles (including custom roles) and the audit log. No access to "
                     "employee records, onboarding, offboarding, attendance, leave, timesheets, payroll or training. Chooses "
                     "who approves HR’s own requests, and approves them until someone else is chosen. Not counted in HR’s "
                     "lists (directory, attendance, leave, payroll, training) unless also given the Employee role."],
    ["HR Admin", "Everything to do with employees and their work: records, organisation setup, onboarding, offboarding, "
                 "attendance, leave, timesheets, payroll and training. Approves everyone’s leave, timesheets and attendance "
                 "requests, except their own."],
    ["Employee", "Their own profile, attendance, leave, timesheets, payslips and training."],
    ["Custom roles", "Created by the System Admin when needed (for example CEO or CFO), with whatever access is ticked, up to "
                     "every module including pay. Only the System Admin creates or changes roles."],
], [0.22, 0.78])
story += [P("Approvals", h2),
          bullets([
              "HR approves every employee’s leave, timesheets and attendance requests (corrections, work from home, on duty).",
              "HR’s own requests go to one specific person the System Admin chooses, for example the CEO. Until someone is "
              "chosen, the System Admin decides them. That person sees only HR’s requests.",
              "The chosen person’s own requests go to HR like anyone else’s. The only HR person can’t be chosen, because nobody "
              "would be left to approve their own requests.",
              "Single-level approval: one decision, no chain.",
          ]),
          P("Authorization rules", h2),
          bullets([
              "Every rule is enforced by the backend on every request, not by hiding screens or buttons.",
              "Employees see only their own records. Anyone outside their scope gets “not found”, so IDs can’t be probed.",
              "Salary, payroll and payslips are limited to HR (and any custom role given pay access). The System Admin has none, "
              "and pay amounts are hidden from them in the audit log.",
              "Nobody approves their own requests, changes their own salary, employment details or roles, verifies their own "
              "onboarding or runs their own exit.",
              "Only a System Admin can grant the System Admin role, or any role that can manage users or roles. At least one "
              "System Admin always stays active.",
              "Important actions, and sensitive reads such as revealing a PAN or viewing a salary, are recorded in the audit log.",
          ])]

# ---------------------------------------------------------------- 4
story += section("4. Attendance – office network verification")
story += confirmed("Attendance counts only when the check-in comes from an approved office network. One office: Synosoft "
                   "Building, 2nd floor, Lakdipul, near Chicha’s Restaurant. Its ACT Fibernet public address 183.83.38.235 and "
                   "IPv6 range 2406:b400:d13:4434::/64 are entered as starting values; HR can change them.")
story += [P("How it works", h2),
          numbered([
              "The employee signs in and presses Check in.",
              "The backend compares the connection’s public IP with the office networks HR has set up. Forwarded-IP headers are "
              "trusted only from configured reverse proxies.",
              "On an approved network the check-in is recorded with its time and network. Otherwise it is refused with a clear "
              "message, and the attempt is logged so HR can spot a changed office IP.",
              "Check-out follows the same rule. It can be repeated; the latest counts.",
              "The day’s status is worked out from the person’s shift each time it is read: late, full day, half day or absent, "
              "on leave, holiday or weekly off.",
          ]),
          P("Confirmed rules", h2),
          bullets([
              "General shift: Monday to Friday 10:00–19:00; every Saturday 10:00–14:00 (half day); Sunday weekly off.",
              "HR can create other shifts and assign one to any employee. HR adds holidays; none are preset.",
              "Late: more than 15 minutes after the shift start (a shift setting). Full and half days are set per shift by time "
              "in the office.",
              "Work from home and on duty are requested and approved in advance; approved days count as present and check-in "
              "works from any network.",
              "Corrections for network outages or missed check-ins are requested by the employee and approved by HR; HR can also "
              "correct a day directly with a note, never their own.",
              "Opening or signing in to the HRMS never marks attendance.",
          ]),
          P("Limits we accept", h2),
          bullets([
              "A browser cannot read the Wi-Fi name or router address, so the system checks the office’s public IP. That proves the "
              "network, not the exact physical location.",
              "A VPN counts only if it leaves through the office IP; mobile hotspots and home connections are refused.",
          ]),
          P("Open", h2),
          bullets([
              "Is the office IPv4 address static? To be confirmed with ACT Fibernet before go-live.",
              "Should “left early” be flagged? Built and switched off until decided.",
          ])]

# ---------------------------------------------------------------- 5
story += section("5. Timesheets – separate but integrated")
story += confirmed("Timesheets are a separate module from attendance. Daily entry against projects and task categories that HR "
                   "sets up. HR approves (11 November 2026). A day is flagged when its hours and the time in the office differ by "
                   "more than 1 hour. Standard flow: draft, sent, approved, or sent back with a comment.")
story += table(["Attendance", "Timesheet"], [
    ["When was the employee in the office, and for how long?", "What did they spend that time on?"],
    ["Check-in, check-out and the day’s status.", "Entries of hours, project, category and description."],
    ["Used for presence and attendance administration.", "Used for work allocation, reports and approval."],
], [0.5, 0.5])
story += [P("Example: an employee is in the office 10:00–19:00. Their timesheet may show 4 hours on Project A, 2 hours on "
            "Project B, 1 hour of meetings and 1 hour of internal work."),
          P("Rules", h2),
          bullets([
              "Hours in 15-minute steps, at most 24 a day; a category and description on every entry, a project optional.",
              "Today and up to 30 days back. The employee can recall a sent day until it’s decided; HR can reopen an approved day "
              "with a reason. Every step shows in the day’s history.",
              "HR reviews one day or many at once; sending back needs a comment.",
              "Hours are compared with attendance when read and never forced to match. Flags: a difference over the limit (HR "
              "setting, default 60 minutes), time logged with no check-in or on a day of full leave.",
              "Payroll does not use timesheets; it would only if a confirmed pay rule required it.",
          ])]

# ---------------------------------------------------------------- 6
story += section("6. Payroll – monthly, from CTC")
story += confirmed("Monthly pay, on a calendar month. The employee record holds the yearly CTC. Payroll works CTC − employer "
                   "contributions = gross salary; gross − employee deductions = net pay; the full breakdown is stored and shown "
                   "on the payslip. HR prepares and finalises; there is no separate approval step. Finalising releases payslips.")
story += [P("Components", h2),
          P("HR defines every component as an earning, an employer contribution or a deduction, and how it is worked out: a fixed "
            "amount, a % of CTC, a % of another earning (with an optional cap), a % of gross (with an optional gross limit), the "
            "rest of the CTC, by gross range, or entered each month. An example Indian structure can be added in one click and "
            "changed: Basic, HRA, Special allowance, bonus; employer PF and ESI; PF, ESI, Professional Tax and TDS deductions."),
          P("Confirmed rules", h2),
          bullets([
              "PF, ESI, Professional Tax and TDS are built and switched off until HR or the accountant confirms the rates and "
              "who they apply to.",
              "Unpaid days use the calendar-day basis by default (monthly pay ÷ days in the month); HR can switch to working days.",
              "Unpaid days come from approved unpaid leave plus days HR adds; joining and leaving dates prorate the month.",
              "Amounts are in whole rupees, rounded half up.",
          ]),
          P("Monthly run", h2),
          numbered([
              "HR sets each employee’s yearly CTC, with dated revisions.",
              "HR starts the month’s payroll; everyone employed that month with a salary is included, and anyone without one "
              "is listed.",
              "The system works out each person’s pay and flags problems: “must fix” ones block finalising, “check” ones don’t.",
              "HR adds manual amounts (bonus, recoveries), extra unpaid days, or holds someone, then recalculates.",
              "HR finalises: the month is locked and each person’s payslip is released (on screen and as a PDF) with an email.",
              "To correct a month, HR reopens it with a reason. Finalising again releases a corrected version of each payslip.",
          ]),
          P("Access", h2),
          P("HR runs payroll. The System Admin has no payroll access. Nobody changes their own salary or their own line in a run. "
            "Viewing a salary and downloading the bank file are logged."),
          P("India-specific compliance", h2),
          P("Which statutory deductions apply, and at what rates, must be confirmed for YUVA, each employee and the period by a "
            "qualified payroll professional. Nothing statutory is switched on without that."),
          P("Open", h2),
          bullets([
              "Statutory rates and which apply (PF, ESI, PT, TDS) — before the first payroll.",
              "Salary component structure and proportions; the example is only a starting point — before the first payroll.",
              "Leave encashment, overtime, reimbursements and advances — added as manual items until needed.",
          ])]

# ---------------------------------------------------------------- 7
story += section("7. Leave management")
story += confirmed("Single-level approval by HR (11 November 2026); HR’s own leave goes to the person the System Admin chooses. "
                   "Leave policy is for the company to decide: HR adds each leave type and sets its rules in the app; nothing "
                   "is preset.")
story += [bullets([
    "Rules per leave type: days a year credited yearly or monthly (or granted by HR when needed), pro-rating for new joiners, "
    "carry forward (none, all or capped), half days, whether weekly offs and holidays count, negative balance, how far back "
    "people can apply, a supporting document above a number of days, and which employment types it applies to.",
    "The leave year is January–December by default; HR can change it until leave is taken.",
    "Balances are a ledger of credits, carry forward, lapses, HR adjustments (with a reason), leave taken and refunds. Requests "
    "waiting for a decision count as booked. Every change takes a lock, so two approvals can’t overspend.",
    "Employees apply with a live day count. HR approves or rejects (rejecting needs a reason) and is emailed when leave is "
    "requested; the employee is emailed with the decision.",
    "Waiting leave can be cancelled by the employee. Approved leave can be cancelled before it starts by the employee or HR, "
    "and once started HR can cut short the remaining days. Days come back to the balance.",
    "Approved leave shows as “On leave” in attendance. HR has a calendar of who’s away and a balances report with CSV.",
]),
    P("Open", h2),
    bullets(["The leave types and their rules (HR enters them; check against the Telangana Shops and Establishments Act) — "
             "before go-live.",
             "Should a Saturday (half-day shift) count as half a day of leave? Today it counts as one day."])]

# ---------------------------------------------------------------- 8
story += section("8. Onboarding, offboarding and the employee lifecycle")
story += [P("Onboarding", h2),
          bullets([
              "HR adds a new hire; their login is created with the Employee ID (YIS0001 format, never reused) and an invite with "
              "a temporary password is emailed. The temporary password must be replaced at first sign-in.",
              "The new hire completes personal details, address, emergency contact, bank details and documents, then submits. "
              "Until HR activates them, they can use only the onboarding screens.",
              "HR verifies or rejects each document (rejection needs a note) and activates them once every required document is "
              "verified. Activation also assigns the trainings marked for new joiners.",
              "Document types are configurable; HR marks which are required. Files are checked by content and stored securely.",
              "Existing staff can be added directly without onboarding.",
          ]),
          P("Offboarding", h2),
          bullets([
              "Employees can submit a resignation and withdraw it until HR accepts. HR accepts with the agreed last working day, "
              "or starts an exit directly.",
              "Each exit gets a checklist from HR’s template (knowledge handover, return of laptop and ID card, removal of system "
              "access, exit interview, final settlement), ticked off by HR.",
              "The day after the last working day the sign-in is switched off and the employee is marked as having left. The "
              "final month is paid in that month’s payroll run.",
              "Nothing is deleted. A rehire gets a new Employee ID; the old record is kept.",
          ])]

# ---------------------------------------------------------------- 9
story += section("9. Internal training")
story += confirmed("Training is managed internally; no external LMS. What the trainings contain is not decided yet, so the "
                   "module is flexible: HR builds trainings from any mix of documents, links and text and adds content in the "
                   "app when it is decided, without new development.")
story += [bullets([
    "A training is an ordered list of steps: an uploaded document (PDF, Word, Excel, PowerPoint, JPG or PNG), a link such as a "
    "video, or text written in the app. Draft, published, archived.",
    "HR assigns a published training to people, whole departments or both, with an optional due date; each person is emailed.",
    "Trainings marked for new joiners are assigned automatically when HR completes someone’s onboarding.",
    "Employees tick off each step; the training is complete when every step is ticked. HR can mark it complete by hand with a "
    "note (for example an in-person session). Overdue training is highlighted.",
    "HR tracks progress by training, department and status. Employees see only their own training and files.",
]),
    P("Open", h2),
    bullets(["The trainings’ content (HR adds it when decided).", "Reminders before the due date."])]

# ---------------------------------------------------------------- 10
story += section("10. Technology stack")
story += table(["Layer", "Technology (in use)"], [
    ["Frontend", "React, TypeScript, Vite, Tailwind CSS, TanStack Query; responsive down to phone width; light theme only, in YUVA’s brand colours"],
    ["Backend", "Python, FastAPI, REST APIs, Pydantic validation"],
    ["Database", "PostgreSQL 16, SQLAlchemy 2, Alembic migrations"],
    ["Files and email", "Stored files checked by content; email through SMTP (a mail catcher in development)"],
    ["Local running", "Docker Compose: database, mail catcher, API and web app"],
    ["Version control", "Git and GitHub"],
    ["Hosting", "<b>Open:</b> to be decided (Docker-based; Google Cloud Run is one option)"],
], [0.22, 0.78])
story += [P("A modular monolith: one backend with a module per business area, sharing one database.")]

# ---------------------------------------------------------------- 11
story += section("11. Architecture and data principles")
story += [bullets([
    "Modules: Administration, Employees, Onboarding, Offboarding, Attendance, Leave, Timesheets, Payroll, Training and "
    "self-service, with one source of truth for employee identity.",
    "All business rules and security checks live in the backend; the frontend only presents.",
    "Clear API contracts, consistent validation, and errors that say what to fix.",
    "Database constraints, transactions and row locks for critical operations such as balances and payroll.",
    "Effective-dated salaries; statuses such as attendance worked out when read, so rule changes apply consistently.",
    "Search, filters and pages wherever lists can grow.",
    "Configuration and secrets from environment variables; nothing sensitive in code or logs.",
    "Files served only after an authorisation check.",
    "An audit log of sensitive actions and important business changes.",
])]

# ---------------------------------------------------------------- 12
story += section("12. Security and privacy")
story += [bullets([
    "Passwords hashed; at least 10 characters with letters and numbers; lockout after 5 failed attempts for 15 minutes.",
    "Short-lived access tokens with refresh; deactivating someone or changing their roles ends their sessions.",
    "Backend-enforced, role- and record-level access on every request.",
    "PAN and bank account numbers encrypted and shown masked; revealing the full value is logged.",
    "Salary, payroll, payslips and documents limited to those authorised.",
    "Input validation and protection against common web vulnerabilities; uploads checked by content and size.",
    "The real client address is read only from trusted proxies.",
    "<b>Before production (Phase 11):</b> backups and recovery, monitoring, and a security review.",
])]

# ---------------------------------------------------------------- 13
story += section("13. Implementation roadmap and progress")
story += table(["Phase", "Scope", "Status"], [
    ["1 – Foundation", "Project setup, sign-in, first-login password change, password reset, roles, audit log, email, user "
                       "management, application shell", "Done"],
    ["2 – Employee database", "Employee records, organisation lists, profiles, documents, encrypted PAN, change history",
     "Done"],
    ["3 – Onboarding", "Invites, the new-hire form, document verification, activation, reminders", "Done"],
    ["4 – Offboarding", "Resignations, exits, checklist, automatic cut-off", "Done"],
    ["5 – Attendance", "Office network check-in, shifts, holidays, statuses, requests, corrections, reports", "Done"],
    ["6 – Leave", "Leave types and rules, balances ledger, applications, approvals, calendar, reports", "Done"],
    ["7 – Timesheets", "Daily entries, review, attendance comparison, reports", "Done"],
    ["8 – Payroll", "Components, CTC salaries, monthly run, finalising, payslips, corrections, files", "Done"],
    ["9 – Training", "Programs, steps, assignment, new joiners, progress", "Done"],
    ["Roles change", "System Admin / HR Admin / Employee, HR approvals, custom roles, approver for HR’s requests "
                     "(11 Nov 2026)", "Done"],
    ["10 – Dashboards", "HR dashboard as HR’s Home; employee Home with latest payslip and unsent timesheets", "Done"],
    ["11 – Production readiness", "Hosting, backups, monitoring, security review, operational documentation", "Next"],
], [0.24, 0.62, 0.14])
story += [P("Self-service screens are delivered with each module rather than in a separate phase.", small)]

# ---------------------------------------------------------------- 14
story += section("14. Development rules for Claude Code")
story += [numbered([
    "Analyse before implementing; inspect the repository and current architecture first.",
    "Do not assume a feature exists without finding it in the code.",
    "Do not invent business rules or silently resolve open questions; build configurable defaults and record them in "
    "docs/DECISIONS.md.",
    "Ask short, simple questions, one at a time, each with a suggested answer, when a decision matters.",
    "Do not change unrelated modules or refactor without a clear reason; keep changes focused.",
    "Keep frontend and backend contracts in step; check database constraints and migration safety.",
    "Build one approved phase or bounded task at a time.",
    "Test workflows end to end, including access rules and failure cases; no mock data in finished modules.",
    "Do not call a feature complete without evidence: automated tests and a click-through on desktop and phone.",
    "Document decisions, rules and known limits; keep this document and docs/DECISIONS.md in line with the system.",
    "Commit and push at the end of each phase.",
])]

# ---------------------------------------------------------------- 15
story += section("15. Working method")
story += [P("The first version asked for a full design before any code: repository assessment, requirements analysis, "
            "architecture, data model, role matrix, attendance and payroll designs, and a phased plan. That was delivered and "
            "approved, and each phase since has followed the same pattern:"),
          numbered([
              "Short questions on anything undecided for the phase, each with a suggested answer.",
              "Build: data model and migration, backend rules and API, tests, screens.",
              "Verify: the full automated test suite and click-through walkthroughs of every module, on desktop and phone.",
              "Record new rules in docs/DECISIONS.md, update the README, commit and push.",
          ])]

# ---------------------------------------------------------------- 16
story += section("16. Decision register")
story += table(["Topic", "Status"], [
    ["Organisation scope", "Confirmed: YUVA Intelli Solutions only; not multi-tenant."],
    ["Roles", "Confirmed (11 Nov): System Admin, HR Admin, Employee; custom roles added by the System Admin. No Manager role."],
    ["Reporting managers", "Confirmed (11 Nov): not used. Replaces the first version’s “employees have reporting managers”."],
    ["Dashboards", "Confirmed (11 Nov): HR’s Home is the HR dashboard; payroll part as described in section 2; employees’ "
                   "Home adds the latest payslip and unsent timesheets."],
    ["Approvals", "Confirmed (11 Nov): HR approves leave, timesheets and attendance requests; HR’s own go to the person the "
                  "System Admin chooses (the System Admin by default)."],
    ["Attendance verification", "Confirmed: office public IP check for check-in and check-out; one office; IP addresses entered. "
                                "Open: whether the IPv4 address is static."],
    ["Work schedules", "Confirmed: general shift Mon–Fri 10:00–19:00, Saturday 10:00–14:00, Sunday off; HR-defined shifts and "
                       "holidays. Open: whether to flag leaving early."],
    ["Timesheets", "Confirmed: daily; projects and categories from HR; HR approves; 1-hour difference flagged."],
    ["Leave", "Confirmed: one approval level by HR; policies set by HR in the app. Open: the leave types themselves."],
    ["Payroll model", "Confirmed: monthly, calendar month; yearly CTC on the record; CTC → gross → net with full breakdown; HR "
                      "finalises without a separate approval; payslips released on finalising."],
    ["Unpaid days", "Confirmed: calendar-day basis by default; working days available as a setting."],
    ["Statutory deductions", "Open: built and switched off until rates and applicability are confirmed by an accountant."],
    ["Salary structure", "Open: components and proportions (an example structure is provided)."],
    ["Training", "Confirmed: internal; flexible content; automatic for new joiners; HR assigns and tracks. Open: content."],
    ["Offboarding", "Confirmed: in scope; no sign-in after the last working day; records kept."],
    ["Aadhaar", "Open: not collected until the legal basis is confirmed."],
    ["Hosting", "Open: to be decided."],
], [0.26, 0.74])

# ---------------------------------------------------------------- 17
story += section("17. Instruction for continuing work")
story += note("Prompt for a new Claude Code session",
              "“Read docs/PROJECT_CONTEXT.pdf and docs/DECISIONS.md, then inspect the repository before doing anything. Act as "
              "Senior Software Architect and Technical Lead for the YUVA Intelli Solutions HRMS. Phases 1–10 and the roles change "
              "are built. Do not invent business rules or change confirmed ones. For the next phase, ask short questions one at a "
              "time with a suggested answer, then build, test end to end, update both documents, commit and push.”")

story += [P("Change history", h2)]
story += table(["Date", "Change"], [
    ["4 Nov 2026", "Version 1: initial requirements baseline."],
    ["4–10 Nov 2026", "Confirmed: Employee ID format, invites and first sign-in, offboarding scope, the office and its network, "
                      "the general shift, HR-defined shifts, holidays and leave policy, daily timesheets, the CTC payroll model, "
                      "statutory items switched off, calendar-day unpaid days, HR-only payroll with no approval step, flexible "
                      "training with automatic assignment to new joiners."],
    [REVISED, "Version 2. Roles changed to System Admin, HR Admin and Employee, with custom roles. Manager role and reporting "
              "managers removed; HR approves all requests and HR’s own go to a chosen person. Offboarding added to the modules; "
              "timesheets daily only; payroll approval step removed; roadmap renumbered to the phases as built and marked with "
              "progress; decision register and open items updated. Later the same day: Phase 10 dashboards (HR’s Home is the "
              "HR dashboard; payroll overview; employee Home additions). Then a UI review: a menu of modules with their pages, "
              "YUVA’s own look from yuva-ai.com (Indigo #454E87 with an orange accent, Outfit and Inter fonts), one date "
              "picker showing dates as “11 Nov 2026”, and the System Admin left out of HR’s lists unless also an employee. 12 Nov: dark mode removed (light only); the real YUVA logo on the sign-in page."],
], [0.2, 0.8])
story += [Spacer(1, 6), P("End of project context. This is a living baseline: update it, with docs/DECISIONS.md, whenever YUVA "
                          "Intelli Solutions approves new rules, workflows, architecture decisions or scope changes.", small)]


def page(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.6)
    canvas.line(18 * mm, 16 * mm, A4[0] - 18 * mm, 16 * mm)
    canvas.setFont(FONT, 7.8)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 11.5 * mm, f"Internal project requirements – version 2, revised {REVISED}")
    canvas.drawRightString(A4[0] - 18 * mm, 11.5 * mm, f"Page {doc.page}")
    if doc.page > 1:
        canvas.drawString(18 * mm, A4[1] - 12 * mm, "YUVA Intelli Solutions | HRMS Project Context")
        canvas.line(18 * mm, A4[1] - 14.5 * mm, A4[0] - 18 * mm, A4[1] - 14.5 * mm)
    canvas.restoreState()


doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=20 * mm, bottomMargin=22 * mm,
                        title="YUVA Intelli Solutions – HRMS Project Master Context (v2)", author="YUVA Intelli Solutions",
                        subject="HRMS requirements baseline")
doc.build(story, onFirstPage=page, onLaterPages=page)
print("wrote", OUT)
