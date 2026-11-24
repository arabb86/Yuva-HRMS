import { describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/api/client'
import {
  applyServerErrors,
  formatBankAccountInput,
  formatIfscInput,
  formatMobileInput,
  formatPanInput,
  IFSC_REGEX,
  MOBILE_REGEX,
  PAN_REGEX,
  validateBankAccount,
  validateIfsc,
  validateMobile,
  validatePan,
} from './forms'

describe('Form helpers (frontend/src/lib/forms.ts)', () => {
  describe('formatMobileInput', () => {
    // Helper to simulate typing key-by-key
    function typeKeyByKey(input: string): string {
      let current = ''
      for (const char of input) {
        current = formatMobileInput(current + char)
      }
      return current
    }

    const testInputs = [
      { raw: '9876543210', expected: '9876543210' },
      { raw: '+91 9876543210', expected: '9876543210' },
      { raw: '09876543210', expected: '9876543210' },
      { raw: '0091 9876543210', expected: '9876543210' },
      { raw: '919876543210', expected: '9876543210' },
      { raw: '98765 43210', expected: '9876543210' },
      { raw: '9123456789', expected: '9123456789' },
    ]

    for (const { raw, expected } of testInputs) {
      it(`pasted: "${raw}" -> "${expected}"`, () => {
        const result = formatMobileInput(raw)
        expect(result).toBe(expected)
        expect(MOBILE_REGEX.test(result)).toBe(true)
        expect(result).toHaveLength(10)
      })

      it(`typed key by key: "${raw}" -> "${expected}"`, () => {
        const result = typeKeyByKey(raw)
        expect(result).toBe(expected)
        expect(MOBILE_REGEX.test(result)).toBe(true)
        expect(result).toHaveLength(10)
      })
    }

    it('retains "+" during country code typing until 10 digits follow', () => {
      expect(formatMobileInput('+')).toBe('+')
      expect(formatMobileInput('+9')).toBe('+9')
      expect(formatMobileInput('+91')).toBe('+91')
      expect(formatMobileInput('+91 9')).toBe('+919')
      expect(formatMobileInput('+91 9876543210')).toBe('9876543210')
    })
  })

  describe('validateMobile', () => {
    it('returns null for valid 10-digit mobile number starting with 6-9', () => {
      expect(validateMobile('9876543210')).toBeNull()
      expect(validateMobile('8123456789')).toBeNull()
      expect(validateMobile('7000000000')).toBeNull()
      expect(validateMobile('6999999999')).toBeNull()
    })

    it('returns error when mobile is empty and required', () => {
      expect(validateMobile('', true)).toBe('Mobile number: This is required.')
      expect(validateMobile('   ', true)).toBe('Mobile number: This is required.')
    })

    it('returns null when mobile is empty and optional', () => {
      expect(validateMobile('', false)).toBeNull()
    })

    it('returns error for invalid mobile numbers', () => {
      expect(validateMobile('5876543210')).toBe('Enter a 10-digit mobile number starting with 6, 7, 8 or 9.')
      expect(validateMobile('98765')).toBe('Enter a 10-digit mobile number starting with 6, 7, 8 or 9.')
      expect(validateMobile('abcdefghij')).toBe('Enter a 10-digit mobile number starting with 6, 7, 8 or 9.')
    })
  })

  describe('formatPanInput & validatePan', () => {
    it('converts letters to uppercase, strips non-alphanumeric, and caps at 10 chars', () => {
      expect(formatPanInput('abcde1234f')).toBe('ABCDE1234F')
      expect(formatPanInput('abc-de 1234 f extra')).toBe('ABCDE1234F')
    })

    it('validates PAN structure (5 letters, 4 digits, 1 letter)', () => {
      expect(PAN_REGEX.test('ABCDE1234F')).toBe(true)
      expect(validatePan('ABCDE1234F')).toBeNull()
      expect(validatePan('abcde1234f')).toBeNull() // case-insensitive trimmed
    })

    it('returns error for invalid PAN patterns', () => {
      expect(validatePan('12345ABCDE')).toBe('PAN looks like ABCDE1234F.')
      expect(validatePan('ABC123456F')).toBe('PAN looks like ABCDE1234F.')
      expect(validatePan('ABCD12345F')).toBe('PAN looks like ABCDE1234F.')
      expect(validatePan('ABCDEF1234')).toBe('PAN looks like ABCDE1234F.')
    })

    it('handles required vs optional PAN', () => {
      expect(validatePan('', true)).toBe('PAN: This is required.')
      expect(validatePan('', false)).toBeNull()
    })
  })

  describe('formatBankAccountInput & validateBankAccount', () => {
    it('strips non-digits and caps at 18 digits', () => {
      expect(formatBankAccountInput('1234-5678-9012')).toBe('123456789012')
      expect(formatBankAccountInput('12345678901234567890')).toBe('123456789012345678')
    })

    it('validates 9 to 18 digits', () => {
      expect(validateBankAccount('123456789')).toBeNull()
      expect(validateBankAccount('123456789012345678')).toBeNull()
      expect(validateBankAccount('12345678')).toBe('Account number must be 9 to 18 digits.')
      expect(validateBankAccount('1234567890123456789')).toBe('Account number must be 9 to 18 digits.')
    })

    it('respects hasMasked parameter when input is empty', () => {
      expect(validateBankAccount('', false)).toBe('Account number: This is required.')
      expect(validateBankAccount('', true)).toBeNull()
    })
  })

  describe('formatIfscInput & validateIfsc', () => {
    it('converts to uppercase and limits to 11 chars', () => {
      expect(formatIfscInput('hdfc0001234')).toBe('HDFC0001234')
      expect(formatIfscInput('sbi-n0001234xyz')).toBe('SBIN0001234')
    })

    it('validates 4 letters, 0, 6 alphanumeric', () => {
      expect(IFSC_REGEX.test('HDFC0001234')).toBe(true)
      expect(IFSC_REGEX.test('SBIN0000001')).toBe(true)
      expect(validateIfsc('HDFC0001234')).toBeNull()
      expect(validateIfsc('hdfc0001234')).toBeNull()
    })

    it('returns error for invalid IFSC formats', () => {
      expect(validateIfsc('HDFC1001234')).toBe('IFSC looks like HDFC0001234.') // 5th char must be 0
      expect(validateIfsc('HDF0001234')).toBe('IFSC looks like HDFC0001234.') // too short
      expect(validateIfsc('12340001234')).toBe('IFSC looks like HDFC0001234.') // first 4 must be letters
    })

    it('handles required vs optional IFSC', () => {
      expect(validateIfsc('', true)).toBe('IFSC: This is required.')
      expect(validateIfsc('', false)).toBeNull()
    })
  })

  describe('applyServerErrors', () => {
    it('maps server field errors to form fields', () => {
      const setError = vi.fn()
      const apiErr = new ApiError(400, 'bad_request', 'Invalid form data', {
        personal_email: 'Email already in use',
        mobile: 'Invalid mobile number',
      })

      const banner = applyServerErrors(apiErr, setError, {
        personal_email: 'email',
        mobile: 'phone',
      })

      expect(banner).toBeNull()
      expect(setError).toHaveBeenCalledWith('email', { type: 'server', message: 'Email already in use' })
      expect(setError).toHaveBeenCalledWith('phone', { type: 'server', message: 'Invalid mobile number' })
    })

    it('returns error message if no fields were mapped', () => {
      const setError = vi.fn()
      const apiErr = new ApiError(400, 'bad_request', 'Global operation failed', {})

      const banner = applyServerErrors(apiErr, setError, {})
      expect(banner).toBe('Global operation failed')
      expect(setError).not.toHaveBeenCalled()
    })

    it('handles non-ApiError gracefully', () => {
      const setError = vi.fn()
      const banner = applyServerErrors(new Error('Network error'), setError, {})
      expect(banner).toBe('Something went wrong. Try again.')
      expect(setError).not.toHaveBeenCalled()
    })
  })
})
