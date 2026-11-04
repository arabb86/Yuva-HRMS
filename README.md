# YUVA HRMS

Internal Human Resource Management System for YUVA Intelli Solutions.

**Status: Phase 1 (Foundation) complete.** Sign-in, first-login password change, password reset,
roles and permissions, the audit log, SMTP email, and Super Admin user management work end to end.
Later modules (employees, onboarding, attendance, leave, timesheets, payroll, training) arrive in
phases; see [`docs/DECISIONS.md`](docs/DECISIONS.md) and the design package.

## Layout

```
backend/    FastAPI + SQLAlchemy + PostgreSQL (all business rules and security checks)
frontend/   React + TypeScript + Vite + Tailwind (presentation only)
docs/       Project context and the decision log
docker-compose.yml   Local stack: Postgres, mail catcher, API, web
```

## Run it locally

### Option A: Docker (simplest)

```bash
docker compose up --build
```

- Web app: http://localhost:5173
- API docs: http://localhost:8000/api/docs
- Caught emails (nothing is really sent): http://localhost:8025

On first start the API creates the first Super Admin and prints its **Employee ID** (`YIS0001`) and
**temporary password** in the `api` container log (`docker compose logs api`). The invite email also
appears in the mail catcher.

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
uvicorn app.main:app --reload --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173, proxies /api to :8000
```

With `EMAIL_BACKEND=console` (the default), emails are printed to the API log instead of sent.

## First sign-in

1. Open http://localhost:5173 and sign in as `YIS0001` with the temporary password.
2. Choose your own password (required before anything else).
3. Go to **Users** and add the first HR Admin. They get an email with their Employee ID,
   a temporary password (valid 72 hours, single use) and the sign-in link.

## Tests

```bash
cd backend && pytest -q          # needs a Postgres database named yuva_hrms_test
cd frontend && npm run lint && npm run build
```

CI (`.github/workflows/ci.yml`) runs both on every push and pull request.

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

- Set `ENVIRONMENT=production`, a random `JWT_SECRET` (32+ chars), `COOKIE_SECURE=true`, `EMAIL_BACKEND=smtp`.
- Serve the web app and `/api` from the same domain over HTTPS.
- Set `FORWARDED_ALLOW_IPS` to the load balancer's address only.
- Configure SPF/DKIM for the sending domain so invites aren't marked as spam.
- Backups, monitoring and a restore test.
