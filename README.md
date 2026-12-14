# YUVA HRMS

Internal Human Resource Management System for YUVA Intelli AI Solutions Pvt Ltd.

**Status: Phase 10 (Dashboards) complete; UI review fixes and YUVA brand look in progress.**

- Phase 1: sign-in, first-login password change, password reset, roles and permissions, the audit log,
  SMTP email, and System Admin user management.
- Phase 2: departments, designations and work locations; full employee records; My profile and the HR
  directory; documents; encrypted PAN; change history per employee.
- Phase 3: new-hire onboarding. HR adds a new hire, who gets an invite, sets their password and completes a
  step-by-step form (personal details, address, emergency contact, bank details, documents), then submits.
  HR verifies each document and either activates them or sends it back with a note. One reminder email at a
  configurable offset from the joining date; HR can also ask any employee to complete onboarding again.
- Phase 4: offboarding. Employees submit a resignation (and can withdraw it until HR accepts); HR accepts it
  with the agreed last working day, or starts an exit directly. Each exit gets a checklist from an editable
  template, ticked off by HR. The day after the last working day the sign-in is switched off
  automatically and the person is marked as having left. Records are kept.
- Phase 5: attendance. Check-in and check-out only from an approved office network (public IP or range),
  judged against each person's shift: late after the grace period, full day, half day or absent by time in
  the office. HR manages office networks, shifts (per-weekday hours, assigned per employee), holidays and
  the "left early" rule. Employees request corrections or work-from-home / on-duty days; the reporting
  HR approves. Day register, monthly report with CSV export.
- Phase 6: leave. HR defines every leave type and its rules (days a year, yearly or monthly credit,
  pro-rating, carry forward, half days, counting weekly offs and holidays, negative balances,
  backdating, supporting documents, who it applies to) and the leave year. Balances are a ledger of
  credits, carry forward, lapses, HR adjustments, leave taken and refunds. Employees apply with a live
  day count; HR approves, notified by email. Cancelling returns days; a leave that has started can be cut short by
  HR. Approved leave shows as "On leave" in attendance. Team calendar, balances report with CSV.
- Phase 7: timesheets. A daily record of work (hours and a description) against HR's projects and task
  categories, filled in up to 30 days back. Draft, sent (locked), approved (final) or sent back with a
  comment; the employee can recall a day before it's decided. HR reviews, one day or many at once, and can
  reopen an approved day. Each day is compared with
  attendance and flagged when they differ by more than HR's limit (1 hour by default), but nothing is
  blocked. Reports by person, project and category, with a CSV of all entries.
- Phase 8: payroll. HR defines the salary components (earnings, employer contributions, deductions) and
  how each is worked out; an example Indian structure can be added and changed, with PF, ESI, Professional
  Tax and TDS switched off until confirmed. Each employee has a yearly CTC with dated revisions and their
  own switches. A month's run works CTC → employer contributions → gross → deductions → net for everyone,
  reduced for unpaid leave and part months (calendar or working days), with manual amounts, extra unpaid
  days and holds, and flags problems. HR finalises it (no separate approval), which locks it and releases
  payslips (on screen and PDF) with an email; reopening needs a reason and re-releases a corrected version.
  Register and bank-transfer CSVs. The System Admin can't see pay; nobody changes their own.

- Phase 9: training. HR builds a training as an ordered list of steps (an uploaded document, a link such
  as a video, or text written in the app), publishes it and assigns it to people, whole departments or
  both, with an optional due date. Trainings marked for new joiners are assigned automatically when HR
  completes someone's onboarding. Employees get an email, tick off each step and finish when all are
  ticked; HR can mark someone complete with a note. Overdue training is highlighted. HR tracks progress by
  training, department and status.

- Roles (11 Nov 2026): three built-in roles. The System Admin manages user accounts, roles and the audit
  log, and nothing about employees or pay. HR does all employee work and approves everyone's leave,
  timesheets and attendance requests; HR's own requests go to one person the System Admin chooses (the
  System Admin until then). The System Admin can add custom roles such as CEO or CFO and choose what each
  can see and do. There is no Manager role and no reporting manager.

- Phase 10: dashboards. HR's Home is the HR dashboard: what's waiting for them in each module, attendance
  today, people (headcount, joiners and leavers, a 6-month headcount chart, departments and employment
  types), onboarding and exits, training, and payroll (the month due, the last finalised month's totals
  and a 6-month gross and net chart) for those with pay access. Employees' Home adds their latest payslip
  and any timesheets not yet sent.

Next: production readiness (Phase 11); see [`docs/DECISIONS.md`](docs/DECISIONS.md).

## Layout

```
backend/    FastAPI + SQLAlchemy + PostgreSQL (all business rules and security checks)
frontend/   React + TypeScript + Vite + Tailwind (presentation only)
docs/       Project context, the decision log, features, tech stack, database schema and the daily progress log (PROGRESS.md)
docker-compose.yml   Local stack: Postgres, mail catcher, API, web
```

## Run it locally

### Option A: Docker (simplest)

```bash
# Once per computer: create the volumes for the database and uploaded files
docker volume create yuva-hrms_pgdata
docker volume create yuva-hrms_files

docker compose up --build
```

- Web app: http://localhost:5173
- API docs: http://localhost:8000/api/docs
- Caught emails (nothing is really sent): http://localhost:8025

On first start the API creates the first System Admin and prints its **Employee ID** (`YIS0001`) and
**temporary password** in the `api` container log (`docker compose logs api`). The invite email also
appears in the mail catcher.

**Keeping your local data safe**

- The database and uploaded files are in external volumes, so `docker compose down` (with or without `-v`)
  never deletes them. Deleting them takes `docker volume rm yuva-hrms_pgdata yuva-hrms_files`, on purpose only.
- Back up before anything risky (switching to a branch with older migrations, downgrading, resetting):

  ```bash
  docker compose exec db pg_dump -U yuva yuva_hrms > backup.sql                # back up
  docker compose exec -T db psql -U yuva -d yuva_hrms < backup.sql             # restore into an empty database
  ```
- If the API stops with "Can't locate revision", the database is newer than the code you switched to.
  Switch back to your branch; don't reset the database.
- Never run the tests inside the `api` container: the tests refuse any database whose name doesn't end in `_test`.

### Option B: without Docker

Needs Python 3.12+, Node 22+ and PostgreSQL 16.

```bash
# Backend
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # then edit DATABASE_URL and JWT_SECRET
createdb yuva_hrms
alembic upgrade head
python -m app.seed              # prints YIS0001 and its temporary password once
uvicorn app.main:app --reload --port 8000 --no-proxy-headers

# Frontend (second terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173, proxies /api to :8000
```

With `EMAIL_BACKEND=console` (the default), emails are printed to the API log instead of sent.

## Sending real email (optional, works on localhost)

By default every email lands in Mailpit (http://localhost:8025) and nothing is really sent.
To send real email, create `backend/.env` (private: git-ignored, never committed). It overrides `backend/docker.env`.

### YUVA's Microsoft 365 mailbox (hr@yuva-ai.com)

Emails go out as **YUVA HR <hr@yuva-ai.com>** through Microsoft 365. The API signs in with OAuth: it swaps the
client ID and secret of the **YUVA HRMS Mailer** app (Microsoft Entra) for a short-lived token. No mailbox password is
used, and nobody signs in by hand. (Password sign-in to Microsoft 365 SMTP is switched off by default from the end of
December 2026.)

```
EMAIL_BACKEND=smtp
SMTP_AUTH=microsoft
SMTP_HOST=smtp.office365.com
SMTP_PORT=587
SMTP_STARTTLS=true
SMTP_SSL=false
SMTP_USERNAME=hr@yuva-ai.com
SMTP_PASSWORD=
EMAIL_FROM=YUVA HR <hr@yuva-ai.com>
MS_TENANT_ID=6f431991-0cd2-4a53-a7be-fc0421c89cd3
MS_CLIENT_ID=3460da79-0b6a-441a-9fa9-07b4c9068cd2
MS_CLIENT_SECRET=<the secret's Value from Entra>
```

1. Restart the API so it reads the file: `docker compose up -d api`
2. Send a test: `docker compose exec api python -m app.mailtest your-own@address.com`.
   If it fails, it says why in plain words (wrong secret, SMTP switched off for the mailbox, missing permission).

**If the test fails with `5.7.3 Authentication unsuccessful`,** see what Microsoft put in the token (prints no secret):

```
docker compose exec api python -c "import base64,json;from app.core.config import get_settings;from app.services import ms_oauth;p=ms_oauth.get_token(get_settings()).split('.')[1];c=json.loads(base64.urlsafe_b64decode(p+'='*(-len(p)%4)));print('aud  ',c.get('aud'));print('oid  ',c.get('oid'));print('roles',c.get('roles'))"
```

It should print `aud https://outlook.office365.com`, `oid` = the Object ID used in step 4 below, and
`roles ['SMTP.SendAsApp']`. `roles None` means admin consent wasn't granted (step 3: the permission shows
"Not granted"); a different `oid` means the Object ID came from App registrations instead of Enterprise applications.

**One-time Microsoft setup (done 20–24 Nov 2026 by admin@yuva-ai.com).** Needed again only for a new tenant or mailbox:

1. Microsoft 365 admin center → Users → HR Department → Mail → Manage email apps: tick **Authenticated SMTP**.
2. Entra → App registrations → **YUVA HRMS Mailer** (single tenant, no redirect URI); a client secret (24 months).
3. API permissions → Office 365 Exchange Online → Application → **SMTP.SendAsApp**, then **Grant admin consent**.
4. Exchange Online PowerShell (`Connect-ExchangeOnline`), with the Object ID from Entra → *Enterprise applications*:
   ```
   New-ServicePrincipal -AppId <client ID> -ObjectId <Object ID> -DisplayName "YUVA HRMS Mailer"
   Add-MailboxPermission -Identity hr@yuva-ai.com -User <Object ID> -AccessRights FullAccess
   ```
   The app can send only from hr@yuva-ai.com; it can't read mail (its only permission is SMTP.SendAsApp).
5. Domain records for yuva-ai.com: SPF (Microsoft), DKIM switched on in Microsoft Defender (two CNAMEs) and DMARC
   (`v=DMARC1; p=none; rua=mailto:admin@yuva-ai.com`), so emails aren't marked as spam.

**The client secret expires** (24 months from when it was made; the date is in Entra under Certificates & secrets).
Before then, create a new secret, put it in `MS_CLIENT_SECRET` and restart, or emails stop.

### Gmail (earlier setup, 14 Nov 2026)

`SMTP_AUTH=password`, `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_STARTTLS=true`, the Gmail address in
`SMTP_USERNAME` and `EMAIL_FROM`, and a 16-letter Google App Password (Google Account → Security → App passwords;
needs 2-Step Verification) in `SMTP_PASSWORD`.

Links in the emails point to `FRONTEND_URL` (http://localhost:5173), which opens only on this computer;
real new joiners need the hosted address (Phase 11). Delete `backend/.env` to go back to Mailpit.

## First sign-in

1. Open http://localhost:5173 and sign in as `YIS0001` with the temporary password.
2. Choose your own password (required before anything else).
3. Go to **Users** and add the first HR Admin. They get an email with their Employee ID,
   a temporary password (valid 72 hours, single use) and the sign-in link.

## Tests

### Unit and component tests

```bash
# Backend unit tests (needs a Postgres database named yuva_hrms_test; they empty it on every run
# and refuse to run on any database whose name doesn't end in _test)
cd backend && pytest -q

# Frontend unit and component tests (Vitest + React Testing Library)
cd frontend && npm test
```

### Browser end-to-end tests (Playwright)

Runs the 4 key business flows against the running local Docker stack (`docker compose up`); details in `frontend/e2e/README.md`:
1. Sign-in, including wrong password rejection.
2. New-hire onboarding: filling personal, address, emergency contact, bank details and submitting to HR.
3. Leave application: employee applies, HR approves, and balance updates.
4. Timesheets: employee logs daily work hours, sends for approval, and HR approves.

```bash
cd frontend
npx playwright test
```

### Full local verification

```bash
cd backend && ruff check app tests && pytest -q
cd frontend && npm run lint && npm test && npm run build
```

CI (`.github/workflows/ci.yml`) runs backend checks (`ruff`, `pytest`) and frontend checks (`lint`, `test`, `build`) on every push to `main` and pull request.

## Trying attendance locally

On your own machine the app sees your connection as a local or Docker address, not the office IP, so
check-in is refused at first (that's the rule working). Sign in as HR, open **Attendance → Settings**,
and press **Add this network** next to "Your connection". Check-in then works from your machine.
Remove that entry again before go-live.

## Who sees what

| | System Admin | HR Admin | Employee |
| --- | --- | --- | --- |
| User accounts, roles, audit log | Yes | — | — |
| Employee records, onboarding, offboarding | — | Everyone | Own profile |
| Attendance, leave, timesheets, training | — | Everyone, and approves | Own |
| Payroll and payslips | — | Yes | Own payslips |
| HR's own leave, timesheets, attendance requests | Approves, until someone else is chosen | — | — |

Custom roles (CEO, CFO, ...) get whatever the System Admin ticks. Nobody changes their own roles,
employment details or salary, or approves their own requests.

Until HR completes their onboarding, a new hire can use only the onboarding screens; the server refuses
everything else.

People outside someone's scope get "not found", so employee IDs can't be probed. Revealing a full PAN
and downloading a document are recorded in the change history.

## Background jobs

The onboarding reminder runs inside the API every hour by default (`RUN_SCHEDULER=true`). On a host that
scales to zero (such as Cloud Run), set `RUN_SCHEDULER=false` and call `python -m app.jobs` from a scheduler
(Cloud Scheduler or cron) instead. Running it more than once is safe: each person gets one reminder.

## Security model (Phase 1)

- Passwords hashed with Argon2id. Temporary passwords are random, single-use and expire.
- Access tokens (15 min) are kept in browser memory only. Refresh tokens are HTTP-only,
  `SameSite=Strict` cookies, stored hashed, rotated on every use; replaying an old one ends the session chain.
- Lockout after repeated failed sign-ins (5 by default, 15 minutes).
- Every request is authorized on the server by permission. The UI only mirrors it.
- Changing a password, role or active status invalidates existing sessions immediately.
- Security events and account changes go to an append-only audit log. Secrets are never logged.

All thresholds are environment settings (`backend/.env.example`), not confirmed business rules.

## Production checklist (before go-live, Phase 11)

- Set `ENVIRONMENT=production`, a random `JWT_SECRET` (32+ chars), `COOKIE_SECURE=true`, `EMAIL_BACKEND=smtp` with the Microsoft 365 settings above (`MS_CLIENT_SECRET` in the host's secret store, not in a file), and `FRONTEND_URL` set to the hosted address.
- Set a real `FIELD_ENCRYPTION_KEY` and back it up with the database (without it, stored PANs and bank account numbers can't be read).
- Move document storage to cloud object storage (Google Cloud Storage) and include it in backups.
- Serve the web app and `/api` from the same domain over HTTPS.
- Set `TRUSTED_PROXIES` to the address range of the load balancer / reverse proxy in front of the API, and
  nothing else. Then check Attendance → Settings from the office: "Your connection" must show the office's
  public IP. If it shows a private address, the proxy isn't trusted; if `TRUSTED_PROXIES` is too wide,
  people can fake their address.
- Confirm with the internet provider (ACT Fibernet) that the office IPv4 address is **static**, and check
  both office network entries against what Attendance → Settings shows from the office.
- Configure SPF/DKIM for the sending domain so invites aren't marked as spam.
- Backups, monitoring and a restore test.
