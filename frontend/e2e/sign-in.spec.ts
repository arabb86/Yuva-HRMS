import { expect, test } from '@playwright/test'

import { accounts, signIn } from './helpers'

test('a wrong password is refused with a clear message', async ({ page }) => {
  const a = accounts()
  await page.goto('/login')
  await page.getByLabel('Employee ID').fill(a.employee.id)
  await page.getByLabel('Password', { exact: true }).fill('not-the-password')
  await page.getByRole('button', { name: 'Sign in' }).click()

  await expect(page.getByText('The Employee ID or password is incorrect.')).toBeVisible()
  await expect(page).toHaveURL(/\/login/)
})

test('the right password opens the app', async ({ page }) => {
  const a = accounts()
  await signIn(page, a.employee.id, a.password)

  await expect(page.getByText(a.employee.id).first()).toBeVisible()
})
