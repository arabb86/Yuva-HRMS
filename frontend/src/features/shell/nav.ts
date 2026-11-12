import {
  BarChart3,
  BookOpen,
  CalendarRange,
  FolderKanban,
  Inbox,
  Layers,
  Library,
  ListChecks,
  Scale,
  Settings2,
  Table2,
  Building2,
  CalendarCheck,
  CalendarDays,
  ClipboardList,
  Clock,
  FileText,
  Home,
  IdCard,
  LogOut as Exit,
  ScrollText,
  ShieldCheck,
  UserPlus,
  UserRound,
  Users,
  Wallet,
  type LucideIcon,
} from 'lucide-react'

/**
 * Navigation: one parent per module, each holding its pages. A person's own page (My leave)
 * sits next to HR's pages for the same module (Requests, Calendar, ...). `permission` only
 * decides what is shown; the server enforces every request regardless.
 *
 * A sub-page that is a view of a bigger page is linked as `?view=...`; `view` names that
 * value so the menu can tell which one is open. `details` marks the item that owns the
 * page's detail screens (/hr/leave/<id> belongs to Balances), otherwise the page's first item does.
 */
export type NavItem = {
  to: string; label: string; icon: LucideIcon; permission?: string; phase?: number; details?: boolean
  /** The menu label when this is the only page of its module the person sees (an employee's "Leave", not "My leave"). */
  alone?: string
}
export type NavModule = { id: string; label: string; icon: LucideIcon; items: NavItem[] }

export const MODULES: NavModule[] = [
  { id: 'home', label: 'Home', icon: Home, items: [{ to: '/', label: 'Home', icon: Home }] },
  {
    id: 'employees', label: 'Employees', icon: Users, items: [
      { to: '/me/profile', label: 'My profile', icon: IdCard, permission: 'me.profile' },
      { to: '/hr/employees', label: 'Directory', icon: Users, permission: 'employees.read' },
      { to: '/hr/organisation', label: 'Organisation', icon: Building2, permission: 'settings.manage' },
    ],
  },
  {
    id: 'onboarding', label: 'Onboarding', icon: UserPlus, items: [
      { to: '/hr/onboarding', label: 'New joiners', icon: UserPlus, permission: 'onboarding.manage' },
      { to: '/hr/onboarding?view=settings', label: 'Settings', icon: Settings2, permission: 'onboarding.manage' },
    ],
  },
  {
    id: 'offboarding', label: 'Offboarding', icon: Exit, items: [
      { to: '/hr/offboarding', label: 'People leaving', icon: Exit, permission: 'offboarding.manage' },
      { to: '/hr/offboarding?view=settings', label: 'Exit checklist', icon: ListChecks, permission: 'offboarding.manage' },
    ],
  },
  {
    id: 'attendance', label: 'Attendance', icon: Clock, items: [
      { to: '/me/attendance', label: 'My attendance', alone: 'Attendance', icon: Clock, permission: 'me.attendance' },
      { to: '/hr/attendance', label: 'Day', icon: CalendarCheck, permission: 'attendance.manage' },
      { to: '/hr/attendance?view=month', label: 'Monthly report', icon: Table2, permission: 'attendance.manage' },
      { to: '/hr/attendance?view=requests', label: 'Requests', icon: Inbox, permission: 'attendance.manage' },
      { to: '/hr/attendance?view=settings', label: 'Settings', icon: Settings2, permission: 'attendance.manage' },
    ],
  },
  {
    id: 'leave', label: 'Leave', icon: CalendarDays, items: [
      { to: '/me/leave', label: 'My leave', alone: 'Leave', icon: CalendarDays, permission: 'me.leave' },
      { to: '/hr/leave', label: 'Requests', icon: Inbox, permission: 'leave.manage' },
      { to: '/hr/leave?view=calendar', label: 'Calendar', icon: CalendarRange, permission: 'leave.manage' },
      { to: '/hr/leave?view=balances', label: 'Balances', icon: Scale, permission: 'leave.manage', details: true },
      { to: '/hr/leave?view=types', label: 'Leave policy', icon: ScrollText, permission: 'leave.manage' },
    ],
  },
  {
    id: 'timesheets', label: 'Timesheets', icon: ClipboardList, items: [
      { to: '/me/timesheets', label: 'My timesheets', alone: 'Timesheets', icon: ClipboardList, permission: 'me.timesheets' },
      { to: '/hr/timesheets', label: 'Review', icon: Inbox, permission: 'timesheets.manage' },
      { to: '/hr/timesheets?view=report', label: 'Report', icon: Table2, permission: 'timesheets.manage', details: true },
      { to: '/hr/timesheets?view=setup', label: 'Projects and categories', icon: FolderKanban, permission: 'timesheets.manage' },
    ],
  },
  {
    id: 'payroll', label: 'Payroll', icon: Wallet, items: [
      { to: '/me/payslips', label: 'My payslips', alone: 'Payslips', icon: FileText, permission: 'me.payslips' },
      { to: '/hr/payroll', label: 'Months', icon: CalendarRange, permission: 'payroll.read' },
      { to: '/hr/payroll?view=salaries', label: 'Salaries', icon: Wallet, permission: 'payroll.read' },
      { to: '/hr/payroll?view=components', label: 'Salary components', icon: Layers, permission: 'payroll.read' },
      { to: '/hr/payroll?view=settings', label: 'Settings', icon: Settings2, permission: 'payroll.manage' },
    ],
  },
  {
    id: 'training', label: 'Training', icon: BookOpen, items: [
      { to: '/me/training', label: 'My training', alone: 'Training', icon: BookOpen, permission: 'me.training' },
      { to: '/hr/training', label: 'Trainings', icon: Library, permission: 'training.manage' },
      { to: '/hr/training?view=progress', label: 'Progress', icon: BarChart3, permission: 'training.manage' },
    ],
  },
  {
    id: 'approvals', label: 'HR’s requests', icon: CalendarCheck, items: [
      { to: '/approvals', label: 'Leave', icon: CalendarDays, permission: 'approvals.hr_requests' },
      { to: '/approvals?view=timesheets', label: 'Timesheets', icon: ClipboardList, permission: 'approvals.hr_requests' },
      { to: '/approvals?view=attendance', label: 'Attendance', icon: Clock, permission: 'approvals.hr_requests' },
    ],
  },
  {
    id: 'admin', label: 'Administration', icon: ShieldCheck, items: [
      { to: '/admin/users', label: 'Users', icon: UserRound, permission: 'users.read' },
      { to: '/admin/roles', label: 'Roles', icon: ShieldCheck, permission: 'roles.read' },
      { to: '/admin/audit', label: 'Audit log', icon: ScrollText, permission: 'audit.read' },
    ],
  },
]

/** Every page in the menu, each with the module it belongs to. */
export const NAV_ITEMS: (NavItem & { module: string })[] = MODULES.flatMap((m) => m.items.map((i) => ({ ...i, module: m.label })))

export const PLACEHOLDERS: NavItem[] = NAV_ITEMS.filter((i) => i.phase !== undefined)

/** The modules and pages this person may open (a module with none is left out). */
export function visibleModules(can: (p: string) => boolean): NavModule[] {
  return MODULES.map((m) => ({ ...m, items: m.items.filter((i) => i.phase === undefined && (!i.permission || can(i.permission))) }))
    .filter((m) => m.items.length > 0)
}

/**
 * The menu item for the page being shown: the same path and view; else, on the page's own path,
 * its default item; else, for a detail screen under the path, the item marked `details` (or the first).
 */
export function activeItem(modules: NavModule[], pathname: string, search: string): string | undefined {
  const items = modules.flatMap((m) => m.items)
  const view = new URLSearchParams(search).get('view')
  const split = (to: string) => { const [path, q = ''] = to.split('?'); return { path, view: new URLSearchParams(q).get('view') } }
  const exact = items.filter((i) => split(i.to).path === pathname)
  if (exact.length) {
    return (exact.find((i) => view !== null && split(i.to).view === view) ?? exact.find((i) => split(i.to).view === null) ?? exact[0]).to
  }
  const under = items.filter((i) => split(i.to).path !== '/' && pathname.startsWith(`${split(i.to).path}/`))
  if (!under.length) return undefined
  const longest = Math.max(...under.map((i) => split(i.to).path.length))
  const best = under.filter((i) => split(i.to).path.length === longest)
  return (best.find((i) => i.details) ?? best.find((i) => split(i.to).view === null) ?? best[0]).to
}

/** Names of the built-in roles. Custom roles (CEO, CFO, ...) carry their own names from the server. */
export const ROLE_LABELS: Record<string, string> = {
  super_admin: 'System Admin',
  hr_admin: 'HR Admin',
  employee: 'Employee',
}

const ROLE_ORDER = ['super_admin', 'hr_admin', 'employee']

/** Role names, most senior first, e.g. ["HR Admin", "Employee"]. */
export function roleNames(roles: string[]): string[] {
  const rank = (r: string) => (ROLE_ORDER.includes(r) ? ROLE_ORDER.indexOf(r) : 1.5)
  return [...roles].sort((a, b) => rank(a) - rank(b)).map((r) => ROLE_LABELS[r] ?? r.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()))
}
