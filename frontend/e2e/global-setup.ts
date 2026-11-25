/**
 * Runs once before the browser tests: creates fresh test accounts with backend/scripts/e2e_seed.py
 * and saves them where the tests read them (e2e/.accounts.json, not committed).
 *
 * By default it runs the script inside the Docker API container. Set E2E_SEED_CMD to run it another way,
 * e.g. E2E_SEED_CMD="cd ../backend && python -m scripts.e2e_seed" when the API runs outside Docker.
 */
import { execSync } from 'node:child_process'
import { writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const SEED = process.env.E2E_SEED_CMD ?? 'docker compose exec -T api python -m scripts.e2e_seed'

export default function globalSetup() {
  const out = execSync(SEED, { encoding: 'utf8', cwd: fileURLToPath(new URL('..', import.meta.url)) })
  const json = out.trim().split('\n').pop() ?? ''
  JSON.parse(json) // fail here, clearly, if the script printed something else
  writeFileSync(fileURLToPath(new URL('.accounts.json', import.meta.url)), json)
}
