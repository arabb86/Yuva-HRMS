import { expect, test, type Page } from '@playwright/test'

async function signIn(page: Page, employeeId: string, pass: string) {
  await page.goto('/login')
  await page.getByRole('textbox', { name: /Employee ID/i }).fill(employeeId)
  await page.locator('input[name="password"]').fill(pass)
  await page.getByRole('button', { name: /Sign in/i }).click()
  await expect(page.getByRole('button', { name: /Account/i })).toBeVisible()
}

async function signOut(page: Page) {
  await page.getByRole('button', { name: /Account/i }).click()
  await page.getByRole('menuitem', { name: /Sign out/i }).click()
  await page.waitForURL('**/login')
}

test.describe('Timesheet submission and approval flow', () => {
  const todayIso = new Date().toISOString().slice(0, 10)

  test.beforeAll(async ({ request }) => {
    // 1. HR login to ensure setup and check today's status
    const hrAuthRes = await request.post('http://localhost:8000/api/v1/auth/login', {
      data: { employee_id: 'YIS0002', password: 'TestPass123!' },
    })
    expect(hrAuthRes.ok()).toBeTruthy()
    const { access_token: hrToken } = await hrAuthRes.json()

    // 2. Employee login to check if today can be recalled or edited
    const empAuthRes = await request.post('http://localhost:8000/api/v1/auth/login', {
      data: { employee_id: 'YIS0003', password: 'TestPass123!' },
    })
    expect(empAuthRes.ok()).toBeTruthy()
    const { access_token: empToken } = await empAuthRes.json()

    const dayRes = await request.get(`http://localhost:8000/api/v1/me/timesheets/${todayIso}`, {
      headers: { Authorization: `Bearer ${empToken}` },
    })
    if (dayRes.ok()) {
      const dayData = await dayRes.json()
      if (dayData.can_recall) {
        await request.post(`http://localhost:8000/api/v1/me/timesheets/${todayIso}/recall`, {
          headers: { Authorization: `Bearer ${empToken}` },
        })
      } else if (dayData.id && dayData.status === 'approved') {
        await request.post(`http://localhost:8000/api/v1/timesheets/${dayData.id}/reopen`, {
          headers: { Authorization: `Bearer ${hrToken}` },
          data: { note: 'Reset for test' },
        })
      }
    }
  })

  test('Employee fills and sends a timesheet; HR approves it', async ({ page }) => {
    // 1. Sign in as Employee (YIS0003)
    await signIn(page, 'YIS0003', 'TestPass123!')

    // 2. Navigate to /me/timesheets
    await page.goto('/me/timesheets')
    await expect(page.getByRole('heading', { name: 'My timesheets' })).toBeVisible()

    // 3. Click "Fill in today"
    await page.getByRole('button', { name: /Fill in today/i }).click()

    // 4. Fill timesheet entry in DayDrawer
    // Select category 'meeting'
    const catSelect = page.locator('select[id^="c-"]').first()
    await expect(catSelect).toBeVisible()
    await catSelect.selectOption({ label: 'meeting' })

    // Select project 'kuhuh' (if available)
    const projSelect = page.locator('select[id^="p-"]').first()
    if (await projSelect.isVisible()) {
      await projSelect.selectOption({ label: 'kuhuh' }).catch(() => {})
    }

    // Enter hours
    const hoursInput = page.locator('input[id^="h-"]').first()
    await hoursInput.fill('8')

    // Enter description
    const descInput = page.locator('input[id^="d-"]').first()
    await descInput.fill('Sprint planning and development tasks')

    // Click "Send for approval" or "Send again"
    const submitBtn = page.getByRole('button', { name: /Send for approval|Send again/i })
    await expect(submitBtn).toBeEnabled()
    await submitBtn.click()

    // Drawer should close
    await expect(page.getByRole('dialog')).toBeHidden({ timeout: 10000 })

    // On the month list, today's entry should show "Waiting for approval"
    await expect(page.getByText('Waiting for approval').first()).toBeVisible()

    // 5. Sign out employee
    await signOut(page)

    // 6. Sign in as HR Admin (YIS0002)
    await signIn(page, 'YIS0002', 'TestPass123!')

    // 7. Navigate to /hr/timesheets
    await page.goto('/hr/timesheets')
    await expect(page.getByRole('heading', { name: 'Timesheets' })).toBeVisible()

    // Locate the section for Rizwana and click the timesheet button
    const rizwanaGroup = page.locator('div.rounded-xl.border.border-line', { hasText: 'Rizwana' })
    await expect(rizwanaGroup).toBeVisible()
    const dayBtn = rizwanaGroup.locator('ul button').first()
    await dayBtn.click()

    // DayDrawer opens with HR review actions
    const approveBtn = page.getByRole('button', { name: /^Approve$/i }).first()
    await expect(approveBtn).toBeVisible()
    await approveBtn.click()

    // In DecideDialog ("Approve this day?"), click Approve
    const dialog = page.getByRole('dialog', { name: /Approve this day\?/i })
    await expect(dialog).toBeVisible()
    await dialog.getByRole('button', { name: /^Approve$/i }).click()
    await expect(dialog).toBeHidden()

    // Close the DayDrawer
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).toBeHidden()

    // 8. Sign out HR
    await signOut(page)

    // 9. Sign back in as Employee (YIS0003)
    await signIn(page, 'YIS0003', 'TestPass123!')

    // Navigate to /me/timesheets
    await page.goto('/me/timesheets')
    await expect(page.getByRole('heading', { name: 'My timesheets' })).toBeVisible()

    // Verify today's status is Approved
    await expect(page.getByText('Approved', { exact: true }).first()).toBeVisible()
  })
})
