import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import require
from app.models import User
from app.schemas.offboarding import AbscondingFlagOut, AbscondingReportIn, ExitListItem
from app.schemas.team import (
    AddTeamMemberIn,
    TeamApprovalsOut,
    TeamCandidateOut,
    TeamMemberOut,
    TeamSummaryOut,
)
from app.services import offboarding as off_svc
from app.services import team as svc
from app.services.audit import RequestMeta

router = APIRouter(prefix="/team", tags=["team"])

team_read_dep = require("team.read")
team_approve_dep = require("team.approve")
team_manage_dep = require("team.manage")


@router.get("/summary", response_model=TeamSummaryOut)
def get_summary(user: User = Depends(team_read_dep), db: Session = Depends(get_db)):
    """Manager summary stats for Home and Team Overview."""
    return svc.get_summary(db, user)


@router.get("/members", response_model=list[TeamMemberOut])
def list_members(user: User = Depends(team_read_dep), db: Session = Depends(get_db)):
    """Direct reports work details only. Private personal & financial details are stripped."""
    return svc.list_members(db, user)


@router.get("/candidates", response_model=list[TeamCandidateOut])
def list_candidates(user: User = Depends(team_manage_dep), db: Session = Depends(get_db)):
    """Active employees who can be added to the manager's team."""
    return svc.list_candidates(db, user)


@router.post("/members", response_model=TeamMemberOut, status_code=status.HTTP_201_CREATED)
def add_member(body: AddTeamMemberIn, request: Request, user: User = Depends(team_manage_dep), db: Session = Depends(get_db)):
    """Add an employee to manager's team."""
    return svc.add_member(db, user, body.employee_id, RequestMeta.from_request(request))


@router.delete("/members/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(employee_id: uuid.UUID, request: Request, user: User = Depends(team_manage_dep), db: Session = Depends(get_db)):
    """Remove an employee from manager's team."""
    svc.remove_member(db, user, employee_id, RequestMeta.from_request(request))


@router.get("/approvals", response_model=TeamApprovalsOut)
def get_team_approvals(user: User = Depends(team_approve_dep), db: Session = Depends(get_db)):
    """All pending leave, timesheets, and attendance requests from direct reports."""
    return svc.get_team_approvals(db, user)


@router.get("/exits", response_model=list[ExitListItem])
def list_team_exits(user: User = Depends(team_read_dep), db: Session = Depends(get_db)):
    """Exits and resignations of direct reports (no personal data or reason text)."""
    return off_svc.list_team_exits(db, user)


@router.get("/absconding", response_model=list[AbscondingFlagOut])
def list_team_absconding(user: User = Depends(team_read_dep), db: Session = Depends(get_db)):
    """Direct reports flagged with 7+ consecutive absent working days."""
    return off_svc.absconding_flags(db, manager_employee_id=user.employee_id)


@router.post("/absconding/{employee_id}/report", status_code=status.HTTP_204_NO_CONTENT)
def report_team_absconding(employee_id: uuid.UUID, body: AbscondingReportIn, request: Request,
                           user: User = Depends(team_read_dep), db: Session = Depends(get_db)):
    """Manager reports a flagged direct report to HR for absconding."""
    off_svc.report_absconding(db, user, employee_id, body.note, RequestMeta.from_request(request))
