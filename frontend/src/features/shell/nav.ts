import {
  BookOpen,
  Building2,
  CalendarCheck,
  CalendarDays,
  ClipboardList,
  Clock,
  FileText,
  Home,
  IdCard,
  LayoutDashboard,
  LogOut as Exit,
  ScrollText,
  Settings,
  ShieldCheck,
  UserPlus,
  UserRound,
  Users,
  UsersRound,
  Wallet,
  type LucideIcon,
} from 'lucide-react'

/**
 * Navigation. `permission` only decides what is shown; the server enforces
 * every request regardless. `phase` marks screens not built yet.
 */
export type NavItem = { to: string; label: string; icon: LucideIcon; permission?: string; phase?: number }
export type NavGroup = { label: string; items: NavItem[] }

export const NAV: NavGroup[] = [
  {
    label: 'Me',
    items: [
      { to: '/', label: 'Home', icon: Home },
      { to: '/me/profile', label: 'My profile', icon: IdCard, permission: 'me.profile' },
      { to: '/me/attendance', label: 'My attendance', icon: Clock, permission: 'me.attendance' },
      { to: '/me/leave', label: 'My leave', icon: CalendarDays, permission: 'me.leave' },
      { to: '/me/timesheets', label: 'My timesheets', icon: ClipboardList, permission: 'me.timesheets' },
      { to: '/me/payslips', label: 'My payslips', icon: FileText, permission: 'me.payslips' },
      { to: '/me/training', label: 'My training', icon: BookOpen, permission: 'me.training' },
    ],
  },
  {
    label: 'My team',
    items: [
      { to: '/team', label: 'My team', icon: UsersRound, permission: 'team.read' },
      { to: '/team/attendance', label: 'Team attendance', icon: Clock, permission: 'team.read' },
      { to: '/team/leave', label: 'Team leave', icon: CalendarCheck, permission: 'leave.approve.team' },
      { to: '/team/timesheets', label: 'Team timesheets', icon: ClipboardList, permission: 'timesheets.approve.team' },
      { to: '/team/training', label: 'Team training', icon: BookOpen, permission: 'team.read' },
    ],
  },
  {
    label: 'HR',
    items: [
      { to: '/hr', label: 'HR dashboard', icon: LayoutDashboard, permission: 'dashboard.hr', phase: 10 },
      { to: '/hr/employees', label: 'Employees', icon: Users, permission: 'employees.read' },
      { to: '/hr/organisation', label: 'Organisation', icon: Building2, permission: 'settings.manage' },
      { to: '/hr/onboarding', label: 'Onboarding', icon: UserPlus, permission: 'onboarding.manage' },
      { to: '/hr/offboarding', label: 'Offboarding', icon: Exit, permission: 'offboarding.manage' },
      { to: '/hr/attendance', label: 'Attendance', icon: Clock, permission: 'attendance.manage' },
      { to: '/hr/leave', label: 'Leave', icon: CalendarDays, permission: 'leave.manage' },
      { to: '/hr/timesheets', label: 'Timesheets', icon: ClipboardList, permission: 'timesheets.manage' },
      { to: '/hr/payroll', label: 'Payroll', icon: Wallet, permission: 'payroll.read' },
      { to: '/hr/training', label: 'Training', icon: BookOpen, permission: 'training.manage' },
    ],
  },
  {
    label: 'System',
    items: [
      { to: '/admin/users', label: 'Users', icon: UserRound, permission: 'users.read' },
      { to: '/admin/roles', label: 'Roles', icon: ShieldCheck, permission: 'roles.read' },
      { to: '/admin/audit', label: 'Audit log', icon: ScrollText, permission: 'audit.read' },
      { to: '/admin/settings', label: 'Settings', icon: Settings, permission: 'settings.manage', phase: 11 },
    ],
  },
]

export const PLACEHOLDERS: NavItem[] = NAV.flatMap((g) => g.items).filter((i) => i.phase !== undefined)

export const ROLE_LABELS: Record<string, string> = {
  super_admin: 'Super Admin',
  hr_admin: 'HR Admin',
  manager: 'Manager',
  employee: 'Employee',
}

const ROLE_ORDER = ['super_admin', 'hr_admin', 'manager', 'employee']

/** Role names, most senior first, e.g. ["Manager", "Employee"]. */
export function roleNames(roles: string[]): string[] {
  return [...roles].sort((a, b) => ROLE_ORDER.indexOf(a) - ROLE_ORDER.indexOf(b)).map((r) => ROLE_LABELS[r] ?? r)
}
