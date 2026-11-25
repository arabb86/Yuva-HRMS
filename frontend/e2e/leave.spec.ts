import { expect, test } from '@playwright/test'

import { accounts, nextWeekday, pickDate, showDate, signIn, signOut } from './helpers'

test('an employee applies for leave, HR approves it, and the balance goes down', async ({ page }) => {
  const a = accounts()
  const day = nextWeekday(7) // a weekday a week from now, so it isn't a weekly off
  const typeOption = (left: number) => `${a.leave_type} (${left} available)`

  // The employee applies for one day of E2E Leave (10 days granted by the seed script).
  await signIn(page, a.employee.id, a.password)
  await page.goto('/me/leave')
  await page.getByRole('button', { name: /Apply for leave/ }).first().click()
  const form = page.getByRole('dialog', { name: 'Apply for leave' })
  await form.getByLabel('Leave type').selectOption({ label: typeOption(10) })
  await pickDate(page, 'From', day)
  await pickDate(page, 'To', day)
  await expect(form.getByText('9 left after this.')).toBeVisible()
  await form.getByLabel('Reason').fill('E2E test: family function')
  await form.getByRole('button', { name: 'Apply', exact: true }).click()
  await expect(form).toBeHidden()
  await signOut(page)

  // HR approves it.
  await signIn(page, a.hr.id, a.password)
  await page.goto('/hr/leave')
  const request = page.locator('li').filter({ hasText: a.employee.name }).filter({ hasText: showDate(day) }).first()
  await request.getByRole('button', { name: 'Approve' }).click()
  const confirm = page.getByRole('dialog', { name: 'Approve this leave?' })
  await confirm.getByRole('button', { name: 'Approve' }).click()
  await expect(confirm).toBeHidden()
  await signOut(page)

  // The employee now has 9 days left.
  await signIn(page, a.employee.id, a.password)
  await page.goto('/me/leave')
  await page.getByRole('button', { name: /Apply for leave/ }).first().click()
  await expect(page.getByRole('dialog', { name: 'Apply for leave' }).getByLabel('Leave type'))
    .toContainText(typeOption(9))
})
