# YUVA HRMS: standing rules for every task

These rules apply to every change in this repository, by a person or an AI assistant. Read this file before
starting any task. A task brief lists **what** to build; this file says **how**. Where a brief and this file
disagree, ask Abdul before going on.

## 1. Where the truth lives

- `docs/policies/`: the Director's approved HR policies (Leave and Attendance, Timesheets, Compensation and
  Payroll, Training). **Every business rule you build must match them.** If a brief, the code or a document
  disagrees with a policy, stop and ask Abdul. Where a policy is silent, follow only what the brief or
  `docs/DECISIONS.md` records as approved.
- `docs/DECISIONS.md`: confirmed business rules and why. A rule not there or in your task brief is not confirmed.
- `docs/BUSINESS_RULES.md`, `docs/FEATURES.md`: what the system does today.
- `docs/PROJECT_CONTEXT.pdf`: the original requirements.
- The task brief you were given (a Claude Doc link): the tasks, their checks and the rules for that piece of work.
- Never invent a business rule, permission, approval step, payroll formula or default. If the brief doesn't say,
  stop and ask.

## 2. Workflow

1. `git fetch origin`, check out the latest `main`, and create a new branch: `Rizwana/<topic>` (or `<name>/<topic>`).
   Never build on an old local copy or on a branch that has already been merged.
2. Read the brief, the relevant code and the tests. Then send Abdul a **short plan**: files, database changes,
   endpoints, permissions, tests, risks, and any question. **Wait for approval before writing code.**
3. **One commit per task** from the brief, with its test(s) in the same commit. Message: `feat(<module>): <what> (<task id>)`.
   Fixes after a review: one commit per fix, on top. Don't rewrite pushed commits.
4. Touch only what the task needs. No refactors, renames or "while I'm here" fixes. Report anything else you find
   in your hand-back note instead.
5. Push your branch. **Never merge into `main`** and never push to `main`. Merges happen after review.
6. If a part depends on work that isn't merged yet, don't build on it: say so in your plan and wait.

## 3. Database changes (Alembic)

- Before adding a migration, run `alembic heads` in `backend/`: it must show **exactly one head**. Number yours
  after it (`0036_<what>.py`, `revision = "0036"`, `down_revision = "0035"`).
- If `main` gained new migrations while you worked: update your branch from `main`, rename your files to follow
  the new head, and update both `revision` and `down_revision`. Check `alembic heads` again (one head).
- Every migration has a working `downgrade()`. Test on a fresh database: `upgrade head`, `downgrade` to the
  previous head, `upgrade head` again.
- Never overwrite data HR may have changed (settings, shifts, leave types). Update a row only when it still has
  the old default values, or change only the default in code.
- After any schema change, regenerate the schema doc:
  `cd backend && PYTHONPATH=. python scripts/schema_doc.py > ../docs/DATABASE_SCHEMA.md`.

## 4. Security and access (checked in every review)

- **The server enforces every rule.** Anything the screen hides or blocks must also be refused by the API.
  Never rely on the frontend for permissions or business rules.
- Check permissions on every endpoint (`require(...)` and the relation: self, manager, HR).
- **Managers** act only on their **direct reports**, and never see personal data (documents, bank, PAN, date of
  birth, address, emergency contacts, personal email, pay, training progress). Someone else's record gives **404**.
- Nobody approves, changes or processes their own request, salary or record.
- **Approvals always have someone to act.** If the employee has no active reporting manager (none set, account
  switched off, left, or not a manager), HR decides and HR is notified. Never leave a request with no approver.
  HR's own requests go to the chosen person (`approvals.goes_to_named`).
- **Uploads** are judged by their contents (`employees._sniff`, PDF/JPG/PNG unless the brief says otherwise),
  never by file name or browser type; names cleaned with `employees._safe_filename`; 10 MB limit. Downloads are
  checked by relation the same way as the record.
- Every important action goes in the audit log (`audit.record`). Pay amounts are never in logs or notifications.
- Sensitive values (PAN, bank account) stay encrypted and masked; full views are logged.

## 5. Lessons from past reviews

- Run `npm run build` as well as `npm test`: tests have passed while the build was broken.
- Tests use dates **relative to today** (`org_today()`), never fixed dates; fixed dates break as time passes.
- Once something is approved or finalised (payslips, approved timesheets, letters), save a snapshot. Later edits
  must not change it silently; changing it needs a reopen with a reason.
- A new rule applies from a clear date. Don't recalculate balances, pay or history backwards.
- Use status names that match the flow (`returned`, not `rejected`, for something sent back to be fixed).
- When a change replaces an old behaviour, switch off every place that showed the old one (Home cards, counters,
  emails, reports).
- Keep a rule that will change later in **one function**, so the later change touches one place.
- Every check in the brief gets a test. Add tests for the manager and HR permission cases, not only the happy path.

## 6. Screens

- Every changed screen works on a phone (360 px wide) and a laptop. The app is used as a phone app (PWA).
- Use the existing components and patterns; no redesigns unless the brief asks.
- Loading, empty, error and success states; disable buttons while saving to stop double submits.
- Plain words in labels and messages; error messages say what to do next.

## 7. Before hand-back

On a **clean** test database (Postgres, name ending in `_test`; see README "Tests"):

```
cd backend && ruff check app tests && pytest -q
cd frontend && npm run lint && npm test && npm run build
```

All must pass (lint warnings in files you didn't touch are fine). These are the same checks GitHub runs.

## 8. Hand-back note

Send Abdul a short note:

1. **Built:** each task id and its commit.
2. **Tests:** the results of the five commands above, and the new tests added.
3. **Migrations:** numbers, and that upgrade and downgrade were checked.
4. **Open:** anything not done, unsure, or found outside the task.

Then wait for the review. Don't start the next part until the review is done, unless Abdul says so.
