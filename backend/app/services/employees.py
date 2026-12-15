"""Employee records: who may see and change what, validation, and change history.

Access is decided per request from the viewer's permissions and their relation to
the employee, never from what the screen shows:

- HR (employees.read): every employee, every field. PAN shown masked unless revealed (audited).
- Self: their own record; may edit contact details, address and emergency contacts.
- Anyone else: the employee "doesn't exist" (404), so IDs can't be probed.
"""

import calendar
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import PurePath

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import storage
from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt, mask_account, mask_pan
from app.core.errors import AppError, bad_request, conflict, not_found
from app.models import (
    AuditLog,
    Department,
    Designation,
    DocumentCategory,
    DocumentRequest,
    DocumentRequestStatus,
    EmergencyContact,
    Employee,
    EmployeeDocument,
    EmploymentStatus,
    Location,
    OnboardingStatus,
    ReviewStatus,
    User,
)
from app.schemas.admin import UserCreateIn
from app.schemas.employees import (
    Address,
    ChangeOut,
    DocumentOut,
    EmergencyContactIn,
    EmergencyContactOut,
    EmployeeCreateIn,
    EmployeeDetail,
    EmployeeListItem,
    EmployeeUpdateIn,
    FormerEmployeeOut,
    HistoryItem,
    OrgItemIn,
    OrgItemOut,
    OrgItemPatch,
    PersonRef,
    PreviousEmploymentOut,
    Ref,
    SelfUpdateIn,
    ShiftRef,
    Viewer,
)
from app.services import audit
from app.services import users as user_service
from app.services.audit import RequestMeta
from app.services.email import OutgoingEmail
from app.services.staff import staff

ORG_MODELS = {"departments": Department, "designations": Designation, "locations": Location}
ORG_FK = {Department: Employee.department_id, Designation: Employee.designation_id, Location: Employee.location_id}

EMPLOYMENT_FIELDS = {
    "employment_type", "date_of_joining", "department_id", "designation_id", "location_id",
    "shift_id", "reporting_manager_id", "is_fresher", "experience_years", "experience_months",
}
SELF_FIELDS = {"mobile", "address_line1", "address_line2", "city", "state", "postal_code", "country"}

FIELD_LABELS = {
    "full_name": "Full name",
    "personal_email": "Personal email",
    "work_email": "Work email",
    "mobile": "Mobile",
    "date_of_birth": "Date of birth",
    "gender": "Gender",
    "address_line1": "Address line 1",
    "address_line2": "Address line 2",
    "city": "City",
    "state": "State",
    "postal_code": "PIN code",
    "country": "Country",
    "pan": "PAN",
    "employment_type": "Employment type",
    "date_of_joining": "Joining date",
    "department_id": "Department",
    "designation_id": "Designation",
    "location_id": "Work location",
    "shift_id": "Shift",
    "reporting_manager_id": "Reporting manager",
    "is_fresher": "Fresher",
    "experience_years": "Experience (years)",
    "experience_months": "Experience (months)",
    "address_differs_from_aadhaar": "Address differs from Aadhaar",
    "emergency_contacts": "Emergency contacts",
    "bank_account_number": "Bank account number",
    "bank_ifsc": "IFSC",
    "bank_name": "Bank name",
}

def add_months(d: date, months: int) -> date:
    """Add calendar months to a date, clamping to the last day of the target month."""
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def probation_end_for(joining_date: date | None) -> date | None:
    return add_months(joining_date, 3) if joining_date else None


# Fields stored encrypted: form field -> (column, masking function)
ENCRYPTED = {"pan": ("pan_encrypted", mask_pan), "bank_account_number": ("bank_account_encrypted", mask_account)}


# ---------------------------------------------------------------- organisation lists

def list_org(db: Session, model, *, include_inactive: bool = True) -> list[OrgItemOut]:
    fk = ORG_FK[model]
    counts = dict(
        db.execute(
            select(fk, func.count(Employee.id))
            .where(fk.is_not(None), Employee.employment_status == EmploymentStatus.active)
            .group_by(fk)
        ).all()
    )
    stmt = select(model).order_by(func.lower(model.name))
    if not include_inactive:
        stmt = stmt.where(model.is_active.is_(True))
    return [
        OrgItemOut(id=i.id, name=i.name, is_active=i.is_active, address=getattr(i, "address", None),
                   employee_count=counts.get(i.id, 0))
        for i in db.scalars(stmt).all()
    ]


def _org_name_taken(db: Session, model, name: str, exclude: uuid.UUID | None = None) -> bool:
    stmt = select(model.id).where(func.lower(model.name) == name.lower())
    if exclude:
        stmt = stmt.where(model.id != exclude)
    return db.scalar(stmt) is not None


def create_org(db: Session, kind: str, data: OrgItemIn, actor: User, meta: RequestMeta) -> OrgItemOut:
    model = ORG_MODELS[kind]
    if _org_name_taken(db, model, data.name):
        raise conflict("name_taken", "That name is already in the list.", {"name": "Already in the list."})
    item = model(name=data.name, is_active=True)
    if model is Location:
        item.address = data.address
    db.add(item)
    db.flush()
    audit.record(db, f"org.{kind[:-1]}.created", actor_id=actor.id, meta=meta, entity_type=kind[:-1], entity_id=item.id,
                 details={"name": item.name})
    db.commit()
    return next(o for o in list_org(db, model) if o.id == item.id)


def patch_org(db: Session, kind: str, item_id: uuid.UUID, data: OrgItemPatch, actor: User, meta: RequestMeta) -> OrgItemOut:
    model = ORG_MODELS[kind]
    item = db.get(model, item_id)
    if item is None:
        raise not_found()
    changes = {}
    if data.name is not None and data.name != item.name:
        if _org_name_taken(db, model, data.name, exclude=item.id):
            raise conflict("name_taken", "That name is already in the list.", {"name": "Already in the list."})
        changes["name"] = [item.name, data.name]
        item.name = data.name
    if model is Location and "address" in data.model_fields_set and data.address != item.address:
        changes["address"] = [item.address, data.address]
        item.address = data.address
    if data.is_active is not None and data.is_active != item.is_active:
        changes["is_active"] = [item.is_active, data.is_active]
        item.is_active = data.is_active
    if changes:
        audit.record(db, f"org.{kind[:-1]}.updated", actor_id=actor.id, meta=meta, entity_type=kind[:-1], entity_id=item.id,
                     details={"name": item.name, "changes": changes})
        db.commit()
    return next(o for o in list_org(db, model) if o.id == item.id)


# ---------------------------------------------------------------- access

def relation(viewer: User, emp: Employee) -> str | None:
    perms = viewer.permission_codes
    if "employees.read" in perms:
        return "hr"
    if viewer.employee_id == emp.id and "me.profile" in perms:
        return "self"
    if "team.read" in perms and emp.reporting_manager_id == viewer.employee_id:
        return "manager"
    return None


def get_visible(db: Session, viewer: User, employee_id: uuid.UUID) -> tuple[Employee, str]:
    emp = db.get(Employee, employee_id)
    rel = relation(viewer, emp) if emp else None
    if emp is None or rel is None:
        raise not_found("Employee not found.")
    return emp, rel


def viewer_caps(viewer: User, emp: Employee, rel: str) -> Viewer:
    perms = viewer.permission_codes
    is_self = viewer.employee_id == emp.id
    hr_write = rel == "hr" and "employees.write" in perms
    return Viewer(
        relation=rel,
        # Nobody changes their own employment details, HR included.
        can_edit_employment=hr_write and not is_self,
        can_edit_personal=hr_write,
        can_edit_contact=hr_write or is_self,
        can_edit_emergency=hr_write or is_self,
        can_reveal_pan=rel in ("hr", "self"),
        can_view_documents=rel in ("hr", "self"),
        can_manage_documents=hr_write,
        can_view_history=rel == "hr",
        can_reveal_bank=rel in ("hr", "self"),
        can_manage_onboarding=rel == "hr" and "onboarding.manage" in perms and not is_self,
    )


# ---------------------------------------------------------------- serialising

def _ref(item) -> Ref | None:
    return Ref(id=item.id, name=item.name) if item else None


def _person(emp: Employee | None) -> PersonRef | None:
    if emp is None:
        return None
    return PersonRef(id=emp.id, employee_id=emp.employee_code, full_name=emp.full_name,
                     designation=emp.designation.name if emp.designation else None)


def to_list_item(emp: Employee, *, personal: bool = False) -> EmployeeListItem:
    """A person as shown in lists and attached to requests. The personal email is left out unless the caller is HR
    or the person themselves (personal=True): managers and others see work email and mobile only (25 Nov 2026)."""
    return EmployeeListItem(
        id=emp.id,
        employee_id=emp.employee_code,
        full_name=emp.full_name,
        personal_email=emp.personal_email if personal else None,
        work_email=emp.work_email,
        mobile=emp.mobile,
        designation=_ref(emp.designation),
        department=_ref(emp.department),
        location=_ref(emp.location),
        employment_type=emp.employment_type,
        date_of_joining=emp.date_of_joining,
        employment_status=emp.employment_status,
        date_of_exit=emp.date_of_exit,
        reporting_manager=_person(emp.reporting_manager),
    )


def to_detail(db: Session, emp: Employee, viewer: User, rel: str) -> EmployeeDetail:
    caps = viewer_caps(viewer, emp, rel)
    private = rel in ("hr", "self")
    return EmployeeDetail(
        **to_list_item(emp, personal=private).model_dump(),
        onboarding_status=emp.onboarding_status.value,
        probation_end_date=emp.probation_end_date,
        is_fresher=emp.is_fresher,
        experience_years=emp.experience_years,
        experience_months=emp.experience_months,
        address_differs_from_aadhaar=emp.address_differs_from_aadhaar,
        shift=ShiftRef(id=emp.shift.id, name=emp.shift.name) if emp.shift else None,
        has_login=emp.user is not None,
        date_of_birth=emp.date_of_birth if private else None,
        gender=emp.gender if private else None,
        address=Address(
            address_line1=emp.address_line1, address_line2=emp.address_line2, city=emp.city,
            state=emp.state, postal_code=emp.postal_code, country=emp.country,
        ) if private else None,
        pan_masked=mask_pan(decrypt(emp.pan_encrypted)) if private else None,
        bank_account_masked=mask_account(decrypt(emp.bank_account_encrypted)) if private else None,
        bank_ifsc=emp.bank_ifsc if private else None,
        bank_name=emp.bank_name if private else None,
        emergency_contacts=[
            EmergencyContactOut(name=c.name, relationship=c.relationship_, phone=c.phone) for c in emp.emergency_contacts
        ] if private else None,
        invite=_invite_for_hr(db, emp, viewer),
        previous_employee=PreviousEmploymentOut(
            id=emp.previous_employee.id,
            employee_id=emp.previous_employee.employee_code,
            full_name=emp.previous_employee.full_name,
            date_of_joining=emp.previous_employee.date_of_joining,
            date_of_exit=emp.previous_employee.date_of_exit,
        ) if emp.previous_employee else None,
        viewer=caps,
    )


def _invite_for_hr(db: Session, emp: Employee, viewer: User):
    """The invite state, for HR only (5 Dec 2026): never for the employee themselves or their manager."""
    if "onboarding.manage" not in viewer.permission_codes or viewer.employee_id == emp.id:
        return None
    return user_service.invite_state(db, emp.user)


# ---------------------------------------------------------------- listing

def list_employees(
    db: Session, *, q: str | None, department_id, designation_id, location_id,
    employment_type, status: str | None, page: int, page_size: int, sort: str,
    manager_id: uuid.UUID | None = None,
) -> tuple[list[Employee], int]:
    stmt = select(Employee).where(staff())
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(Employee.full_name).like(like), func.lower(Employee.employee_code).like(like),
                              func.lower(Employee.personal_email).like(like), func.lower(Employee.work_email).like(like)))
    for col, val in ((Employee.department_id, department_id), (Employee.designation_id, designation_id),
                     (Employee.location_id, location_id),
                     (Employee.employment_type, employment_type),
                     (Employee.reporting_manager_id, manager_id)):
        if val:
            stmt = stmt.where(col == val)
    if status in ("active", "exited"):
        stmt = stmt.where(Employee.employment_status == EmploymentStatus(status))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {
        "name": func.lower(Employee.full_name),
        "joining": Employee.date_of_joining.desc().nulls_last(),
        "id": Employee.employee_code,
    }.get(sort, Employee.employee_code)
    rows = db.scalars(stmt.order_by(order, Employee.employee_code).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return list(rows), total


def list_managers(db: Session) -> list[Employee]:
    """Active employees who have the Manager role."""
    from app.models import Role
    return list(db.scalars(
        select(Employee).join(Employee.user).where(
            staff(),
            User.is_active.is_(True),
            User.roles.any(Role.code == "manager"),
        ).order_by(Employee.full_name)
    ).unique().all())


# ---------------------------------------------------------------- validation

def _active_org(db: Session, model, item_id, field: str):
    if item_id is None:
        return None
    item = db.get(model, item_id)
    if item is None or not item.is_active:
        raise bad_request("invalid_choice", "Choose from the list.", {field: "Choose an active option from the list."})
    return item


def _check_pin(country: str | None, pin: str | None) -> None:
    if pin and (country or "India").strip().lower() == "india" and not (pin.isdigit() and len(pin) == 6):
        raise bad_request("invalid_pin", "Check the PIN code.", {"postal_code": "Enter a 6-digit PIN code."})


# ---------------------------------------------------------------- display values for history

def _display(db: Session, field: str, value) -> str | None:
    if value is None or value == "":
        return None
    if field == "department_id":
        item = db.get(Department, value)
        return item.name if item else str(value)
    if field == "designation_id":
        item = db.get(Designation, value)
        return item.name if item else str(value)
    if field == "location_id":
        item = db.get(Location, value)
        return item.name if item else str(value)
    if field == "reporting_manager_id":
        mgr = db.get(Employee, value)
        return f"{mgr.full_name} ({mgr.employee_code})" if mgr else str(value)
    if field == "shift_id":
        from app.models import Shift

        sh = db.get(Shift, value)
        return sh.name if sh else str(value)
    if field in ENCRYPTED:
        return ENCRYPTED[field][1](value)
    if hasattr(value, "value"):
        return str(value.value).replace("_", " ")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


# ---------------------------------------------------------------- create and update

def check_rehire_eligibility(db: Session, old_emp: Employee) -> tuple[bool, str | None, str | None]:
    """Allowed only if their exit was a resignation that served the full 60 days or had an approved buy-out."""
    from app.models.offboarding import ExitCase, ExitStatus, ExitType
    from app.services import settings as settings_svc

    if old_emp.employment_status != EmploymentStatus.exited:
        return False, None, "Only exited employees can be rehired."
    exit_case = db.scalar(
        select(ExitCase)
        .where(ExitCase.employee_id == old_emp.id, ExitCase.status == ExitStatus.completed)
        .order_by(ExitCase.completed_at.desc())
        .limit(1)
    )
    if exit_case is None:
        return False, None, "No completed exit record found for this employee."
    et = exit_case.exit_type
    if et != ExitType.resignation:
        labels = {
            ExitType.termination: "Termination",
            ExitType.contract_end: "End of contract",
            ExitType.absconding: "Absconding",
            ExitType.other: "Other",
        }
        return False, et.value, f"Rehire is only allowed for resignations (exit type was {labels.get(et, et.value)})."
    if exit_case.buyout_status == "approved":
        return True, et.value, None
    notice_days = int(settings_svc.get(db, "offboarding").get("notice_period_days", 60))
    if exit_case.last_working_day and exit_case.notice_given_on:
        served = (exit_case.last_working_day - exit_case.notice_given_on).days
    else:
        served = 0
    if served < notice_days:
        return False, et.value, f"Served {served} days of the {notice_days}-day notice period without an approved buy-out."
    return True, et.value, None


def list_former_for_rehire(db: Session) -> list[FormerEmployeeOut]:
    exited = list(db.scalars(
        select(Employee).where(staff(), Employee.employment_status == EmploymentStatus.exited).order_by(Employee.full_name)
    ).unique().all())
    out: list[FormerEmployeeOut] = []
    for emp in exited:
        ok, et, reason = check_rehire_eligibility(db, emp)
        out.append(FormerEmployeeOut(
            id=emp.id,
            employee_id=emp.employee_code,
            full_name=emp.full_name,
            personal_email=emp.personal_email,
            mobile=emp.mobile,
            date_of_joining=emp.date_of_joining,
            date_of_exit=emp.date_of_exit,
            exit_type=et,
            eligible=ok,
            ineligible_reason=reason,
        ))
    return out


def create_employee(db: Session, data: EmployeeCreateIn, actor: User, meta: RequestMeta) -> tuple[Employee, OutgoingEmail | None]:
    _active_org(db, Department, data.department_id, "department_id")
    _active_org(db, Designation, data.designation_id, "designation_id")
    _active_org(db, Location, data.location_id, "location_id")
    if not data.skip_onboarding:
        from app.services.onboarding import require_three_day_notice

        require_three_day_notice(data.date_of_joining)
    if data.reporting_manager_id:
        from app.models import Role
        mgr_user = db.scalar(select(User).join(User.roles).where(User.employee_id == data.reporting_manager_id, Role.code == "manager"))
        if mgr_user is None:
            raise bad_request(
                "invalid_manager",
                "Only people with the Manager role can be someone's manager.",
                {"reporting_manager_id": "Must have Manager role."},
            )
    exp_years = None if data.is_fresher else data.experience_years
    exp_months = None if data.is_fresher else data.experience_months
    fields = {
        "work_email": data.work_email.lower() if data.work_email else None,
        "date_of_joining": data.date_of_joining,
        "probation_end_date": None if data.skip_onboarding else probation_end_for(data.date_of_joining),
        "employment_type": data.employment_type,
        "department_id": data.department_id,
        "designation_id": data.designation_id,
        "location_id": data.location_id,
        "reporting_manager_id": data.reporting_manager_id,
        "is_fresher": data.is_fresher,
        "experience_years": exp_years,
        "experience_months": exp_months,
        "onboarding_status": OnboardingStatus.active if data.skip_onboarding else OnboardingStatus.invited,
    }
    if data.skip_onboarding:
        fields["onboarding_completed_at"] = datetime.now(timezone.utc)
    if data.previous_employee_id is not None:
        if data.skip_onboarding:
            # A rehire goes through onboarding like any new hire (offboarding brief, task 9).
            raise bad_request("rehire_needs_onboarding", "A rehire goes through onboarding; untick “Already works here”.",
                              {"skip_onboarding": "A rehire goes through onboarding."})
        old_emp = db.get(Employee, data.previous_employee_id)
        if old_emp is None:
            raise not_found("Former employee record not found.")
        ok, _, reason = check_rehire_eligibility(db, old_emp)
        if not ok:
            raise conflict("rehire_not_allowed", reason or "This former employee is not eligible for rehire.")
        fields["previous_employee_id"] = old_emp.id
    codes = sorted(r.code for r in user_service.resolve_hr_roles(db, data.roles))  # checked before anything is created
    user, outgoing, _ = user_service.create_user(
        db,
        UserCreateIn(full_name=data.full_name, personal_email=data.personal_email, mobile=data.mobile, roles=codes),
        actor, meta, employee_fields=fields,
    )
    emp = user.employee
    user_service.record_hr_roles(db, user, [], actor, meta)
    audit.record(db, "employee.created", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "onboarding": not data.skip_onboarding,
                          **({"previous_employee_id": str(data.previous_employee_id)} if data.previous_employee_id else {})})
    db.commit()
    return emp, outgoing


def _apply(db: Session, emp: Employee, values: dict) -> list[ChangeOut]:
    changes: list[ChangeOut] = []
    for field, new in values.items():
        if field in ENCRYPTED:
            column, mask = ENCRYPTED[field]
            old_plain = decrypt(getattr(emp, column))
            if old_plain != new:
                changes.append(ChangeOut(field=FIELD_LABELS[field], before=mask(old_plain), after=mask(new)))
                setattr(emp, column, encrypt(new) if new else None)
            continue
        old = getattr(emp, field)
        if field in ("personal_email", "work_email") and new:
            new = new.lower()
        if old != new:
            changes.append(ChangeOut(field=FIELD_LABELS[field], before=_display(db, field, old), after=_display(db, field, new)))
            setattr(emp, field, new)
    return changes


def update_employee(db: Session, emp: Employee, data: EmployeeUpdateIn, actor: User, meta: RequestMeta) -> Employee:
    values = data.model_dump(include=data.model_fields_set)
    for required in ("full_name", "personal_email", "employment_type", "date_of_joining"):
        if required in values and values[required] is None:
            raise bad_request("required", "Some fields need attention.", {required: "This can’t be empty."})
    if actor.employee_id == emp.id:
        blocked = EMPLOYMENT_FIELDS & set(values)
        if blocked:
            raise AppError(403, "self_change_not_allowed", "You can’t change your own employment details. Ask another HR admin.")
    if "personal_email" in values:
        email = values["personal_email"].lower()
        dup = db.scalar(select(Employee).where(func.lower(Employee.personal_email) == email, Employee.id != emp.id,
                                               Employee.employment_status == EmploymentStatus.active))
        if dup is not None:
            raise conflict("email_in_use", "An active employee already uses this email.",
                           {"personal_email": f"Already used by {dup.employee_code}."})
    if "department_id" in values:
        _active_org(db, Department, values["department_id"], "department_id")
    if "designation_id" in values:
        _active_org(db, Designation, values["designation_id"], "designation_id")
    if "location_id" in values:
        _active_org(db, Location, values["location_id"], "location_id")
    if "reporting_manager_id" in values:
        mgr_id = values["reporting_manager_id"]
        if mgr_id is not None:
            if mgr_id == emp.id:
                raise bad_request("invalid_manager", "An employee cannot be their own manager.", {"reporting_manager_id": "Cannot be own manager."})
            from app.models import Role
            mgr_user = db.scalar(select(User).join(User.roles).where(User.employee_id == mgr_id, Role.code == "manager"))
            if mgr_user is None:
                raise bad_request(
                    "invalid_manager",
                    "Only people with the Manager role can be someone's manager.",
                    {"reporting_manager_id": "Must have Manager role."},
                )
    if values.get("shift_id"):
        from app.models import Shift

        sh = db.get(Shift, values["shift_id"])
        if sh is None or not sh.is_active:
            raise bad_request("invalid_shift", "Choose an active shift.", {"shift_id": "Choose an active shift."})
    if values.get("is_fresher") is True:
        values["experience_years"] = None
        values["experience_months"] = None
    _check_pin(values.get("country", emp.country), values.get("postal_code", emp.postal_code))
    joining_changed_in_onboarding = (
        "date_of_joining" in values
        and values["date_of_joining"] != emp.date_of_joining
        and emp.onboarding_status not in (OnboardingStatus.active, OnboardingStatus.cancelled)
    )
    if "date_of_joining" in values and values["date_of_joining"] is not None and values["date_of_joining"] != emp.date_of_joining:
        from app.services.onboarding import is_new_hire, require_three_day_notice

        if is_new_hire(emp):
            require_three_day_notice(values["date_of_joining"])
    old_joining = emp.date_of_joining
    changes = _apply(db, emp, values)
    if "date_of_joining" in values and emp.date_of_joining != old_joining:
        from app.services.onboarding import is_new_hire

        if is_new_hire(emp):
            emp.probation_end_date = probation_end_for(emp.date_of_joining)
            emp.probation_reminder_sent_at = None
    if joining_changed_in_onboarding:
        from app.services.onboarding import notify_offer_voided, void_offer_if_any

        voided = void_offer_if_any(emp)
        if voided and emp.date_of_joining is not None:
            notify_offer_voided(db, emp, emp.date_of_joining, actor.id)
        audit.record(
            db,
            "onboarding.joining_date_changed",
            actor_id=actor.id,
            meta=meta,
            entity_type="employee",
            entity_id=emp.id,
            details={
                "employee_id": emp.employee_code,
                "before": old_joining.isoformat() if old_joining else None,
                "after": emp.date_of_joining.isoformat() if emp.date_of_joining else None,
                "offer_voided": voided,
            },
        )
    if changes:
        audit.record(db, "employee.updated", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code, "self_service": False,
                              "changes": [c.model_dump() for c in changes]})
    db.commit()
    db.refresh(emp)
    return emp


def update_self(db: Session, emp: Employee, data: SelfUpdateIn, actor: User, meta: RequestMeta) -> Employee:
    values = {k: v for k, v in data.model_dump(include=data.model_fields_set).items() if k in SELF_FIELDS}
    if values.get("is_fresher") is True:
        values["experience_years"] = None
        values["experience_months"] = None
    _check_pin(values.get("country", emp.country), values.get("postal_code", emp.postal_code))
    return _save(db, emp, values, actor, meta, self_service=True)


def _save(db: Session, emp: Employee, values: dict, actor: User, meta: RequestMeta, *, self_service: bool) -> Employee:
    changes = _apply(db, emp, values)
    if changes:
        audit.record(db, "employee.updated", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code, "self_service": self_service,
                              "changes": [c.model_dump() for c in changes]})
    db.commit()
    db.refresh(emp)
    return emp


def set_emergency_contacts(db: Session, emp: Employee, contacts: list[EmergencyContactIn], actor: User, meta: RequestMeta) -> Employee:
    before = ", ".join(f"{c.name} ({c.relationship_})" for c in emp.emergency_contacts) or None
    emp.emergency_contacts = [
        EmergencyContact(position=i, name=c.name, relationship_=c.relationship, phone=c.phone) for i, c in enumerate(contacts)
    ]
    after = ", ".join(f"{c.name} ({c.relationship})" for c in contacts) or None
    if before != after:
        audit.record(db, "employee.updated", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code, "self_service": actor.employee_id == emp.id,
                              "changes": [{"field": FIELD_LABELS["emergency_contacts"], "before": before, "after": after}]})
    db.commit()
    db.refresh(emp)
    return emp


def reveal_pan(db: Session, emp: Employee, actor: User, meta: RequestMeta) -> str | None:
    pan = decrypt(emp.pan_encrypted)
    if pan:
        audit.record(db, "employee.pan.viewed", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code})
        db.commit()
    return pan


def reveal_bank_account(db: Session, emp: Employee, actor: User, meta: RequestMeta) -> str | None:
    number = decrypt(emp.bank_account_encrypted)
    if number:
        audit.record(db, "employee.bank_account.viewed", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                     details={"employee_id": emp.employee_code})
        db.commit()
    return number


# ---------------------------------------------------------------- documents

_SIGNATURES = (
    (b"%PDF-", "application/pdf", ".pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
)


def _sniff(data: bytes) -> tuple[str, str] | None:
    for sig, ctype, ext in _SIGNATURES:
        if data.startswith(sig):
            return ctype, ext
    return None


def _safe_filename(name: str | None) -> str:
    base = PurePath(name or "document").name
    base = re.sub(r"[^\w.\- ()]+", "_", base).strip(" .") or "document"
    return base[:200]


def list_documents(db: Session, emp: Employee) -> list[DocumentOut]:
    rows = db.execute(
        select(EmployeeDocument, Employee.full_name)
        .outerjoin(User, User.id == EmployeeDocument.uploaded_by_id)
        .outerjoin(Employee, Employee.id == User.employee_id)
        .where(EmployeeDocument.employee_id == emp.id, EmployeeDocument.deleted_at.is_(None))
        .order_by(EmployeeDocument.uploaded_at.desc())
    ).all()
    waiting = dict(db.execute(
        select(DocumentRequest.document_id, DocumentRequest.id)
        .where(DocumentRequest.employee_id == emp.id, DocumentRequest.status == DocumentRequestStatus.uploaded)
    ).all())
    out = []
    for d, name in rows:
        o = document_out(d, name)
        o.system_letter = d.category in (DocumentCategory.offer_letter, DocumentCategory.exit_letter)
        o.request_id = waiting.get(d.id)
        out.append(o)
    return out


def document_out(d: EmployeeDocument, uploaded_by: str | None) -> DocumentOut:
    return DocumentOut(
        id=d.id, category=d.category, title=d.title, original_filename=d.original_filename, content_type=d.content_type,
        size_bytes=d.size_bytes, uploaded_at=d.uploaded_at, uploaded_by=uploaded_by,
        document_type=_ref(d.document_type), review_status=d.review_status.value if d.review_status else None,
        review_note=d.review_note, reviewed_at=d.reviewed_at,
    )


# Every employee document (letters and onboarding uploads alike) goes to SharePoint when it is switched on (4 Dec 2026).
# Payslips, leave certificates and training files are not employee documents and stay on the server.


def storage_unavailable(*, saving: bool) -> AppError:
    """503 for a file kept in SharePoint while SharePoint can't be reached: nothing was changed, try again later."""
    if saving:
        return AppError(503, "storage_unavailable",
                        "SharePoint can’t be reached right now, so nothing was saved or sent. Try again in a few minutes.")
    return AppError(503, "storage_unavailable",
                    "This file is kept in SharePoint, which can’t be reached right now. Try again in a few minutes.")


def upload_document(db: Session, emp: Employee, *, data: bytes, filename: str | None, category: DocumentCategory,
                    title: str | None, actor: User, meta: RequestMeta, document_type_id: uuid.UUID | None = None,
                    review_status: ReviewStatus | None = None) -> EmployeeDocument:
    limit = get_settings().max_upload_mb * 1024 * 1024
    if len(data) == 0:
        raise bad_request("empty_file", "The file is empty.", {"file": "Choose a file that isn’t empty."})
    if len(data) > limit:
        raise bad_request("file_too_large", "The file is too large.", {"file": f"Files can be up to {get_settings().max_upload_mb} MB."})
    sniffed = _sniff(data)
    if sniffed is None:
        raise bad_request("unsupported_file", "That file type isn’t allowed.", {"file": "Upload a PDF, JPG or PNG."})
    ctype, ext = sniffed
    clean_name = _safe_filename(filename)
    clean_title = " ".join((title or "").split())[:150] or PurePath(clean_name).stem[:150]
    try:
        today = (datetime.now(timezone.utc) + timedelta(minutes=get_settings().org_utc_offset_minutes)).date()
        key = storage.save_employee_document(data, local_prefix=f"employees/{emp.id}", extension=ext, folder=emp.employee_code,
                                             filename=f"{clean_title} - {emp.employee_code} - {today.isoformat()}{ext}",
                                             content_type=ctype)
    except storage.StorageUnavailable:
        raise storage_unavailable(saving=True) from None
    doc = EmployeeDocument(employee_id=emp.id, category=category, title=clean_title, original_filename=clean_name,
                           content_type=ctype, size_bytes=len(data), storage_key=key, uploaded_by_id=actor.id,
                           document_type_id=document_type_id, review_status=review_status)
    db.add(doc)
    db.flush()
    audit.record(db, "employee.document.uploaded", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "title": clean_title, "category": category.value})
    db.commit()
    return doc


def _get_document(db: Session, emp: Employee, doc_id: uuid.UUID) -> EmployeeDocument:
    doc = db.get(EmployeeDocument, doc_id)
    if doc is None or doc.employee_id != emp.id or doc.deleted_at is not None:
        raise not_found("Document not found.")
    return doc


def remove_document(db: Session, emp: Employee, doc_id: uuid.UUID, actor: User, meta: RequestMeta) -> None:
    """Hidden from everyone; the file is kept until a retention rule is decided. Used by a new hire removing their own
    upload during onboarding. HR's Delete for current staff is document_requests.delete_and_request (15 Dec 2026)."""
    doc = _get_document(db, emp, doc_id)
    doc.deleted_at = datetime.now(timezone.utc)
    audit.record(db, "employee.document.removed", actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "title": doc.title})
    db.commit()


def download_document(db: Session, emp: Employee, doc_id: uuid.UUID, actor: User, meta: RequestMeta,
                      viewed: bool = False) -> tuple[EmployeeDocument, bytes]:
    doc = _get_document(db, emp, doc_id)
    try:
        data = storage.read(doc.storage_key)
    except FileNotFoundError:
        raise AppError(410, "file_missing", "This file is no longer available. Ask HR to request it again.") from None
    except storage.StorageUnavailable:
        raise storage_unavailable(saving=False) from None
    action = "employee.document.viewed" if viewed else "employee.document.downloaded"
    audit.record(db, action, actor_id=actor.id, meta=meta, entity_type="employee", entity_id=emp.id,
                 details={"employee_id": emp.employee_code, "title": doc.title})
    db.commit()
    return doc, data


# ---------------------------------------------------------------- history

_HISTORY_NOTES = {
    "employee.created": "Record created",
    "employee.pan.viewed": "PAN revealed",
    "employee.bank_account.viewed": "Bank account number revealed",
    "onboarding.submitted": "Onboarding submitted",
    "onboarding.returned": "Onboarding sent back for changes",
    "onboarding.completed": "Onboarding verified and completed",
    "onboarding.flagged": "Asked to complete onboarding",
    "onboarding.reminder.sent": "Onboarding reminder emailed",
    "onboarding.joining_date_changed": "Onboarding joining date changed",
    "onboarding.cancelled": "Onboarding cancelled",
    "onboarding.documents.purge_warned": "Cancelled onboarding document deletion warning emailed to HR",
    "onboarding.documents.purged": "Cancelled onboarding documents deleted after 7 days",
    "onboarding.offer.released": "Offer letter released",
    "onboarding.offer.signed": "Signed offer letter uploaded",
    "onboarding.offer.returned": "Signed offer letter sent back",
    "onboarding.document.verified": "Document verified",
    "onboarding.document.rejected": "Document rejected",
    "employee.document.uploaded": "Document uploaded",
    "employee.document.removed": "Document removed",
    "employee.document.downloaded": "Document downloaded",
    "offboarding.started": "Exit started",
    "offboarding.resignation.submitted": "Resignation submitted",
    "offboarding.resignation.withdrawn": "Resignation withdrawn",
    "offboarding.resignation.accepted": "Resignation accepted",
    "offboarding.updated": "Exit details changed",
    "offboarding.cancelled": "Exit cancelled",
    "offboarding.completed": "Left the company; sign-in switched off",
    "offboarding.checklist.done": "Exit task done",
    "offboarding.checklist.reopened": "Exit task reopened",
}


def history(db: Session, emp: Employee, page: int, page_size: int) -> tuple[list[HistoryItem], int]:
    stmt = (
        select(AuditLog, User.username, Employee.full_name)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .outerjoin(Employee, Employee.id == User.employee_id)
        .where(AuditLog.entity_type == "employee", AuditLog.entity_id == str(emp.id))
    )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    items = []
    for a, code, name in rows:
        note = _HISTORY_NOTES.get(a.action)
        if a.details.get("title"):
            note = f"{note}: {a.details['title']}"
        if a.details.get("self_service"):
            note = "Updated by the employee"
        if a.details.get("note") and a.action.startswith(("onboarding.", "offboarding.")):
            note = f"{note}: “{a.details['note']}”"
        items.append(HistoryItem(
            id=a.id, occurred_at=a.occurred_at, action=a.action, actor_employee_id=code, actor_name=name,
            changes=[ChangeOut(**c) for c in a.details.get("changes", []) if isinstance(c, dict)], note=note,
        ))
    return items, total
