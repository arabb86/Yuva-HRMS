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
let onOnboardingRequired: (() => void) | null = null

export function setAccessToken(token: string | null) {
  accessToken = token
}

export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler
}

export function setOnboardingRequiredHandler(handler: () => void) {
  onOnboardingRequired = handler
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

async function request(path: string, opts: Options): Promise<Response> {
  const url = new URL(BASE + path, window.location.origin)
  for (const [k, v] of Object.entries(opts.query ?? {})) {
    if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, String(v))
  }
  const isForm = opts.body instanceof FormData

  const send = () =>
    fetch(url, {
      method: opts.method ?? 'GET',
      credentials: 'include',
      headers: {
        // For FormData the browser sets the multipart boundary itself.
        ...(opts.body !== undefined && !isForm ? { 'Content-Type': 'application/json' } : {}),
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      },
      body: opts.body === undefined ? undefined : isForm ? (opts.body as FormData) : JSON.stringify(opts.body),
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

  if (!res.ok) {
    const err = await parseError(res)
    if (err.code === 'onboarding_incomplete') onOnboardingRequired?.()
    throw err
  }
  return res
}

export async function api<T>(path: string, opts: Options = {}): Promise<T> {
  const res = await request(path, opts)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

/** Download a protected file (the request carries the access token) and save it with its own name. */
/**
 * Opens a file (e.g. a PDF) in a new browser tab to read, instead of downloading it (19 Nov 2026).
 * The tab is opened straight away, inside the click, so pop-up blockers allow it; the file arrives a moment later.
 */
export async function openFile(path: string): Promise<void> {
  const tab = window.open('', '_blank')
  try {
    const res = await request(path, {})
    const url = URL.createObjectURL(await res.blob())
    if (tab) tab.location.href = url
    else window.location.assign(url)
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (e) {
    tab?.close()
    throw e
  }
}

export async function downloadFile(path: string, fallbackName: string): Promise<void> {
  const res = await request(path, {})
  const disposition = res.headers.get('content-disposition') ?? ''
  const match = /filename\*=UTF-8''([^;]+)/i.exec(disposition)
  const name = match ? decodeURIComponent(match[1]) : fallbackName
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
