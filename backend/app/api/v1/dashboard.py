from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require
from app.models import User
from app.schemas.dashboard import HrDashboard, UnsentTimesheets
from app.services import dashboard as svc

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/hr", response_model=HrDashboard)
def hr_dashboard(user: User = Depends(require("dashboard.hr")), db: Session = Depends(get_db)):
    return svc.hr(db, user)


@router.get("/me/timesheets-unsent", response_model=UnsentTimesheets)
def unsent(user: User = Depends(require("me.timesheets")), db: Session = Depends(get_db)):
    return svc.unsent_timesheets(db, user.employee)
