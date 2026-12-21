"""Permission catalog and default role grants.

Permissions are what the backend checks. Roles are just named bundles of them.

Roles (decided 11 Nov 2026):
- System Admin: users, roles and the audit log only. Nothing about employees or pay.
- HR Admin: all employee work, and approves everyone's leave, timesheets and attendance requests.
- Employee: self-service.
There is no Manager role. The System Admin can add custom roles (e.g. CEO, CFO) with any of these permissions.
Requests from people who hold a module's "manage" permission (i.e. HR) are decided by one person the
System Admin names; that person gets the derived permission APPROVE_HR (never stored on a role).
A payroll run is prepared by HR, verified and paid by Finance (payroll.verify), and approved by the Director (payroll.approve).
"""

from typing import Final

PERMISSIONS: Final[dict[str, str]] = {
    # Administration (System Admin)
    "users.read": "View user accounts",
    "users.write": "Activate and deactivate accounts, assign roles, resend invites",
    "roles.read": "View roles and their permissions",
    "roles.write": "Create and change custom roles; choose who approves HR's own requests",
    "audit.read": "View the audit log",
    # HR
    "dashboard.hr": "View the HR dashboard",
    "settings.manage": "Company HR setup: departments, designations, office network, shifts, holidays",
    "employees.read": "View all employee records",
    "employees.write": "Create and edit employee records",
    "onboarding.manage": "Run onboarding and verify documents",
    "offboarding.manage": "Run exits and exit checklists",
    "attendance.manage": "Administer attendance and approve attendance requests",
    "leave.manage": "Administer leave and approve leave requests",
    "reimbursements.manage": "View and decide reimbursement claims (HR)",
    "timesheets.manage": "Administer and approve timesheets",
    "training.manage": "Manage training programs and assignments",
    "training.escalations": "Receive escalated training non-compliance (Director)",
    "payroll.read": "View payroll runs and salary data",
    "payroll.manage": "Configure and run payroll",
    "payroll.verify": "Verify payroll and record salary payment (Finance)",
    "payroll.approve": "Approve payroll and salary changes (Director)",
    # Manager (direct reports only, 20 Nov 2026)
    "team.read": "View own team members and their work details",
    "team.approve": "Approve leave, timesheets and attendance requests for own team",
    "team.manage": "Add and remove people from own team",
    # Self-service
    "me.profile": "View and update own profile",
    "me.attendance": "Check in, check out and view own attendance",
    "me.leave": "Apply for and view own leave",
    "me.timesheets": "Submit and view own timesheets",
    "me.payslips": "View own released payslips",
    "me.training": "View and complete assigned training",
    "me.reimbursements": "Submit and view own reimbursement claims",
}

# Derived, not assignable: held only by the person named to approve HR's own requests.
APPROVE_HR: Final = "approvals.hr_requests"

SELF_SERVICE: Final = {p for p in PERMISSIONS if p.startswith("me.")}
PAYROLL: Final = {"payroll.read", "payroll.manage", "payroll.verify", "payroll.approve"}

ROLES: Final[dict[str, dict]] = {
    "super_admin": {
        "name": "System Admin",
        "description": "Users, roles and the audit log. No access to employee records or pay.",
        "permissions": {"users.read", "users.write", "roles.read", "roles.write", "audit.read"},
    },
    "hr_admin": {
        "name": "HR Admin",
        "description": "Employees, onboarding, offboarding, attendance, leave, timesheets, payroll and training, and all approvals.",
        "permissions": {
            "dashboard.hr",
            "settings.manage",
            "employees.read",
            "employees.write",
            "onboarding.manage",
            "offboarding.manage",
            "attendance.manage",
            "leave.manage",
            "reimbursements.manage",
            "timesheets.manage",
            "payroll.read",
            "payroll.manage",  # HR prepares payroll; Finance verifies and pays, Director approves
            "training.manage",
        }
        | SELF_SERVICE,
    },
    "employee": {
        "name": "Employee",
        "description": "Self-service for own records.",
        "permissions": set(SELF_SERVICE),
    },
    "manager": {
        "name": "Manager",
        "description": "Direct reports: attendance, leave and timesheet approvals, and team management.",
        "permissions": {"team.read", "team.approve", "team.manage"} | SELF_SERVICE,
    },
}

BUILT_IN: Final = frozenset(ROLES)

# Only a System Admin may grant the System Admin role.
PRIVILEGED_ROLES: Final = {"super_admin"}

# A role carrying any of these can only be given by someone who has them all (System Admin).
ADMIN_PERMISSIONS: Final = {"users.write", "roles.write"}
