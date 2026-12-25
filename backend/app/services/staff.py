"""Who counts as staff in HR's lists.

Everyone with an account has an employee record, including people who only run the system (the System Admin).
HR's lists (directory, attendance, leave, timesheets, payroll, training, dashboard) show staff only: people whose
account has self-service (the Employee role, or a role that includes it) and records without an account. A System
Admin who is also a member of staff is given the Employee role and then appears like anyone else (11 Nov 2026).
"""

from sqlalchemy import exists, not_, or_, select

from app.models import Employee, Permission, User
from app.models.auth import role_permissions, user_roles

SELF_SERVICE = "me.profile"


def staff():
    """SQL condition on Employee: true for staff."""
    has_self_service = exists(
        select(1).select_from(User)
        .join(user_roles, user_roles.c.user_id == User.id)
        .join(role_permissions, role_permissions.c.role_id == user_roles.c.role_id)
        .join(Permission, Permission.id == role_permissions.c.permission_id)
        .where(User.employee_id == Employee.id, Permission.code == SELF_SERVICE)
        .correlate(Employee)
    )
    has_account = exists(select(1).select_from(User).where(User.employee_id == Employee.id).correlate(Employee))
    return or_(has_self_service, not_(has_account))


def is_staff(emp: Employee) -> bool:
    user = emp.user
    return user is None or SELF_SERVICE in user.permission_codes
