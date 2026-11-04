const dateTime = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  timeZone: 'Asia/Kolkata',
})

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  return dateTime.format(new Date(iso))
}

export function formatRelativeHours(iso: string): string {
  const hours = Math.round((new Date(iso).getTime() - Date.now()) / 3_600_000)
  if (hours <= 0) return 'expired'
  if (hours < 24) return `expires in ${hours} h`
  const days = Math.round(hours / 24)
  return `expires in ${days} ${days === 1 ? 'day' : 'days'}`
}

/** "auth.login.failed" → "Sign-in failed" for the audit log. */
const ACTION_LABELS: Record<string, string> = {
  'auth.login.success': 'Signed in',
  'auth.login.failed': 'Sign-in failed',
  'auth.login.blocked': 'Sign-in blocked (locked)',
  'auth.account.locked': 'Account locked',
  'auth.logout': 'Signed out',
  'auth.refresh.reuse_detected': 'Session ended: token reuse',
  'auth.password.changed': 'Password changed',
  'auth.password.change_failed': 'Password change failed',
  'auth.password.reset_requested': 'Password reset requested',
  'auth.password.reset_completed': 'Password reset completed',
  'user.created': 'User created',
  'user.roles.changed': 'Roles changed',
  'user.deactivated': 'User deactivated',
  'user.activated': 'User reactivated',
  'user.invite.resent': 'Invite resent',
  'user.unlocked': 'Account unlocked',
}

export function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? action
}
