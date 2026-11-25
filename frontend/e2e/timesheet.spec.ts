import { expect, test } from '@playwright/test'

import { accounts, signIn, signOut } from './helpers'

test('an employee fills in and sends today’s timesheet, and HR approves it', async ({ page }) => {
  const a = accounts()

  // The employee logs 7 hours against the E2E project and sends it.
  await signIn(page, a.employee.id, a.password)
  await page.goto('/me/timesheets')
  await page.getByRole('button', { name: /Fill in today/ }).click()
  await page.getByLabel('Project, row 1').selectOption({ label: a.project })
  await page.getByLabel('Category, row 1').selectOption({ label: a.category })
  await page.getByLabel('Hours, row 1').fill('7')
  await page.getByLabel('What you did, row 1').fill('E2E test: wrote browser tests')
  await page.getByRole('button', { name: 'Send for approval' }).click()
  await expect(page.getByText(/Waiting for approval/).first()).toBeVisible()
  await signOut(page)

  // HR finds it under Review › Waiting, ticks it and approves it.
  await signIn(page, a.hr.id, a.password)
  await page.goto('/hr/timesheets')
  const card = page.getByText(a.employee.name).locator('xpath=ancestor::*[.//input[@type="checkbox"]][1]')
  await card.getByRole('checkbox').first().check()
  await page.getByRole('button', { name: 'Approve selected' }).click()
  const confirm = page.getByRole('dialog')
  if (await confirm.getByRole('button', { name: /Approve/ }).count()) await confirm.getByRole('button', { name: /Approve/ }).click()
  await expect(page.getByText(a.employee.name)).toBeHidden() // no longer waiting

  // It now shows under Approved.
  await page.getByText('Approved', { exact: true }).first().click()
  await expect(page.getByText(a.employee.name)).toBeVisible()
})
