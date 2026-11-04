/**
 * The only place that talks to the backend.
 *
 * - The access token lives in memory only (never localStorage/sessionStorage).
 * - The refresh token is an HTTP-only cookie the browser sends to /api/v1/auth.
 * - On a 401, the client refreshes once (shared across concurrent requests) and retries.
 */

const BASE = (import.meta.env.VITE_API_BASE_URL ?? '') + '/api/v1'

export type FieldErrors = Record<string, string>

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: FieldErrors

  constructor(status: number, code: string, message: string, details?: FieldErrors) {
    super(message)
    this.status = status
    this.code = code
    this.details = details ?? {}
  }
}

let accessToken: string | null = null
let refreshing: Promise<boolean> | null = null
let onSessionExpired: (() => void) | null = null

export function setAccessToken(token: string | null) {
  accessToken = token
}

export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json()
    return new ApiError(res.status, body.code ?? 'http_error', body.message ?? res.statusText, body.details)
  } catch {
    return new ApiError(res.status, 'http_error', `Request failed (${res.status}).`)
  }
}

/** Refresh the access token using the cookie. Returns true on success. Single flight. */
export function refreshSession(): Promise<boolean> {
  if (!refreshing) {
    refreshing = fetch(`${BASE}/auth/refresh`, { method: 'POST', credentials: 'include' })
      .then(async (res) => {
        if (!res.ok) {
          accessToken = null
          return false
        }
        const body = (await res.json()) as { access_token: string }
        accessToken = body.access_token
        return true
      })
      .catch(() => false)
      .finally(() => {
        refreshing = null
      })
  }
  return refreshing
}

type Options = {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  query?: Record<string, string | number | undefined | null>
  /** Skip the refresh-and-retry (used by login and other auth calls). */
  noRetry?: boolean
}

export async function api<T>(path: string, opts: Options = {}): Promise<T> {
  const url = new URL(BASE + path, window.location.origin)
  for (const [k, v] of Object.entries(opts.query ?? {})) {
    if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v))
  }

  const send = () =>
    fetch(url, {
      method: opts.method ?? 'GET',
      credentials: 'include',
      headers: {
        ...(opts.body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    })

  let res: Response
  try {
    res = await send()
  } catch {
    throw new ApiError(0, 'network_error', "Can't reach the server. Check your connection and try again.")
  }

  if (res.status === 401 && !opts.noRetry) {
    if (await refreshSession()) {
      res = await send()
    } else {
      onSessionExpired?.()
      throw await parseError(res)
    }
  }

  if (!res.ok) throw await parseError(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}
