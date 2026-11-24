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

test.describe('Leave application and approval flow', () => {
  let targetDate = ''

  test.beforeAll(async ({ request }) => {
    // 1. HR login to adjust balance for YIS0003
    const hrAuthRes = await request.post('http://localhost:8000/api/v1/auth/login', {
      data: { employee_id: 'YIS0002', password: 'TestPass123!' },
    })
    expect(hrAuthRes.ok()).toBeTruthy()
    const { access_token: hrToken } = await hrAuthRes.json()

    // 2. Grant 10 days of Casual Leave to ensure sufficient balance
    await request.post('http://localhost:8000/api/v1/leave/employees/66a702a7-a214-4ec8-9fa5-bef46c2da890/adjust', {
      headers: { Authorization: `Bearer ${hrToken}` },
      data: {
        leave_type_id: 'e893c356-7edf-479a-b4fd-d4fb189d4f0c',
        days: 10,
        note: 'E2E test balance setup',
      },
    })

    // 3. Compute a target future weekday to avoid collisions
    const d = new Date()
    d.setDate(d.getDate() + 10 + (Math.floor(Date.now() / 1000) % 30))
    if (d.getDay() === 0) d.setDate(d.getDate() + 1)
    if (d.getDay() === 6) d.setDate(d.getDate() + 2)
    targetDate = d.toISOString().slice(0, 10)
  })

  test('Employee applies for leave; HR approves it; balance changes', async ({ page }) => {
    // 1. Sign in as Employee (YIS0003)
    await signIn(page, 'YIS0003', 'TestPass123!')

    // 2. Go to My Leave
    await page.goto('/me/leave')
    await expect(page.getByRole('heading', { name: 'My leave' })).toBeVisible()

    // Note initial available balance
    const balanceNumEl = page.locator('span.text-\\[30px\\]').first()
    await expect(balanceNumEl).toBeVisible()
    const initialBalance = parseFloat((await balanceNumEl.textContent()) || '0')
    expect(initialBalance).toBeGreaterThan(0)

    // 3. Click "Apply for leave"
    await page.getByRole('button', { name: /Apply for leave/i }).click()
    const drawer = page.getByRole('dialog', { name: /Apply for leave/i })
    await expect(drawer).toBeVisible()

    // Set dates in the drawer
    const dateInputs = drawer.locator('input.sr-only:not([type="radio"])')
    await dateInputs.first().evaluate((el: HTMLInputElement, val: string) => {
      const proto = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!
      proto.set!.call(el, val)
      el.dispatchEvent(new Event('input', { bubbles: true }))
      el.dispatchEvent(new Event('blur', { bubbles: true }))
    }, targetDate)
    await dateInputs.nth(1).evaluate((el: HTMLInputElement, val: string) => {
      const proto = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!
      proto.set!.call(el, val)
      el.dispatchEvent(new Event('input', { bubbles: true }))
      el.dispatchEvent(new Event('blur', { bubbles: true }))
    }, targetDate)

    const uniqueReason = `Vacation trip ${Date.now()}`
    await drawer.locator('#lv-reason').fill(uniqueReason)

    // Wait for preview calculation
    await expect(drawer.getByText(/1 day of leave|Working out/i)).toBeVisible()
    await page.waitForTimeout(500)

    // Click Apply
    await drawer.getByRole('button', { name: /^Apply$/i }).click()
    await expect(drawer).toBeHidden()

    // Verify request is listed as Waiting
    await expect(page.getByText(uniqueReason)).toBeVisible()
    await expect(page.getByText('Waiting', { exact: true }).first()).toBeVisible()

    // 4. Sign out
    await signOut(page)

    // 5. Sign in as HR Admin (YIS0002)
    await signIn(page, 'YIS0002', 'TestPass123!')

    // Navigate to /hr/leave
    await page.goto('/hr/leave')
    await expect(page.getByRole('heading', { name: 'Leave' })).toBeVisible()

    // Find the pending request with unique reason
    const requestItem = page.locator('li', { hasText: uniqueReason })
    await expect(requestItem).toBeVisible()

    // Click Approve on this request
    await requestItem.getByRole('button', { name: /^Approve$/i }).click()

    // In DecideDialog ("Approve this leave?"), click Approve
    const dialog = page.getByRole('dialog', { name: /Approve this leave\?/i })
    await expect(dialog).toBeVisible()
    await dialog.getByRole('button', { name: /^Approve$/i }).click()
    await expect(dialog).toBeHidden()

    // 6. Sign out HR
    await signOut(page)

    // 7. Sign back in as Employee (YIS0003) to verify balance changed
    await signIn(page, 'YIS0003', 'TestPass123!')

    // Go to My Leave
    await page.goto('/me/leave')
    await expect(page.getByRole('heading', { name: 'My leave' })).toBeVisible()

    // Verify request is now Approved
    const myApprovedItem = page.locator('li', { hasText: uniqueReason })
    await expect(myApprovedItem).toBeVisible()
    await expect(myApprovedItem.getByText('Approved', { exact: true })).toBeVisible()

    // Verify balance decreased by 1
    const newBalanceNumEl = page.locator('span.text-\\[30px\\]').first()
    const newBalance = parseFloat((await newBalanceNumEl.textContent()) || '0')
    expect(newBalance).toBeCloseTo(initialBalance - 1, 1)
  })
})
