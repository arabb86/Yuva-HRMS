import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'

import { ApiError } from '@/api/client'

/**
 * Put the server's field errors onto the form.
 * `map` links server field names (snake_case) to form field names.
 * Returns the message to show above the form when no field took the error, else null.
 */
export function applyServerErrors<T extends FieldValues>(
  err: unknown,
  setError: UseFormSetError<T>,
  map: Partial<Record<string, Path<T>>>,
): string | null {
  if (!(err instanceof ApiError)) return 'Something went wrong. Try again.'
  let placed = false
  for (const [serverField, message] of Object.entries(err.details)) {
    const field = map[serverField]
    if (field) {
      setError(field, { type: 'server', message })
      placed = true
    }
  }
  return placed ? null : err.message
}

/**
 * Format and sanitize Indian mobile number:
 * Exactly 10 digits, starting with 6, 7, 8 or 9.
 * If someone types +91 or 0 in front, remove it.
 */
export function formatMobileInput(val: string): string {
  let s = val.trim()
  if (s.startsWith('+91')) s = s.slice(3)
  else if (s.startsWith('0091')) s = s.slice(4)
  else if (s.startsWith('0')) s = s.slice(1)
  const digits = s.replace(/\D/g, '')
  if (digits.length === 12 && digits.startsWith('91')) {
    return digits.slice(2, 12)
  }
  return digits.slice(0, 10)
}

export const MOBILE_REGEX = /^[6-9]\d{9}$/

export function validateMobile(val: string, required = true): string | null {
  const v = val.trim()
  if (!v) return required ? 'Mobile number: This is required.' : null
  const cleaned = formatMobileInput(v)
  if (!MOBILE_REGEX.test(cleaned)) {
    return 'Enter a 10-digit mobile number starting with 6, 7, 8 or 9.'
  }
  return null
}

/**
 * Format PAN: exactly 10 characters, 5 letters, 4 digits, 1 letter.
 * Typed letters become capitals. Example: ABCDE1234F.
 */
export function formatPanInput(val: string): string {
  return val.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 10)
}

export const PAN_REGEX = /^[A-Z]{5}[0-9]{4}[A-Z]$/

export function validatePan(val: string, required = false): string | null {
  const v = val.trim().toUpperCase()
  if (!v) return required ? 'PAN: This is required.' : null
  if (!PAN_REGEX.test(v)) {
    return 'PAN looks like ABCDE1234F.'
  }
  return null
}

/**
 * Format Bank Account: digits only, 9 to 18 digits.
 */
export function formatBankAccountInput(val: string): string {
  return val.replace(/\D/g, '').slice(0, 18)
}

export function validateBankAccount(val: string, hasMasked = false): string | null {
  const v = val.trim()
  if (!v) return hasMasked ? null : 'Account number: This is required.'
  if (!/^\d{9,18}$/.test(v)) {
    return 'Account number must be 9 to 18 digits.'
  }
  return null
}

/**
 * Format IFSC: exactly 11 characters: 4 letters, then 0, then 6 letters or digits.
 * Typed letters become capitals. Example: HDFC0001234.
 */
export function formatIfscInput(val: string): string {
  return val.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 11)
}

export const IFSC_REGEX = /^[A-Z]{4}0[A-Z0-9]{6}$/

export function validateIfsc(val: string, required = true): string | null {
  const v = val.trim().toUpperCase()
  if (!v) return required ? 'IFSC: This is required.' : null
  if (!IFSC_REGEX.test(v)) {
    return 'IFSC looks like HDFC0001234.'
  }
  return null
}
