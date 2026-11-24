import { expect, test } from '@playwright/test'

test.describe('Onboarding flow', () => {
  let candidateId = ''
  const candidateEmail = `newhire_${Date.now()}@example.com`

  test.beforeAll(async ({ request }) => {
    // 1. Sign in as HR Admin to get access token
    const loginRes = await request.post('http://localhost:8000/api/v1/auth/login', {
      data: { employee_id: 'YIS0002', password: 'TestPass123!' },
    })
    expect(loginRes.ok()).toBeTruthy()
    const { access_token } = await loginRes.json()

    // 2. Add a new hire who needs onboarding
    const addRes = await request.post('http://localhost:8000/api/v1/employees', {
      headers: { Authorization: `Bearer ${access_token}` },
      data: {
        full_name: 'Ananya Verma',
        personal_email: candidateEmail,
        mobile: '9876543210',
        date_of_joining: '2026-12-10',
        employment_type: 'full_time',
        skip_onboarding: false,
      },
    })
    expect(addRes.ok()).toBeTruthy()
    const candidateData = await addRes.json()
    candidateId = candidateData.employee_id
  })

  test('new hire fills all onboarding steps and sends to HR', async ({ page, request }) => {
    // Get temporary password from mailpit
    const mailpitRes = await request.get('http://localhost:8025/api/v1/messages')
    const mailData = await mailpitRes.json()
    const inviteMail = mailData.messages.find((m: { To: { Address: string }[] }) =>
      m.To.some((to: { Address: string }) => to.Address.toLowerCase() === candidateEmail.toLowerCase())
    )
    expect(inviteMail).toBeDefined()

    const msgDetailRes = await request.get(`http://localhost:8025/api/v1/message/${inviteMail.ID}`)
    const msgDetail = await msgDetailRes.json()
    const tempPasswordMatch = msgDetail.Text.match(/Temporary password:\s*([^\s]+)/)
    const tempPassword = tempPasswordMatch ? tempPasswordMatch[1] : 'TempPass123!'

    // 1. Sign in with temporary password
    await page.goto('/login')
    await page.getByRole('textbox', { name: /Employee ID/i }).fill(candidateId)
    await page.locator('input[name="password"]').fill(tempPassword)
    await page.getByRole('button', { name: /Sign in/i }).click()

    // 2. Set new password on first login
    await page.waitForURL('**/change-password')
    await page.locator('input[name="currentPassword"]').fill(tempPassword)
    await page.locator('input[name="newPassword"]').fill('CandidatePass123!')
    await page.locator('input[name="confirm"]').fill('CandidatePass123!')
    await page.getByRole('button', { name: /Save password/i }).click()

    // 3. Navigates to onboarding wizard
    await page.waitForURL('**/onboarding')
    await expect(page.getByRole('heading', { name: /Welcome, Ananya/i })).toBeVisible()

    // Step 1: Personal details
    await page.evaluate(() => {
      const el = document.querySelector('input.sr-only') as HTMLInputElement
      if (el) {
        const proto = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!
        proto.set!.call(el, '1998-07-15')
        el.dispatchEvent(new Event('input', { bubbles: true }))
        el.dispatchEvent(new Event('blur', { bubbles: true }))
      }
    })
    await page.locator('input[placeholder="ABCDE1234F"]').fill('ABCDE1234F')
    await page.getByRole('button', { name: /Save and continue/i }).click()

    // Step 2: Contact and address
    await page.locator('input[placeholder*="House"]').fill('Flat 204, Green Meadows')
    await page.getByRole('textbox', { name: /^City/i }).fill('Bengaluru')
    await page.getByRole('textbox', { name: /^State/i }).fill('Karnataka')
    await page.getByRole('textbox', { name: /^PIN code/i }).fill('560001')
    await page.getByRole('button', { name: /Save and continue/i }).click()

    // Step 3: Emergency contact
    await page.getByRole('textbox', { name: /^Name/i }).fill('Sunil Verma')
    await page.getByRole('textbox', { name: /^Relationship/i }).fill('Brother')
    await page.getByRole('textbox', { name: /^Phone/i }).fill('9876543211')
    await page.getByRole('button', { name: /Save and continue/i }).click()

    // Step 4: Bank details
    await page.getByRole('textbox', { name: /^Account number/i }).fill('123456789012')
    await page.getByRole('textbox', { name: /^Re-enter account/i }).fill('123456789012')
    await page.getByRole('textbox', { name: /^IFSC/i }).fill('HDFC0001234')
    await page.getByRole('textbox', { name: /^Bank name/i }).fill('HDFC Bank')
    await page.getByRole('button', { name: /Save and continue/i }).click()

    // Step 5: Documents (no mandatory documents configured)
    await page.getByRole('button', { name: /^Continue/i }).click()

    // Step 6: Review and submit
    const submitBtn = page.getByRole('button', { name: /Submit to HR/i })
    await expect(submitBtn).toBeEnabled()
    await submitBtn.click()

    // Confirmation screen
    await expect(page.getByRole('heading', { name: /Thanks, it’s with HR now/i })).toBeVisible()
  })
})
