"""Permission catalog and default role grants.

Permissions are what the backend checks. Roles are just named bundles of them.
Payroll: HR Admin prepares and finalises payroll (decided 10 Nov 2026; no separate
approval). Super Admin has no payroll access, so salaries stay with HR.
"payroll.approve" is kept for a future approval step and granted to no role.
"""

from typing import Final

PERMISSIONS: Final[dict[str, str]] = {
    # Administration
    "users.read": "View user accounts",
    "users.write": "Create users, assign roles, activate and deactivate accounts",
    "roles.read": "View roles and their permissions",
    "audit.read": "View the audit log",
    "settings.manage": "Change system settings (office networks, SMTP, reminders)",
    "dashboard.hr": "View the HR dashboard",
    # Employee records (Phase 2+)
    "employees.read": "View all employee records",
    "employees.write": "Create and edit employee records",
    "onboarding.manage": "Run onboarding and verify documents",
    "offboarding.manage": "Run exits and exit checklists",
    "attendance.manage": "Administer attendance and corrections for everyone",
    "leave.manage": "Administer leave policies, balances and overrides",
    "timesheets.manage": "Administer all timesheets",
    "training.manage": "Manage training programs and assignments",
    "payroll.read": "View payroll runs and salary data",
    "payroll.manage": "Configure and run payroll",
    "payroll.approve": "Approve and finalize payroll runs",
    # Manager scope (direct reports only)
    "team.read": "View own team",
    "attendance.approve.team": "Approve team attendance corrections",
    "leave.approve.team": "Approve team leave requests",
    "timesheets.approve.team": "Approve team timesheets",
    # Self-service
    "me.profile": "View and update own profile",
    "me.attendance": "Check in, check out and view own attendance",
    "me.leave": "Apply for and view own leave",
    "me.timesheets": "Submit and view own timesheets",
    "me.payslips": "View own released payslips",
    "me.training": "View and complete assigned training",
}

SELF_SERVICE: Final = {p for p in PERMISSIONS if p.startswith("me.")}
PAYROLL: Final = {"payroll.read", "payroll.manage", "payroll.approve"}

ROLES: Final[dict[str, dict]] = {
    "super_admin": {
        "name": "Super Admin",
        "description": "System administration: users, roles and settings.",
        "permissions": set(PERMISSIONS) - PAYROLL,
    },
    "hr_admin": {
        "name": "HR Admin",
        "description": "Employee records, onboarding, attendance, leave, timesheets, payroll and training.",
        "permissions": {
            "dashboard.hr",
            "settings.manage",
            "employees.read",
            "employees.write",
            "onboarding.manage",
            "offboarding.manage",
            "attendance.manage",
            "leave.manage",
            "timesheets.manage",
            "payroll.read",
            "payroll.manage",  # HR prepares and finalises payroll; there is no separate approval (10 Nov 2026)
            "training.manage",
            "audit.read",
        }
        | SELF_SERVICE,
    },
    "manager": {
        "name": "Manager",
        "description": "Own team: attendance, leave and timesheet approvals.",
        "permissions": {"team.read", "attendance.approve.team", "leave.approve.team", "timesheets.approve.team"}
        | SELF_SERVICE,
    },
    "employee": {
        "name": "Employee",
        "description": "Self-service for own records.",
        "permissions": set(SELF_SERVICE),
    },
}

# Only a Super Admin may grant the Super Admin role.
PRIVILEGED_ROLES: Final = {"super_admin"}
