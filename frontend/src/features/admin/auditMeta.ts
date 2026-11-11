import { BookOpen, Building2, CalendarDays, ClipboardList, Clock, IdCard, KeyRound, Lock, LogIn, LogOut, LogOut as Exit, Mail, Settings2, ShieldAlert, ShieldCheck, UserCheck, UserMinus, UserPlus, Wallet, type LucideIcon } from 'lucide-react'

/** Icon and colour for each kind of audit event. */
export function eventIcon(action: string): { icon: LucideIcon; tone: string } {
  const good = 'bg-good-soft text-good'
  const bad = 'bg-bad-soft text-bad'
  const warn = 'bg-attention-soft text-attention'
  const brand = 'bg-brand-soft text-brand-ink'
  const neutral = 'bg-surface-2 text-ink-2'
  if (action === 'auth.login.success') return { icon: LogIn, tone: good }
  if (action === 'auth.login.failed') return { icon: ShieldAlert, tone: bad }
  if (action === 'auth.login.blocked' || action === 'auth.account.locked') return { icon: Lock, tone: warn }
  if (action === 'auth.refresh.reuse_detected') return { icon: ShieldAlert, tone: bad }
  if (action === 'auth.logout') return { icon: LogOut, tone: neutral }
  if (action.startsWith('auth.password')) return { icon: KeyRound, tone: action.endsWith('failed') ? bad : neutral }
  if (action === 'user.created') return { icon: UserPlus, tone: brand }
  if (action === 'user.deactivated') return { icon: UserMinus, tone: bad }
  if (action === 'user.activated' || action === 'user.unlocked') return { icon: UserCheck, tone: good }
  if (action === 'user.invite.resent') return { icon: Mail, tone: brand }
  if (action === 'user.roles.changed') return { icon: ShieldCheck, tone: brand }
  const area: [string, LucideIcon][] = [['employee.', IdCard], ['org.', Building2], ['onboarding.', UserPlus], ['offboarding.', Exit],
    ['attendance.', Clock], ['leave.', CalendarDays], ['timesheet.', ClipboardList], ['payroll.', Wallet], ['training.', BookOpen], ['settings.', Settings2]]
  const hit = area.find(([p]) => action.startsWith(p))
  if (hit) return { icon: hit[1], tone: /rejected|cancelled|removed|deleted|failed/.test(action) ? bad : neutral }
  return { icon: ShieldCheck, tone: neutral }
}
