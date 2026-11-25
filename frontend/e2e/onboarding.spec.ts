import { expect, test } from '@playwright/test'

import { accounts, pickDate, signIn } from './helpers'

/** A tiny valid PDF, for any document HR has made required. */
const PDF = Buffer.from(
  '%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj '
  + '3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n',
)

test('a new hire fills in every step and sends it to HR', async ({ page }) => {
  const a = accounts()
  await signIn(page, a.hire.id, a.password)
  const steps = page.getByRole('navigation', { name: 'Onboarding steps' })
  const next = page.getByRole('button', { name: /Save and continue/ })

  // 1. Personal details: Date of birth is required, so continuing without it is blocked.
  await steps.getByRole('button', { name: /Personal details/ }).click()
  await next.click()
  await expect(page.getByText('Date of birth: This is required.').first()).toBeVisible()
  await pickDate(page, /Date of birth/, '1998-06-15')
  await page.getByLabel(/PAN/).pressSequentially('abcde1234f')
  await expect(page.getByLabel(/PAN/)).toHaveValue('ABCDE1234F')
  await next.click()

  // 2. Contact and address. Typing +91 in front of the mobile must still give 10 digits.
  await expect(page.getByRole('heading', { name: 'Contact and address' })).toBeVisible()
  const mobile = page.getByLabel(/Mobile number/)
  await mobile.fill('')
  await mobile.pressSequentially('+91 9876543210')
  await expect(mobile).toHaveValue('9876543210')
  await page.getByLabel(/Address line 1/).fill('12 Test Street')
  await page.getByLabel(/^City/).fill('Hyderabad')
  await page.getByLabel(/^State/).fill('Telangana')
  await page.getByLabel(/PIN code/).fill('500001')
  await next.click()

  // 3. Emergency contact.
  await expect(page.getByRole('heading', { name: 'Emergency contact' })).toBeVisible()
  await page.getByLabel(/^Name/).fill('Test Contact')
  await page.getByLabel(/Relationship/).fill('Sister')
  await page.getByLabel(/^Phone/).fill('9123456780')
  await next.click()

  // 4. Bank details: the re-entered account number must match.
  await expect(page.getByRole('heading', { name: 'Bank details' })).toBeVisible()
  await page.getByLabel('Account number', { exact: false }).first().fill('50100123456789')
  await page.getByLabel(/Re-enter account number/).fill('50100123456780')
  await page.getByLabel(/^IFSC/).fill('hdfc0001234')
  await page.getByLabel(/Bank name/).fill('HDFC Bank')
  await next.click()
  await expect(page.getByRole('heading', { name: 'Bank details' })).toBeVisible() // mismatch: still here
  await page.getByLabel(/Re-enter account number/).fill('50100123456789')
  await next.click()

  // 5. Documents: upload a file for each required one, if HR made any required.
  await expect(page.getByRole('heading', { name: 'Documents' })).toBeVisible()
  for (const upload of await page.getByLabel(/^Upload /).all()) {
    const row = upload.locator('xpath=ancestor::li[1]')
    if (await row.getByText('Required').count()) {
      await upload.setInputFiles({ name: 'test.pdf', mimeType: 'application/pdf', buffer: PDF })
      await expect(row.getByText('test.pdf')).toBeVisible()
    }
  }
  await page.getByRole('button', { name: /^Continue/ }).click()

  // 6. Review and submit.
  await expect(page.getByRole('heading', { name: 'Review and submit' })).toBeVisible()
  await page.getByRole('button', { name: 'Submit to HR' }).click()
  await expect(page.getByRole('heading', { name: /it’s with HR now/ })).toBeVisible()
})
