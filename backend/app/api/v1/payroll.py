import uuid
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require, require_any
from app.core.errors import bad_request, not_found
from app.models import Employee, User
from app.schemas.payroll import (
    AdjustmentOut,
    ComponentIn,
    ComponentOut,
    ComponentPatch,
    LineIn,
    NotPaidIn,
    OrderIn,
    PayrollSettings,
    PayRunIn,
    PayslipOut,
    PayslipSummary,
    PreviewIn,
    PreviewOut,
    ReasonIn,
    RemoveAutoUnpaidIn,
    ReopenDecisionIn,
    ReturnRunIn,
    RunDetail,
    RunSummary,
    SalaryDetail,
    SalaryIn,
    SalaryRow,
    SettleByHandIn,
)
from app.services import audit, payslip_pdf
from app.services import payroll as svc
from app.services import settings as settings_service
from app.services.audit import RequestMeta
from app.services.email import deliver

router = APIRouter(tags=["payroll"])
read_dep = require("payroll.read")
manage_dep = require("payroll.manage")
verify_dep = require("payroll.verify")
approve_dep = require("payroll.approve")
return_dep = require_any("payroll.verify", "payroll.approve")
bank_dep = require_any("payroll.manage", "payroll.verify")
me_dep = require("me.payslips")


def _month(value: str) -> date:
    try:
        return date.fromisoformat(f"{value}-01")
    except ValueError:
        raise bad_request("invalid_month", "Use a month like 2026-11.") from None


def _employee(db: Session, employee_id: uuid.UUID) -> Employee:
    emp = db.get(Employee, employee_id)
    if emp is None:
        raise not_found("Employee not found.")
    return emp


def _pdf(p: PayslipOut) -> Response:
    name = f"payslip-{p.employee.get('employee_id')}-{p.month.strftime('%Y-%m')}.pdf"
    return Response(content=payslip_pdf.render(p), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------------------------------------------------------------- payslips (the employee)

@router.get("/me/payslips", response_model=list[PayslipSummary])
def my_payslips(user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.my_payslips(db, user)


@router.get("/me/payslips/{month}", response_model=PayslipOut)
def my_payslip(month: str, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return svc.payslip(db, user.employee_id, _month(month))


@router.get("/me/payslips/{month}/pdf")
def my_payslip_pdf(month: str, user: User = Depends(me_dep), db: Session = Depends(get_db)):
    return _pdf(svc.payslip(db, user.employee_id, _month(month)))


# ---------------------------------------------------------------- components

@router.get("/payroll/components", response_model=list[ComponentOut])
def components(_: User = Depends(read_dep), db: Session = Depends(get_db)):
    return svc.list_components(db)


@router.post("/payroll/components", response_model=ComponentOut, status_code=status.HTTP_201_CREATED)
def add_component(body: ComponentIn, request: Request, user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    return svc.create_component(db, body, user, RequestMeta.from_request(request))


@router.post("/payroll/components/template", response_model=list[ComponentOut], status_code=status.HTTP_201_CREATED)
def template(request: Request, user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    return svc.apply_template(db, user, RequestMeta.from_request(request))


@router.put("/payroll/components/order", response_model=list[ComponentOut])
def reorder(body: OrderIn, _: User = Depends(manage_dep), db: Session = Depends(get_db)):
    return svc.reorder_components(db, body.ids)


@router.put("/payroll/components/{comp_id}", response_model=ComponentOut)
def edit_component(comp_id: uuid.UUID, body: ComponentPatch, request: Request, user: User = Depends(manage_dep),
                   db: Session = Depends(get_db)):
    return svc.update_component(db, comp_id, body, user, RequestMeta.from_request(request))


@router.post("/payroll/preview", response_model=PreviewOut)
def preview(body: PreviewIn, _: User = Depends(read_dep), db: Session = Depends(get_db)):
    return svc.preview(db, body.annual_ctc, body.overrides)


@router.get("/payroll/settings", response_model=PayrollSettings)
def get_settings_(_: User = Depends(read_dep), db: Session = Depends(get_db)):
    return settings_service.get(db, "payroll")


@router.put("/payroll/settings", response_model=PayrollSettings)
def put_settings(body: PayrollSettings, request: Request, user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    return settings_service.put(db, "payroll", body.model_dump(), user, RequestMeta.from_request(request))


# ---------------------------------------------------------------- salaries

@router.get("/payroll/salaries", response_model=list[SalaryRow])
def salaries(_: User = Depends(read_dep), db: Session = Depends(get_db)):
    return svc.list_salaries(db)


@router.get("/payroll/salaries/{employee_id}", response_model=SalaryDetail)
def salary(employee_id: uuid.UUID, request: Request, user: User = Depends(read_dep), db: Session = Depends(get_db)):
    emp = _employee(db, employee_id)
    audit.record(db, "payroll.salary.viewed", actor_id=user.id, meta=RequestMeta.from_request(request), entity_type="employee",
                 entity_id=emp.id, details={"employee_id": emp.employee_code})
    db.commit()
    return svc.salary_detail(db, user, emp)


@router.post("/payroll/salaries/{employee_id}", response_model=SalaryDetail, status_code=status.HTTP_201_CREATED)
def add_salary(employee_id: uuid.UUID, body: SalaryIn, request: Request, background: BackgroundTasks,
               user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    emp = _employee(db, employee_id)
    for e in svc.add_salary(db, user, emp, body, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.salary_detail(db, user, emp)


@router.post("/payroll/salaries/{employee_id}/{salary_id}/approve", response_model=SalaryDetail)
def approve_salary(employee_id: uuid.UUID, salary_id: uuid.UUID, request: Request, background: BackgroundTasks,
                   user: User = Depends(approve_dep), db: Session = Depends(get_db)):
    emp = _employee(db, employee_id)
    for e in svc.review_salary(db, user, emp, salary_id, True, None, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.salary_detail(db, user, emp)


@router.post("/payroll/salaries/{employee_id}/{salary_id}/return", response_model=SalaryDetail)
def return_salary(employee_id: uuid.UUID, salary_id: uuid.UUID, body: ReturnRunIn, request: Request,
                  background: BackgroundTasks, user: User = Depends(approve_dep), db: Session = Depends(get_db)):
    emp = _employee(db, employee_id)
    for e in svc.review_salary(db, user, emp, salary_id, False, body.note, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.salary_detail(db, user, emp)


@router.put("/payroll/salaries/{employee_id}/not-paid", response_model=SalaryDetail)
def set_not_paid(employee_id: uuid.UUID, body: NotPaidIn, request: Request, user: User = Depends(manage_dep),
                 db: Session = Depends(get_db)):
    emp = _employee(db, employee_id)
    svc.set_not_paid_through_payroll(db, user, emp, body.not_paid_through_payroll, RequestMeta.from_request(request))
    return svc.salary_detail(db, user, emp)


@router.delete("/payroll/salaries/{employee_id}/{salary_id}", response_model=SalaryDetail)
def delete_salary(employee_id: uuid.UUID, salary_id: uuid.UUID, request: Request, user: User = Depends(manage_dep),
                  db: Session = Depends(get_db)):
    emp = _employee(db, employee_id)
    svc.delete_salary(db, user, emp, salary_id, RequestMeta.from_request(request))
    return svc.salary_detail(db, user, emp)


# ---------------------------------------------------------------- runs

@router.get("/payroll/runs", response_model=list[RunSummary])
def runs(_: User = Depends(read_dep), db: Session = Depends(get_db)):
    return svc.list_runs(db)


@router.post("/payroll/runs/{month}", response_model=RunDetail, status_code=status.HTTP_201_CREATED)
def start_run(month: str, request: Request, user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    run = svc.start_run(db, user, _month(month), RequestMeta.from_request(request))
    return svc.run_detail(db, user, run)


@router.get("/payroll/runs/{month}", response_model=RunDetail)
def run(month: str, user: User = Depends(read_dep), db: Session = Depends(get_db)):
    return svc.run_detail(db, user, svc.get_run(db, _month(month)))


@router.delete("/payroll/runs/{month}", status_code=status.HTTP_204_NO_CONTENT)
def delete_run(month: str, request: Request, user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    svc.delete_run(db, user, svc.get_run(db, _month(month)), RequestMeta.from_request(request))


@router.post("/payroll/runs/{month}/recalculate", response_model=RunDetail)
def recalculate(month: str, request: Request, user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    svc.recalculate(db, user, r, RequestMeta.from_request(request))
    return svc.run_detail(db, user, r)


@router.put("/payroll/runs/{month}/lines/{line_id}", response_model=RunDetail)
def update_line(month: str, line_id: uuid.UUID, body: LineIn, request: Request, user: User = Depends(manage_dep),
                db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    svc.update_line(db, user, r, line_id, body, RequestMeta.from_request(request))
    return svc.run_detail(db, user, r)


@router.post("/payroll/runs/{month}/lines/{line_id}/remove-auto-unpaid", response_model=RunDetail)
def remove_auto_unpaid(month: str, line_id: uuid.UUID, body: RemoveAutoUnpaidIn, request: Request,
                       user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    svc.remove_auto_unpaid(db, user, r, line_id, body.days, body.reason, RequestMeta.from_request(request))
    return svc.run_detail(db, user, r)


@router.post("/payroll/runs/{month}/submit", response_model=RunDetail)
def submit(month: str, request: Request, background: BackgroundTasks, user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    for e in svc.submit(db, user, r, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.run_detail(db, user, r)


@router.post("/payroll/runs/{month}/verify", response_model=RunDetail)
def verify(month: str, request: Request, background: BackgroundTasks, user: User = Depends(verify_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    for e in svc.verify(db, user, r, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.run_detail(db, user, r)


@router.post("/payroll/runs/{month}/approve", response_model=RunDetail)
def approve(month: str, request: Request, background: BackgroundTasks, user: User = Depends(approve_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    for e in svc.approve(db, user, r, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.run_detail(db, user, r)


@router.post("/payroll/runs/{month}/pay", response_model=RunDetail)
def record_payment(month: str, body: PayRunIn, request: Request, background: BackgroundTasks,
                   user: User = Depends(verify_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    for e in svc.record_payment(db, user, r, body.transfer_date, body.bank_reference, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.run_detail(db, user, r)


@router.post("/payroll/runs/{month}/return", response_model=RunDetail)
def return_run(month: str, body: ReturnRunIn, request: Request, background: BackgroundTasks,
               user: User = Depends(return_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    for e in svc.return_run(db, user, r, body.note, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.run_detail(db, user, r)


@router.post("/payroll/runs/{month}/reopen-request", response_model=RunDetail)
def ask_reopen(month: str, body: ReasonIn, request: Request, background: BackgroundTasks,
               user: User = Depends(manage_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    for e in svc.ask_reopen(db, user, r, body.reason, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.run_detail(db, user, r)


@router.post("/payroll/runs/{month}/reopen-approve", response_model=RunDetail)
def approve_reopen(month: str, body: ReopenDecisionIn, request: Request, background: BackgroundTasks,
                   user: User = Depends(return_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    for e in svc.decide_reopen(db, user, r, True, body.note, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.run_detail(db, user, r)


@router.post("/payroll/runs/{month}/reopen-refuse", response_model=RunDetail)
def refuse_reopen(month: str, body: ReturnRunIn, request: Request, background: BackgroundTasks,
                  user: User = Depends(return_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    for e in svc.decide_reopen(db, user, r, False, body.note, RequestMeta.from_request(request)):
        background.add_task(deliver, e)
    return svc.run_detail(db, user, r)


@router.get("/payroll/runs/{month}/register.csv")
def register_csv(month: str, _: User = Depends(read_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    return Response(content=svc.register_csv(r), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="payroll-{month}.csv"'})


@router.get("/payroll/runs/{month}/bank.csv")
def bank_csv(month: str, request: Request, user: User = Depends(bank_dep), db: Session = Depends(get_db)):
    r = svc.get_run(db, _month(month))
    return Response(content=svc.bank_csv(db, user, r, RequestMeta.from_request(request)), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="bank-transfer-{month}.csv"'})


@router.get("/payroll/payslips/{employee_id}/{month}/pdf")
def employee_payslip_pdf(employee_id: uuid.UUID, month: str, _: User = Depends(read_dep), db: Session = Depends(get_db)):
    return _pdf(svc.payslip(db, employee_id, _month(month)))


@router.get("/payroll/adjustments/settle-by-hand", response_model=list[AdjustmentOut])
def settle_by_hand_list(_: User = Depends(read_dep), db: Session = Depends(get_db)):
    return svc.list_manual_settlement_adjustments(db)


@router.post("/payroll/adjustments/{adj_id}/settle-by-hand", response_model=AdjustmentOut)
def settle_by_hand(adj_id: uuid.UUID, body: SettleByHandIn, request: Request, user: User = Depends(manage_dep),
                   db: Session = Depends(get_db)):
    return svc.settle_adjustment_by_hand(db, user, adj_id, body.note, RequestMeta.from_request(request))
