"""Reimbursements: employee expense claims, manager approval, Finance verify & payout."""

import io
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import csv_safe, storage
from app.core.config import get_settings
from app.core.errors import AppError, bad_request, conflict, forbidden, not_found
from app.models import ComponentMethod, Employee, PayrollRun, SalaryComponent, User
from app.models.payroll import LOCKED_RUN_STATUSES
from app.models.reimbursement import (
    ReimbursementClaim,
    ReimbursementPayoutMode,
    ReimbursementReceipt,
    ReimbursementStatus,
    ReimbursementType,
)
from app.schemas.reimbursement import ClaimOut, ReceiptOut, VerifyClaimIn
from app.services import approvals, audit
from app.services import attendance as att
from app.services import employees as emp_service
from app.services import notifications as notif
from app.services.audit import RequestMeta
from app.services.email import OutgoingEmail, queue_email

MANAGE_PERM = "reimbursements.manage"

TYPE_LABELS = {
    ReimbursementType.mobile_internet: "Mobile and internet",
    ReimbursementType.business_travel: "Business travel",
    ReimbursementType.client_meeting: "Client meeting",
    ReimbursementType.other_pre_approved: "Other pre-approved expense",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _names(db: Session, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    clean = [i for i in ids if i]
    if not clean:
        return {}
    rows = db.execute(select(User.id, Employee.full_name).outerjoin(Employee, Employee.id == User.employee_id).where(User.id.in_(clean))).all()
    return {uid: name or "User" for uid, name in rows}


def _can_manager_decide(db: Session, viewer: User, emp: Employee) -> bool:
    if viewer.employee_id == emp.id:
        return False
    if approvals.goes_to_named(db, emp, MANAGE_PERM):
        return approvals.is_hr_request_approver(db, viewer)
    mgr = att._active_manager(db, emp)
    if mgr is not None:
        return viewer.id == mgr.id
    return MANAGE_PERM in viewer.permission_codes


def _to_out(db: Session, c: ReimbursementClaim, viewer: User | None = None) -> ClaimOut:
    names = _names(db, {c.manager_reviewer_id, c.finance_reviewer_id})
    comp_name = None
    if c.payroll_component_id:
        comp = db.get(SalaryComponent, c.payroll_component_id)
        comp_name = comp.name if comp else None
    is_owner = viewer is not None and viewer.employee_id == c.employee_id
    editable_status = c.status in (ReimbursementStatus.submitted, ReimbursementStatus.returned)
    can_mgr = (
        viewer is not None
        and c.status == ReimbursementStatus.submitted
        and _can_manager_decide(db, viewer, c.employee)
    )
    can_fin = (
        viewer is not None
        and c.status == ReimbursementStatus.manager_approved
        and "payroll.verify" in viewer.permission_codes
        and viewer.employee_id != c.employee_id
    )
    return ClaimOut(
        id=c.id,
        employee=emp_service.to_list_item(c.employee),
        claim_type=c.claim_type.value,
        expense_date=c.expense_date,
        amount=c.amount,
        business_purpose=c.business_purpose,
        project_client=c.project_client,
        pre_approved_by=c.pre_approved_by,
        pre_approved_on=c.pre_approved_on,
        status=c.status.value,
        manager_reviewer=names.get(c.manager_reviewer_id),
        manager_reviewed_at=c.manager_reviewed_at,
        manager_note=c.manager_note,
        finance_reviewer=names.get(c.finance_reviewer_id),
        finance_reviewed_at=c.finance_reviewed_at,
        finance_note=c.finance_note,
        payout_mode=c.payout_mode.value if c.payout_mode else None,
        payroll_month=c.payroll_month,
        payroll_component_id=c.payroll_component_id,
        payroll_component_name=comp_name,
        payment_date=c.payment_date,
        bank_reference=c.bank_reference,
        paid_at=c.paid_at,
        receipts=[
            ReceiptOut(
                id=r.id,
                file_name=r.file_name,
                file_type=r.file_type,
                file_size=r.file_size,
                created_at=r.created_at,
            )
            for r in c.receipts
        ],
        can_edit=is_owner and editable_status,
        can_withdraw=is_owner and editable_status,
        can_manager_act=can_mgr,
        can_finance_act=can_fin,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def _validate_claim_fields(
    claim_type: ReimbursementType,
    expense_date: date,
    amount: Decimal,
    business_purpose: str,
    project_client: str,
    pre_approved_by: str | None,
    pre_approved_on: date | None,
) -> None:
    if expense_date > att.org_today():
        raise bad_request("invalid_date", "Expense date must be today or earlier.", {"expense_date": "Cannot be in the future."})
    if amount <= Decimal("0"):
        raise bad_request("invalid_amount", "Amount must be more than 0.", {"amount": "Must be greater than 0."})
    if not business_purpose.strip():
        raise bad_request("purpose_required", "Business purpose is required.", {"business_purpose": "Required."})
    if not project_client.strip():
        raise bad_request("project_required", "Project or client is required.", {"project_client": "Required."})
    if claim_type == ReimbursementType.other_pre_approved:
        if not (pre_approved_by and pre_approved_by.strip()) or pre_approved_on is None:
            raise bad_request(
                "pre_approval_required",
                "Who approved it beforehand and when are required for Other pre-approved expense.",
                {"pre_approved_by": "Required for other pre-approved expenses."},
            )


async def _read_receipts(emp: Employee, files: list[UploadFile]) -> list[tuple[str, str, str, int]]:
    limit = get_settings().max_upload_mb * 1024 * 1024
    saved: list[tuple[str, str, str, int]] = []
    for f in files:
        data = await f.read()
        if not data:
            raise bad_request("empty_file", "The receipt file is empty.", {"receipts": "Empty file."})
        if len(data) > limit:
            raise bad_request("file_too_large", "The receipt file is too large.", {"receipts": f"Max {get_settings().max_upload_mb} MB."})
        sniffed = emp_service._sniff(data)
        if sniffed is None:
            raise bad_request("unsupported_file", "Only PDF, JPG, or PNG receipts are allowed.", {"receipts": "Upload a PDF, JPG or PNG."})
        ctype, ext = sniffed
        clean_name = emp_service._safe_filename(f.filename)
        try:
            key = storage.save_employee_document(
                data,
                local_prefix=f"reimbursements/{emp.id}",
                extension=ext,
                folder=emp.employee_code,
                filename=f"{clean_name}{'' if clean_name.lower().endswith(ext) else ext}",
                content_type=ctype,
            )
        except storage.StorageUnavailable:
            raise emp_service.storage_unavailable(saving=True) from None
        saved.append((key, clean_name, ctype, len(data)))
    return saved


def _notify_next_manager_or_hr(db: Session, claim: ReimbursementClaim, actor: User) -> list[OutgoingEmail]:
    emp = claim.employee
    targets = approvals.deciders(db, emp, MANAGE_PERM)
    emails: list[OutgoingEmail] = []
    recipient_ids: list[uuid.UUID] = []
    label = TYPE_LABELS[claim.claim_type]
    for u in targets:
        addr = (u.employee.work_email or u.employee.personal_email) if u.employee else u.email
        if addr:
            emails.append(
                queue_email(
                    db,
                    to=addr,
                    template="reimbursement_submitted",
                    related_user_id=u.id,
                    context={
                        "full_name": u.employee.full_name if u.employee else u.email,
                        "employee_name": emp.full_name,
                        "employee_code": emp.employee_code,
                        "claim_type": label,
                        "expense_date": claim.expense_date.isoformat(),
                    },
                )
            )
        recipient_ids.append(u.id)
    if recipient_ids:
        notif.notify_many(
            db,
            recipient_ids,
            "reimbursement_submitted",
            "reimbursements",
            f"{emp.full_name} submitted a reimbursement claim ({label})",
            link="/team/approvals",
            entity=("reimbursement_claim", claim.id),
            actor_id=actor.id,
        )
    return emails


async def submit_claim(
    db: Session,
    actor: User,
    *,
    claim_type: ReimbursementType,
    expense_date: date,
    amount: Decimal,
    business_purpose: str,
    project_client: str,
    pre_approved_by: str | None,
    pre_approved_on: date | None,
    files: list[UploadFile],
    meta: RequestMeta,
) -> tuple[ClaimOut, list[OutgoingEmail]]:
    if not files:
        raise AppError(422, "receipt_required", "Attach at least one bill or receipt.")
    emp = actor.employee
    _validate_claim_fields(claim_type, expense_date, amount, business_purpose, project_client, pre_approved_by, pre_approved_on)
    receipts = await _read_receipts(emp, files)
    claim = ReimbursementClaim(
        employee_id=emp.id,
        claim_type=claim_type,
        expense_date=expense_date,
        amount=amount,
        business_purpose=business_purpose.strip(),
        project_client=project_client.strip(),
        pre_approved_by=pre_approved_by.strip() if pre_approved_by else None,
        pre_approved_on=pre_approved_on if claim_type == ReimbursementType.other_pre_approved else None,
        status=ReimbursementStatus.submitted,
    )
    db.add(claim)
    db.flush()
    for key, fname, ftype, fsize in receipts:
        db.add(ReimbursementReceipt(claim_id=claim.id, file_key=key, file_name=fname, file_type=ftype, file_size=fsize))
    db.flush()
    db.refresh(claim)
    emails = _notify_next_manager_or_hr(db, claim, actor)
    audit.record(
        db,
        "reimbursement.submitted",
        actor_id=actor.id,
        meta=meta,
        entity_type="reimbursement_claim",
        entity_id=claim.id,
        details={"employee_id": emp.employee_code, "claim_type": claim_type.value, "expense_date": expense_date.isoformat()},
    )
    db.commit()
    return _to_out(db, claim, actor), emails


async def update_claim(
    db: Session,
    actor: User,
    claim_id: uuid.UUID,
    *,
    claim_type: ReimbursementType,
    expense_date: date,
    amount: Decimal,
    business_purpose: str,
    project_client: str,
    pre_approved_by: str | None,
    pre_approved_on: date | None,
    files: list[UploadFile],
    meta: RequestMeta,
) -> tuple[ClaimOut, list[OutgoingEmail]]:
    claim = db.get(ReimbursementClaim, claim_id)
    if claim is None or claim.employee_id != actor.employee_id:
        raise not_found("Reimbursement claim not found.")
    if claim.status not in (ReimbursementStatus.submitted, ReimbursementStatus.returned):
        raise conflict("cannot_edit", "You can’t edit a claim after it has been acted on.")
    _validate_claim_fields(claim_type, expense_date, amount, business_purpose, project_client, pre_approved_by, pre_approved_on)
    if not claim.receipts and not files:
        raise AppError(422, "receipt_required", "Attach at least one bill or receipt.")
    if files:
        receipts = await _read_receipts(actor.employee, files)
        for key, fname, ftype, fsize in receipts:
            db.add(ReimbursementReceipt(claim_id=claim.id, file_key=key, file_name=fname, file_type=ftype, file_size=fsize))
    was_returned = claim.status == ReimbursementStatus.returned
    claim.claim_type = claim_type
    claim.expense_date = expense_date
    claim.amount = amount
    claim.business_purpose = business_purpose.strip()
    claim.project_client = project_client.strip()
    claim.pre_approved_by = pre_approved_by.strip() if pre_approved_by else None
    claim.pre_approved_on = pre_approved_on if claim_type == ReimbursementType.other_pre_approved else None
    claim.status = ReimbursementStatus.submitted
    db.flush()
    db.refresh(claim)
    emails = _notify_next_manager_or_hr(db, claim, actor) if was_returned else []
    audit.record(
        db,
        "reimbursement.updated",
        actor_id=actor.id,
        meta=meta,
        entity_type="reimbursement_claim",
        entity_id=claim.id,
        details={"employee_id": actor.employee.employee_code, "claim_type": claim_type.value},
    )
    db.commit()
    return _to_out(db, claim, actor), emails


def withdraw_claim(db: Session, actor: User, claim_id: uuid.UUID, meta: RequestMeta) -> ClaimOut:
    claim = db.get(ReimbursementClaim, claim_id)
    if claim is None or claim.employee_id != actor.employee_id:
        raise not_found("Reimbursement claim not found.")
    if claim.status not in (ReimbursementStatus.submitted, ReimbursementStatus.returned):
        raise conflict("cannot_withdraw", "You can’t withdraw a claim after someone has acted on it.")
    claim.status = ReimbursementStatus.withdrawn
    audit.record(
        db,
        "reimbursement.withdrawn",
        actor_id=actor.id,
        meta=meta,
        entity_type="reimbursement_claim",
        entity_id=claim.id,
        details={"employee_id": actor.employee.employee_code},
    )
    db.commit()
    return _to_out(db, claim, actor)


def my_claims(db: Session, actor: User) -> list[ClaimOut]:
    rows = db.scalars(
        select(ReimbursementClaim)
        .where(ReimbursementClaim.employee_id == actor.employee_id)
        .order_by(ReimbursementClaim.created_at.desc())
    ).all()
    return [_to_out(db, c, actor) for c in rows]


def can_view_claim(db: Session, viewer: User, claim: ReimbursementClaim) -> bool:
    if viewer.employee_id == claim.employee_id:
        return True
    perms = viewer.permission_codes
    if MANAGE_PERM in perms or "payroll.verify" in perms:
        return True
    if "team.read" in perms or "team.approve" in perms:
        if claim.employee.reporting_manager_id == viewer.employee_id:
            return True
    if approvals.is_hr_request_approver(db, viewer) and approvals.goes_to_named(db, claim.employee, MANAGE_PERM):
        return True
    return False


def download_receipt(db: Session, viewer: User, claim_id: uuid.UUID, receipt_id: uuid.UUID) -> tuple[bytes, str, str]:
    claim = db.get(ReimbursementClaim, claim_id)
    if claim is None or not can_view_claim(db, viewer, claim):
        raise not_found("Reimbursement claim not found.")
    rec = next((r for r in claim.receipts if r.id == receipt_id), None)
    if rec is None:
        raise not_found("Receipt not found.")
    try:
        data = storage.read(rec.file_key)
    except storage.StorageUnavailable:
        raise emp_service.storage_unavailable(saving=False) from None
    except FileNotFoundError:
        raise not_found("Receipt file not found.") from None
    return data, rec.file_type, rec.file_name


def team_claims(db: Session, viewer: User) -> list[ClaimOut]:
    rows = db.scalars(
        select(ReimbursementClaim)
        .join(Employee, Employee.id == ReimbursementClaim.employee_id)
        .where(Employee.reporting_manager_id == viewer.employee_id)
        .order_by(ReimbursementClaim.created_at.desc())
    ).all()
    return [_to_out(db, c, viewer) for c in rows]


def get_team_claim(db: Session, viewer: User, claim_id: uuid.UUID) -> ClaimOut:
    claim = db.get(ReimbursementClaim, claim_id)
    if claim is None or claim.employee.reporting_manager_id != viewer.employee_id:
        raise not_found("Reimbursement claim not found.")
    return _to_out(db, claim, viewer)


def manager_decide(
    db: Session,
    viewer: User,
    claim_id: uuid.UUID,
    decision: str,
    note: str | None,
    meta: RequestMeta,
) -> tuple[ClaimOut, list[OutgoingEmail]]:
    claim = db.get(ReimbursementClaim, claim_id)
    if claim is None:
        raise not_found("Reimbursement claim not found.")
    if viewer.employee_id == claim.employee_id:
        raise forbidden("self_change_not_allowed", "Nobody can approve their own claim.")
    perms = viewer.permission_codes
    is_hr = MANAGE_PERM in perms
    is_named = approvals.is_hr_request_approver(db, viewer) and approvals.goes_to_named(db, claim.employee, MANAGE_PERM)
    if not is_hr and not is_named and claim.employee.reporting_manager_id != viewer.employee_id:
        raise not_found("Reimbursement claim not found.")
    if not _can_manager_decide(db, viewer, claim.employee):
        raise forbidden("cannot_review", "You can’t review this claim.")
    if claim.status != ReimbursementStatus.submitted:
        raise conflict("already_reviewed", "This claim has already been reviewed.")
    if decision in ("return", "reject") and (not note or len(note.strip()) < 3):
        raise bad_request("note_required", "Add a short reason.", {"note": "Required."})

    claim.manager_reviewer_id = viewer.id
    claim.manager_reviewed_at = _now()
    claim.manager_note = note
    emp = claim.employee
    label = TYPE_LABELS[claim.claim_type]
    reviewer_name = viewer.employee.full_name if viewer.employee else viewer.email
    emails: list[OutgoingEmail] = []

    if decision == "approve":
        claim.status = ReimbursementStatus.manager_approved
        fin_users = notif.users_with_permission(db, "payroll.verify", exclude_employee_id=emp.id)
        rec_ids: list[uuid.UUID] = []
        for u in fin_users:
            addr = (u.employee.work_email or u.employee.personal_email) if u.employee else u.email
            if addr:
                emails.append(
                    queue_email(
                        db,
                        to=addr,
                        template="reimbursement_manager_approved",
                        related_user_id=u.id,
                        context={
                            "full_name": u.employee.full_name if u.employee else u.email,
                            "employee_name": emp.full_name,
                            "employee_code": emp.employee_code,
                            "by": reviewer_name,
                        },
                    )
                )
            rec_ids.append(u.id)
        if rec_ids:
            notif.notify_many(
                db,
                rec_ids,
                "reimbursement_manager_approved",
                "reimbursements",
                f"{emp.full_name}’s reimbursement claim is waiting for Finance verification",
                link="/finance/reimbursements",
                entity=("reimbursement_claim", claim.id),
                actor_id=viewer.id,
            )
        audit_action = "reimbursement.manager_approved"
    else:
        claim.status = ReimbursementStatus.returned if decision == "return" else ReimbursementStatus.rejected
        tmpl = "reimbursement_returned" if decision == "return" else "reimbursement_rejected"
        if emp.user is not None and emp.user.is_active:
            addr = emp.work_email or emp.personal_email
            if addr:
                emails.append(
                    queue_email(
                        db,
                        to=addr,
                        template=tmpl,
                        related_user_id=emp.user.id,
                        context={
                            "full_name": emp.full_name,
                            "by": reviewer_name,
                            "claim_type": label,
                            "expense_date": claim.expense_date.isoformat(),
                            "note": note,
                        },
                    )
                )
            notif.notify(
                db,
                emp.user.id,
                tmpl,
                "reimbursements",
                f"Your reimbursement claim ({label}) was {'returned' if decision == 'return' else 'rejected'}",
                link="/me/reimbursements",
                entity=("reimbursement_claim", claim.id),
                actor_id=viewer.id,
            )
        audit_action = f"reimbursement.{decision}ed"

    audit.record(
        db,
        audit_action,
        actor_id=viewer.id,
        meta=meta,
        entity_type="reimbursement_claim",
        entity_id=claim.id,
        details={"employee_id": emp.employee_code, "claim_type": claim.claim_type.value, "note": note},
    )
    db.commit()
    return _to_out(db, claim, viewer), emails


def finance_claims(db: Session, viewer: User) -> list[ClaimOut]:
    rows = db.scalars(
        select(ReimbursementClaim)
        .where(
            ReimbursementClaim.status.in_((
                ReimbursementStatus.manager_approved,
                ReimbursementStatus.verified,
                ReimbursementStatus.paid,
            ))
        )
        .order_by(ReimbursementClaim.created_at.desc())
    ).all()
    return [_to_out(db, c, viewer) for c in rows]


def finance_verify(
    db: Session,
    actor: User,
    claim_id: uuid.UUID,
    body: VerifyClaimIn,
    meta: RequestMeta,
) -> tuple[ClaimOut, list[OutgoingEmail]]:
    claim = db.get(ReimbursementClaim, claim_id)
    if claim is None:
        raise not_found("Reimbursement claim not found.")
    if actor.employee_id == claim.employee_id:
        raise forbidden("self_change_not_allowed", "Nobody can verify their own claim.")
    if claim.status != ReimbursementStatus.manager_approved:
        raise conflict("not_manager_approved", "Only a manager-approved claim can be verified.")

    emp = claim.employee
    label = TYPE_LABELS[claim.claim_type]
    actor_name = actor.employee.full_name if actor.employee else actor.email
    now = _now()
    claim.finance_reviewer_id = actor.id
    claim.finance_reviewed_at = now
    claim.finance_note = body.note

    if body.payout_mode == "payroll":
        if not body.payroll_month or not body.payroll_component_id:
            raise bad_request("payroll_fields_required", "Choose the payroll month and manual component.")
        try:
            month_date = date.fromisoformat(f"{body.payroll_month}-01")
        except ValueError:
            raise bad_request("invalid_month", "Use YYYY-MM for the payroll month.") from None
        locked = db.scalar(
            select(PayrollRun.id).where(PayrollRun.month == month_date, PayrollRun.status.in_(LOCKED_RUN_STATUSES)).limit(1)
        )
        if locked is not None:
            raise conflict("month_locked", f"Payroll for {month_date.strftime('%B %Y')} is already locked.")
        comp = db.get(SalaryComponent, body.payroll_component_id)
        if comp is None or not comp.is_active or comp.method != ComponentMethod.manual:
            raise bad_request("invalid_component", "Choose an active manual salary component.")
        claim.payout_mode = ReimbursementPayoutMode.payroll
        claim.payroll_month = month_date
        claim.payroll_component_id = comp.id
        claim.status = ReimbursementStatus.verified
        payout_info = f"through {month_date.strftime('%B %Y')} payroll ({comp.name})"
        tmpl = "reimbursement_verified"
        notif_text = f"Your reimbursement claim ({label}) was verified for {month_date.strftime('%B %Y')} payroll"
    else:
        if body.payment_date is None or not (body.bank_reference and body.bank_reference.strip()):
            raise bad_request("payment_fields_required", "Payment date and bank reference are required.")
        if body.payment_date > att.org_today():
            raise bad_request("invalid_date", "Payment date must be today or earlier.", {"payment_date": "Cannot be in the future."})
        claim.payout_mode = ReimbursementPayoutMode.separate
        claim.payment_date = body.payment_date
        claim.bank_reference = body.bank_reference.strip()
        claim.paid_at = now
        claim.paid_by_id = actor.id
        claim.status = ReimbursementStatus.paid
        payout_info = f"paid separately on {body.payment_date.isoformat()}"
        tmpl = "reimbursement_paid"
        notif_text = f"Your reimbursement claim ({label}) has been paid"

    emails: list[OutgoingEmail] = []
    if emp.user is not None and emp.user.is_active:
        addr = emp.work_email or emp.personal_email
        if addr:
            emails.append(
                queue_email(
                    db,
                    to=addr,
                    template=tmpl,
                    related_user_id=emp.user.id,
                    context={
                        "full_name": emp.full_name,
                        "by": actor_name,
                        "claim_type": label,
                        "expense_date": claim.expense_date.isoformat(),
                        "payout_info": payout_info,
                    },
                )
            )
        notif.notify(
            db,
            emp.user.id,
            tmpl,
            "reimbursements",
            notif_text,
            link="/me/reimbursements",
            entity=("reimbursement_claim", claim.id),
            actor_id=actor.id,
        )

    audit.record(
        db,
        "reimbursement.verified" if claim.status == ReimbursementStatus.verified else "reimbursement.paid",
        actor_id=actor.id,
        meta=meta,
        entity_type="reimbursement_claim",
        entity_id=claim.id,
        details={"employee_id": emp.employee_code, "payout_mode": body.payout_mode},
    )
    db.commit()
    return _to_out(db, claim, actor), emails


def finance_return_or_reject(
    db: Session,
    actor: User,
    claim_id: uuid.UUID,
    decision: str,
    note: str,
    meta: RequestMeta,
) -> tuple[ClaimOut, list[OutgoingEmail]]:
    claim = db.get(ReimbursementClaim, claim_id)
    if claim is None:
        raise not_found("Reimbursement claim not found.")
    if actor.employee_id == claim.employee_id:
        raise forbidden("self_change_not_allowed", "Nobody can review their own claim.")
    if claim.status != ReimbursementStatus.manager_approved:
        raise conflict("not_manager_approved", "Only a manager-approved claim can be returned or rejected by Finance.")

    claim.finance_reviewer_id = actor.id
    claim.finance_reviewed_at = _now()
    claim.finance_note = note
    claim.status = ReimbursementStatus.returned if decision == "return" else ReimbursementStatus.rejected
    emp = claim.employee
    label = TYPE_LABELS[claim.claim_type]
    actor_name = actor.employee.full_name if actor.employee else actor.email
    tmpl = "reimbursement_returned" if decision == "return" else "reimbursement_rejected"
    emails: list[OutgoingEmail] = []
    if emp.user is not None and emp.user.is_active:
        addr = emp.work_email or emp.personal_email
        if addr:
            emails.append(
                queue_email(
                    db,
                    to=addr,
                    template=tmpl,
                    related_user_id=emp.user.id,
                    context={
                        "full_name": emp.full_name,
                        "by": actor_name,
                        "claim_type": label,
                        "expense_date": claim.expense_date.isoformat(),
                        "note": note,
                    },
                )
            )
        notif.notify(
            db,
            emp.user.id,
            tmpl,
            "reimbursements",
            f"Your reimbursement claim ({label}) was {'returned by Finance' if decision == 'return' else 'rejected by Finance'}",
            link="/me/reimbursements",
            entity=("reimbursement_claim", claim.id),
            actor_id=actor.id,
        )
    audit.record(
        db,
        f"reimbursement.finance_{decision}ed",
        actor_id=actor.id,
        meta=meta,
        entity_type="reimbursement_claim",
        entity_id=claim.id,
        details={"employee_id": emp.employee_code, "note": note},
    )
    db.commit()
    return _to_out(db, claim, actor), emails


def hr_all_claims(db: Session, viewer: User) -> list[ClaimOut]:
    rows = db.scalars(select(ReimbursementClaim).order_by(ReimbursementClaim.created_at.desc())).all()
    return [_to_out(db, c, viewer) for c in rows]


def hr_export_csv(db: Session) -> str:
    rows = db.scalars(select(ReimbursementClaim).order_by(ReimbursementClaim.created_at.desc())).all()
    out = io.StringIO()
    w = csv_safe.writer(out)
    w.writerow([
        "Employee ID", "Name", "Type", "Expense date", "Amount", "Status",
        "Business purpose", "Project / Client", "Payout mode", "Payroll month", "Payment date", "Bank reference",
    ])
    for c in rows:
        w.writerow([
            c.employee.employee_code,
            c.employee.full_name,
            TYPE_LABELS[c.claim_type],
            c.expense_date.isoformat(),
            str(c.amount),
            c.status.value,
            c.business_purpose,
            c.project_client,
            c.payout_mode.value if c.payout_mode else "",
            c.payroll_month.strftime("%Y-%m") if c.payroll_month else "",
            c.payment_date.isoformat() if c.payment_date else "",
            c.bank_reference or "",
        ])
    return out.getvalue()
