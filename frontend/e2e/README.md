# Browser tests (Playwright)

Four flows run in a real Chrome against the running app (added 25 Nov 2026):

| File | What it checks |
| --- | --- |
| `sign-in.spec.ts` | A wrong password is refused with a clear message; the right one opens the app |
| `onboarding.spec.ts` | A new hire fills in all 6 steps (required fields, PAN in capitals, +91 mobile, re-entered account number) and sends it to HR |
| `leave.spec.ts` | An employee applies for a day of leave, HR approves it, and the balance goes from 10 to 9 |
| `timesheet.spec.ts` | An employee fills in and sends today's timesheet, and HR approves it |

## Run them

1. Start the app: `docker compose up -d` (from the project folder).
2. From `frontend`, once: `npm install`.
3. From `frontend`: `npx playwright test`

That's all. Before the tests start, `global-setup.ts` runs `backend/scripts/e2e_seed.py` in the API container. It creates
fresh test accounts named "E2E …" (an HR admin, an employee with 10 days of "E2E Leave", and a new hire), plus an
"E2E Project" and "E2E Work" category. **Use a development database only**: the script refuses to run in production.

Useful options:

- `npx playwright test --headed` shows the browser while the tests run.
- `npx playwright test leave` runs only the leave test.
- `npx playwright show-report` opens the last report; a failed test keeps a screenshot and a trace you can step through.

## Settings (only if your setup differs)

| Variable | Default | When to change it |
| --- | --- | --- |
| `E2E_BASE_URL` | `http://localhost:5173` | The web app runs on another address |
| `E2E_SEED_CMD` | `docker compose exec -T api python -m scripts.e2e_seed` | The API runs outside Docker, e.g. `cd ../backend && python -m scripts.e2e_seed` |
| `PLAYWRIGHT_CHROME` | the installed Chrome | Use another Chrome, or run `npx playwright install chromium` and point this at it |

These tests are not part of GitHub's automatic checks yet, because they need the whole app and a database running.
The quick tests (`npm test`) are.
