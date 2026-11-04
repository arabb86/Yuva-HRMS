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
