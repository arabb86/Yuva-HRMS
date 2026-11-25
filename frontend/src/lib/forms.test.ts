/**
 * Example frontend tests (25 Nov 2026): the form helpers in forms.ts.
 *
 * How a test reads:   it('what should happen', () => { expect(actual).toBe(expected) })
 * Run them:           npm test            (once)
 *                     npm run test:watch  (re-runs when you save a file)
 *
 * Copy this pattern for the next tests: one `describe` per function, one `it` per rule,
 * and `it.each` when the same rule is checked against many inputs.
 */
import { describe, expect, it } from 'vitest'

import {
  formatBankAccountInput, formatIfscInput, formatMobileInput, formatPanInput,
  validateBankAccount, validateIfsc, validateMobile, validatePan,
} from './forms'

/** What the mobile box shows after the person types `text` one key at a time (the box reformats on every key). */
function typeIntoMobileBox(text: string): string {
  let shown = ''
  for (const key of text) shown = formatMobileInput(shown + key)
  return shown
}

describe('formatMobileInput', () => {
  // Every way people write an Indian mobile number must end up as the same 10 digits.
  // This is the bug from 24 Nov: typing "+91 9876543210" key by key gave 9198765432.
  it.each([
    ['plain', '9876543210'],
    ['with +91 and a space', '+91 9876543210'],
    ['with +91', '+919876543210'],
    ['with a 0 in front', '09876543210'],
    ['with 0091 in front', '0091 9876543210'],
    ['with 91 in front', '919876543210'],
    ['with a space in the middle', '98765 43210'],
  ])('%s gives 9876543210, typed or pasted', (_label, input) => {
    expect(formatMobileInput(input)).toBe('9876543210') // pasted in one go
    expect(typeIntoMobileBox(input)).toBe('9876543210') // typed key by key
  })

  it('keeps a real number that happens to start with 91', () => {
    expect(typeIntoMobileBox('9123456789')).toBe('9123456789')
  })

  it('never shows more than 10 digits for a number without a country code', () => {
    expect(formatMobileInput('98765432101234')).toBe('9876543210')
  })
})

describe('validateMobile', () => {
  it('accepts a 10-digit number starting with 6, 7, 8 or 9', () => {
    for (const n of ['6123456789', '7123456789', '8123456789', '9123456789']) expect(validateMobile(n)).toBeNull()
  })

  it.each(['5876543210', '987654321', '12345'])('refuses %s', (n) => {
    expect(validateMobile(n)).toBe('Enter a 10-digit mobile number starting with 6, 7, 8 or 9.')
  })

  it('is required unless told otherwise', () => {
    expect(validateMobile('')).toBe('Mobile number: This is required.')
    expect(validateMobile('', false)).toBeNull()
  })
})

describe('PAN', () => {
  it('turns letters into capitals and stops at 10 characters', () => {
    expect(formatPanInput('abcde1234fxyz')).toBe('ABCDE1234F')
  })

  it('accepts 5 letters, 4 digits, 1 letter', () => {
    expect(validatePan('ABCDE1234F')).toBeNull()
    expect(validatePan('abcde1234f')).toBeNull()
  })

  it.each(['ABCD1234F', 'ABCDE12345', '12345ABCDE'])('refuses %s', (pan) => {
    expect(validatePan(pan)).toBe('PAN looks like ABCDE1234F.')
  })

  it('is optional by default', () => {
    expect(validatePan('')).toBeNull()
  })
})

describe('bank account number', () => {
  it('keeps digits only and stops at 18', () => {
    expect(formatBankAccountInput('5010-0123 4567abc')).toBe('501001234567')
    expect(formatBankAccountInput('1'.repeat(25))).toHaveLength(18)
  })

  it('accepts 9 to 18 digits, because the length differs by bank', () => {
    expect(validateBankAccount('123456789')).toBeNull() // 9
    expect(validateBankAccount('12345678901234')).toBeNull() // 14, e.g. HDFC
    expect(validateBankAccount('123456789012345678')).toBeNull() // 18
    expect(validateBankAccount('12345678')).toBe('Account number must be 9 to 18 digits.')
  })

  it('can be left empty when one is already saved', () => {
    expect(validateBankAccount('', true)).toBeNull()
    expect(validateBankAccount('')).toBe('Account number: This is required.')
  })
})

describe('IFSC', () => {
  it('turns letters into capitals and stops at 11 characters', () => {
    expect(formatIfscInput('hdfc0001234xyz')).toBe('HDFC0001234')
  })

  it('accepts 4 letters, a 0, then 6 letters or digits', () => {
    expect(validateIfsc('HDFC0001234')).toBeNull()
    expect(validateIfsc('SBIN0ABC123')).toBeNull()
  })

  it.each(['HDFC1001234', 'HDF00001234', 'HDFC000123'])('refuses %s', (ifsc) => {
    expect(validateIfsc(ifsc)).toBe('IFSC looks like HDFC0001234.')
  })
})
