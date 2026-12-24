# YUVA HRMS: technical overview

Short summary of how the system is built (24 Dec 2026). Features are in docs/FEATURES.md; business rules in docs/DECISIONS.md.

## Architecture

- **Modular monolith:** one backend application and one web app, with one PostgreSQL database.
- **Modules:** auth, employees (with document requests), onboarding, offboarding, attendance, leave, timesheets (daily up to Dec 2026, monthly from Jan 2027), payroll, reimbursements, training, team (for managers), notifications, dashboard and admin, each with its own models, rules and API.
- **REST API** under `/api/v1`. The web app talks only to this API.
- **Single organisation**, not multi-tenant.

## Frontend (web app)

| Area | Technology |
| --- | --- |
| Language | TypeScript |
| Framework | React 19 |
| Build tool | Vite |
| Styling | Tailwind CSS v4, YUVA brand colours as design tokens |
| Data fetching | TanStack Query |
| Routing | React Router |
| Forms and validation | React Hook Form + Zod |
| Icons | Lucide |
| Animation | Motion (Home greeting only) |
| Fonts | Outfit (headings) and Inter (text), served with the app |
| Linting | oxlint |

## Backend (API)

| Area | Technology |
| --- | --- |
| Language | Python 3.13 |
| Framework | FastAPI, run by Uvicorn |
| Database access | SQLAlchemy 2 |
| Database changes | Alembic migrations (52 on 21 Dec 2026, one chain) |
| Validation | Pydantic v2 |
| Settings | Environment variables (pydantic-settings) |
| PDFs | ReportLab: payslips, the offer letter, and the relieving and experience letters |
| Email | SMTP, branded HTML emails sent in the background with retries. Real email: Microsoft 365 (hr@yuva-ai.com, smtp.office365.com) with OAuth sign-in (client-credentials token, XOAUTH2), no mailbox password |
| Background jobs | Built-in scheduler (completing exits, leave credits, pruning notifications, onboarding and probation reminders, deleting a cancelled onboarding's documents, training overdue reminders and escalations); can run separately with `python -m app.jobs`. The monthly timesheet deadline reminder is built but not yet scheduled |
| Linting | Ruff |

## Database and files

- **PostgreSQL 16.** The full schema is in docs/DATABASE_SCHEMA.md, regenerated after every database change.
- Uploaded documents are stored on disk, outside the web folder (and in SharePoint when that is switched on). Every download goes through the API and is permission-checked.
- Nothing is deleted: records are switched off or marked as exited instead.

## Security

- Sign-in with Employee ID and password. Passwords are hashed with **Argon2**.
- Short-lived access token (JWT, 15 minutes) and a refresh token in a secure, HTTP-only cookie (7 days).
- Lockout after 5 failed attempts, password rules, and temporary passwords that must be changed.
- Role-based access with fine-grained permissions, checked on the server for every request.
- PAN and bank account numbers encrypted at rest (**Fernet**, AES) and shown masked. Every full view is logged.
- Audit log of every important action.
- The office-network check for attendance reads the real client address safely (trusted proxies only).
- In production the app refuses to start with default secrets or insecure cookies.

## Testing

- **Backend:** 242 automated tests (pytest, 21 Dec 2026) covering business rules and permissions for every module. Ruff checks the code style.
- **Web app:** 55 unit tests (Vitest) and oxlint; TypeScript checks on every build, plus browser walkthroughs of every module during development (Playwright).
- **GitHub check:** on every push to main and every pull request, it runs the code-style checks, the backend tests, the web app lint, tests and build.

## Development setup

- **Docker Compose** runs everything locally: PostgreSQL, the API, the web app and **Mailpit**, a local inbox that catches emails.
- Start with `docker compose up --build`:
  - Web app: http://localhost:5173
  - API docs: http://localhost:8000/api/docs
  - Caught emails: http://localhost:8025
- Code is on GitHub (`arabb86/Yuva-HRMS`, branch `main`).

## Not decided yet (Phase 11)

- Hosting, backups, monitoring and the security review. (Email provider decided 24 Nov 2026: Microsoft 365.)
