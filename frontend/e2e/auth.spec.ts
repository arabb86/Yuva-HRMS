import { expect, test } from '@playwright/test'

test.describe('Sign in flow', () => {
  test('shows error message on wrong password and signs in on correct password', async ({ page }) => {
    // 1. Visit login page
    await page.goto('/login')
    await expect(page).toHaveTitle(/YUVA HRMS/i)
    await expect(page.getByRole('heading', { name: /Welcome back/i })).toBeVisible()

    // 2. Try wrong password
    await page.getByRole('textbox', { name: /Employee ID/i }).fill('YIS0002')
    await page.locator('input[name="password"]').fill('WrongPassword123!')
    await page.getByRole('button', { name: /Sign in/i }).click()

    // 3. Expect error banner
    await expect(page.getByText('The Employee ID or password is incorrect.')).toBeVisible()

    // 4. Try correct password
    await page.locator('input[name="password"]').fill('TestPass123!')
    await page.getByRole('button', { name: /Sign in/i }).click()

    // 5. Successful login navigates to dashboard / home
    await page.waitForURL((url) => !url.pathname.includes('/login'))
    await expect(page.getByPlaceholder('Search or jump to…').or(page.getByText('Search or jump to…'))).toBeVisible()

    // 6. User account menu is visible and contains Sign out
    const accountBtn = page.getByRole('button', { name: /Account/i })
    await expect(accountBtn).toBeVisible()
    await accountBtn.click()
    const signOutItem = page.getByRole('menuitem', { name: /Sign out/i })
    await expect(signOutItem).toBeVisible()
    await signOutItem.click()

    // 7. Sign out returns to login page
    await page.waitForURL('**/login')
    await expect(page.getByRole('heading', { name: /Welcome back/i })).toBeVisible()
  })
})
