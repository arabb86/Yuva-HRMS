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
/** "auth.login.failed" → "Sign-in failed". Every action the server records has a plain-word name here. */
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
  'user.invite_reminder.sent': 'Invite reminder sent',
  'user.unlocked': 'Account unlocked',
  'role.created': 'Role created',
  'role.updated': 'Role changed',
  'role.deleted': 'Role deleted',
  'settings.updated': 'Settings changed',
  'employee.created': 'Employee added',
  'employee.updated': 'Employee record updated',
  'employee.pan.viewed': 'PAN revealed',
  'employee.bank_account.viewed': 'Bank account revealed',
  'employee.document.uploaded': 'Document uploaded',
  'employee.document.downloaded': 'Document downloaded',
  'employee.document.removed': 'Document removed',
  'org.department.created': 'Department added',
  'org.department.updated': 'Department changed',
  'org.designation.created': 'Designation added',
  'org.designation.updated': 'Designation changed',
  'org.location.created': 'Location added',
  'org.location.updated': 'Location changed',
  'onboarding.submitted': 'Onboarding sent for review',
  'onboarding.returned': 'Onboarding sent back',
  'onboarding.completed': 'Onboarding completed',
  'onboarding.offer.released': 'Offer letter released',
  'onboarding.offer.signed': 'Signed offer letter uploaded',
  'onboarding.offer.returned': 'Signed offer letter sent back',
  'onboarding.flagged': 'Onboarding flagged',
  'onboarding.reminder.sent': 'Onboarding reminder sent',
  'onboarding.document.verified': 'Document verified',
  'onboarding.document.rejected': 'Document rejected',
  'onboarding.document_type.created': 'Document to collect added',
  'onboarding.document_type.updated': 'Document to collect changed',
  'offboarding.started': 'Exit started',
  'offboarding.updated': 'Exit details changed',
  'offboarding.cancelled': 'Exit cancelled',
  'offboarding.completed': 'Exit completed',
  'offboarding.letter.released': 'Relieving and experience letter released',
  'offboarding.letter.reissued': 'Relieving and experience letter reissued',
  'offboarding.letter.emailed': 'Relieving and experience letter emailed again',
  'offboarding.resignation.submitted': 'Resignation submitted',
  'offboarding.resignation.accepted': 'Resignation accepted',
  'offboarding.resignation.withdrawn': 'Resignation withdrawn',
  'offboarding.checklist.done': 'Exit task ticked',
  'offboarding.checklist.reopened': 'Exit task reopened',
  'offboarding.template.created': 'Exit checklist task added',
  'offboarding.template.updated': 'Exit checklist task changed',
  'attendance.check_in': 'Checked in',
  'attendance.check_out': 'Checked out',
  'attendance.rejected': 'Check-in turned away',
  'attendance.day.corrected': 'Attendance corrected',
  'attendance.request.created': 'Attendance request made',
  'attendance.request.cancelled': 'Attendance request cancelled',
  'attendance.request.approved': 'Attendance request approved',
  'attendance.request.rejected': 'Attendance request rejected',
  'attendance.network.added': 'Office network added',
  'attendance.network.updated': 'Office network changed',
  'attendance.network.removed': 'Office network removed',
  'attendance.shift.created': 'Shift added',
  'attendance.shift.updated': 'Shift changed',
  'attendance.holiday.added': 'Holiday added',
  'attendance.holiday.removed': 'Holiday removed',
  'leave.requested': 'Leave requested',
  'leave.approved': 'Leave approved',
  'leave.rejected': 'Leave rejected',
  'leave.cancelled': 'Leave cancelled',
  'leave.shortened': 'Leave shortened',
  'leave.balance.adjusted': 'Leave balance adjusted',
  'leave.document.added': 'Leave document added',
  'leave.document.downloaded': 'Leave document downloaded',
  'leave.type.created': 'Leave type added',
  'leave.type.updated': 'Leave type changed',
  'timesheet.submitted': 'Timesheet sent',
  'timesheet.resubmitted': 'Timesheet sent again',
  'timesheet.recalled': 'Timesheet taken back',
  'timesheet.approved': 'Timesheet approved',
  'timesheet.rejected': 'Timesheet sent back',
  'timesheet.reopened': 'Timesheet reopened',
  'timesheet.project.created': 'Project added',
  'timesheet.project.updated': 'Project changed',
  'timesheet.category.created': 'Timesheet category added',
  'timesheet.category.updated': 'Timesheet category changed',
  'payroll.salary.set': 'Salary set',
  'payroll.salary.approved': 'Salary approved',
  'payroll.salary.returned': 'Salary returned',
  'payroll.employee.not_paid_toggled': 'Payroll inclusion changed',
  'payroll.salary.removed': 'Salary removed',
  'payroll.salary.viewed': 'Salary viewed',
  'payroll.component.created': 'Salary component added',
  'payroll.component.updated': 'Salary component changed',
  'payroll.component.template': 'Example salary structure added',
  'payroll.run.started': 'Payroll started',
  'payroll.run.recalculated': 'Payroll recalculated',
  'payroll.line.updated': 'Payroll line changed',
  'payroll.run.submitted': 'Payroll sent for verification',
  'payroll.run.verified': 'Payroll verified',
  'payroll.run.approved': 'Payroll approved',
  'payroll.run.returned': 'Payroll returned to HR',
  'payroll.run.paid': 'Payroll paid',
  'payroll.run.reopen_requested': 'Payroll reopen requested',
  'payroll.run.reopen_refused': 'Payroll reopen refused',
  'payroll.adjustment.created': 'Prior-month adjustment recorded',
  'payroll.adjustment.settled_by_hand': 'Adjustment settled by hand',
  'reimbursement.submitted': 'Reimbursement submitted',
  'reimbursement.updated': 'Reimbursement updated',
  'reimbursement.withdrawn': 'Reimbursement withdrawn',
  'reimbursement.manager_approved': 'Reimbursement approved by manager',
  'reimbursement.returned': 'Reimbursement returned',
  'reimbursement.rejected': 'Reimbursement rejected',
  'reimbursement.verified': 'Reimbursement verified by Finance',
  'reimbursement.paid': 'Reimbursement paid',
  'reimbursement.finance_returned': 'Reimbursement returned by Finance',
  'reimbursement.finance_rejected': 'Reimbursement rejected by Finance',
  'payroll.run.finalized': 'Payroll finalised',
  'payroll.run.reopened': 'Payroll reopened',
  'payroll.run.deleted': 'Payroll draft deleted',
  'payroll.bank_file.downloaded': 'Bank file downloaded',
  'training.program.created': 'Training created',
  'training.program.updated': 'Training changed',
  'training.program.deleted': 'Training deleted',
  'training.step.added': 'Training step added',
  'training.step.updated': 'Training step changed',
  'training.step.removed': 'Training step removed',
  'training.step.reordered': 'Training steps reordered',
  'training.step.done': 'Training step done',
  'training.assigned': 'Training assigned',
  'training.unassigned': 'Training unassigned',
  'training.completed': 'Training completed',
  'training.completed_by_hr': 'Training marked complete by HR',
}

export function actionLabel(action: string): string {
  if (ACTION_LABELS[action]) return ACTION_LABELS[action]
  // Anything new still reads as words, never as a code: "leave.type.archived" → "Leave type archived".
  const words = action.replaceAll('_', ' ').split('.').join(' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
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
