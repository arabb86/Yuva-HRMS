import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { expect, type Page } from '@playwright/test'

/** The accounts global-setup.ts created for this run. */
export type Accounts = {
  password: string
  hr: { id: string; name: string }
  employee: { id: string; name: string }
  hire: { id: string; name: string }
  leave_type: string
  project: string
  category: string
}

export function accounts(): Accounts {
  return JSON.parse(readFileSync(fileURLToPath(new URL('.accounts.json', import.meta.url)), 'utf8'))
}

/** Sign in through the real sign-in page and wait until the app has opened. */
export async function signIn(page: Page, employeeId: string, password: string) {
  await page.goto('/login')
  await page.getByLabel('Employee ID').fill(employeeId)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).not.toHaveURL(/\/login/)
}

export async function signOut(page: Page) {
  await page.context().clearCookies()
  await page.goto('/login')
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "2026-12-07" → "7 Dec 2026", the way the app shows dates. */
export function showDate(isoDate: string) {
  const [y, m, d] = isoDate.split('-').map(Number)
  return `${d} ${MONTHS[m - 1]} ${y}`
}

/** Pick a date in the app's date picker for the field with this label. */
export async function pickDate(page: Page, label: string | RegExp, isoDate: string) {
  const [y, m] = isoDate.split('-').map(Number)
  // The date field is a button that opens the picker; it's named after the field's label.
  await page.getByRole('button', { name: label, exact: typeof label === 'string' }).click()
  const picker = page.getByRole('dialog', { name: 'Choose a date' })
  await picker.getByLabel('Year', { exact: true }).selectOption(String(y))
  await picker.getByLabel('Month', { exact: true }).selectOption(String(m - 1))
  await picker.getByRole('button', { name: showDate(isoDate), exact: true }).click()
}

/** The next weekday (Mon–Fri) at least `daysAhead` days from today, as YYYY-MM-DD. */
export function nextWeekday(daysAhead: number) {
  const d = new Date()
  d.setDate(d.getDate() + daysAhead)
  while (d.getDay() === 0 || d.getDay() === 6) d.setDate(d.getDate() + 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
