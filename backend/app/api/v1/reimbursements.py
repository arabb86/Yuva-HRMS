"""Reimbursements API routes."""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import current_user, require
from app.models import User
from app.models.reimbursement import ReimbursementType
from app.schemas.reimbursement import ClaimOut
from app.services import reimbursements as svc
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["reimbursements"])
me_dep = require("me.reimbursements")


@router.get("/me/reimbursements", response_model=list[ClaimOut])
def my_claims(user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.my_claims(db, user)


@router.post("/me/reimbursements", response_model=ClaimOut, status_code=201)
async def submit_claim(
    request: Request,
    background: BackgroundTasks,
    claim_type: ReimbursementType = Form(...),
    expense_date: date = Form(...),
    amount: Decimal = Form(...),
    business_purpose: str = Form(...),
    project_client: str = Form(...),
    pre_approved_by: str | None = Form(default=None),
    pre_approved_on: date | None = Form(default=None),
    receipts: list[UploadFile] = File(...),
    user: User = Depends(me_dep),
    db: Session = Depends(get_db),
):
    out, emails = await svc.submit_claim(
        db,
        user,
        claim_type=claim_type,
        expense_date=expense_date,
        amount=amount,
        business_purpose=business_purpose,
        project_client=project_client,
        pre_approved_by=pre_approved_by,
        pre_approved_on=pre_approved_on,
        files=receipts,
        meta=RequestMeta.from_request(request),
    )
    for e in emails:
        background.add_task(deliver, e)
    return out


@router.put("/me/reimbursements/{claim_id}", response_model=ClaimOut)
async def update_claim(
    claim_id: uuid.UUID,
    request: Request,
    background: BackgroundTasks,
    claim_type: ReimbursementType = Form(...),
    expense_date: date = Form(...),
    amount: Decimal = Form(...),
    business_purpose: str = Form(...),
    project_client: str = Form(...),
    pre_approved_by: str | None = Form(default=None),
    pre_approved_on: date | None = Form(default=None),
    receipts: list[UploadFile] = File(default=[]),
    user: User = Depends(me_dep),
    db: Session = Depends(get_db),
):
    out, emails = await svc.update_claim(
        db,
        user,
        claim_id,
        claim_type=claim_type,
        expense_date=expense_date,
        amount=amount,
        business_purpose=business_purpose,
        project_client=project_client,
        pre_approved_by=pre_approved_by,
        pre_approved_on=pre_approved_on,
        files=receipts,
        meta=RequestMeta.from_request(request),
    )
    for e in emails:
        background.add_task(deliver, e)
    return out


@router.post("/me/reimbursements/{claim_id}/withdraw", response_model=ClaimOut)
def withdraw_claim(claim_id: uuid.UUID, request: Request, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.withdraw_claim(db, user, claim_id, RequestMeta.from_request(request))


@router.get("/reimbursements/{claim_id}/receipts/{receipt_id}")
def download_receipt(claim_id: uuid.UUID, receipt_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    data, ctype, fname = svc.download_receipt(db, user, claim_id, receipt_id)
    return Response(
        content=data,
        media_type=ctype,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
