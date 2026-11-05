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
  'employee.created': 'Employee added',
  'employee.updated': 'Employee record updated',
  'employee.pan.viewed': 'PAN revealed',
  'employee.document.uploaded': 'Document uploaded',
  'employee.document.downloaded': 'Document downloaded',
  'employee.document.removed': 'Document removed',
  'org.department.created': 'Department added',
  'org.department.updated': 'Department changed',
  'org.designation.created': 'Designation added',
  'org.designation.updated': 'Designation changed',
  'org.location.created': 'Location added',
  'org.location.updated': 'Location changed',
}

export function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? action
}

const rtf = new Intl.RelativeTimeFormat('en-IN', { numeric: 'auto' })

/** "just now", "5 minutes ago", "yesterday", or a date for anything older than a week. */
export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return 'Never'
  const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000)
  const abs = Math.abs(seconds)
  if (abs < 45) return 'just now'
  if (abs < 3600) return rtf.format(Math.round(seconds / 60), 'minute')
  if (abs < 86400) return rtf.format(Math.round(seconds / 3600), 'hour')
  if (abs < 7 * 86400) return rtf.format(Math.round(seconds / 86400), 'day')
  return new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata' }).format(new Date(iso))
}

export function timeOfDay(iso: string): string {
  return new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata' }).format(new Date(iso))
}

/** "Today", "Yesterday" or "Mon, 3 Nov" in India time, for grouping activity by day. */
export function dayLabel(iso: string): string {
  const fmt = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' })
  const day = fmt.format(new Date(iso))
  const today = fmt.format(new Date())
  const yesterday = fmt.format(new Date(Date.now() - 86400000))
  if (day === today) return 'Today'
  if (day === yesterday) return 'Yesterday'
  return new Intl.DateTimeFormat('en-IN', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' }).format(new Date(iso))
}

export function todayLong(): string {
  return new Intl.DateTimeFormat('en-IN', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Asia/Kolkata' }).format(new Date())
}
