import { api, setAccessToken } from './client'
import type { Me, TokenOut } from './types'

export async function login(employeeId: string, password: string): Promise<TokenOut> {
  const tokens = await api<TokenOut>('/auth/login', {
    method: 'POST',
    body: { employee_id: employeeId.trim().toUpperCase(), password },
    noRetry: true,
  })
  setAccessToken(tokens.access_token)
  return tokens
}

export async function logout(): Promise<void> {
  try {
    await api<void>('/auth/logout', { method: 'POST', noRetry: true })
  } finally {
    setAccessToken(null)
  }
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<TokenOut> {
  const tokens = await api<TokenOut>('/auth/change-password', {
    method: 'POST',
    body: { current_password: currentPassword, new_password: newPassword },
  })
  setAccessToken(tokens.access_token)
  return tokens
}

export function forgotPassword(employeeId: string) {
  return api<{ message: string }>('/auth/forgot-password', {
    method: 'POST',
    body: { employee_id: employeeId.trim().toUpperCase() },
    noRetry: true,
  })
}

export function resetPassword(token: string, newPassword: string) {
  return api<void>('/auth/reset-password', {
    method: 'POST',
    body: { token, new_password: newPassword },
    noRetry: true,
  })
}

export function getMe() {
  return api<Me>('/me')
}
