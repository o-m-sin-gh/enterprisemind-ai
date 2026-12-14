"""HR self-service: profile, leave balances, leave requests.

Rules come from the corpus document "Leave Policy v3.0" (DOC-HR-002); the section numbers in
comments refer to it. Every method takes the *acting* employee id, which the caller injects
from the authenticated identity (Phase 8) or the demo header; the model never chooses it.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.db.enterprise_models import (
    LEAVE_TYPES,
    Employee,
    LeaveBalance,
    LeaveRequest,
)
from enterprisemind.db.session import session_scope
from enterprisemind.enterprise.errors import ServiceError
from enterprisemind.enterprise.workdays import add_working_days, working_days

CASUAL_MAX_CONSECUTIVE = 3  # §3
ANNUAL_NOTICE_THRESHOLD_DAYS = 3  # §6.2: more than 3 days needs 7 calendar days' notice
ANNUAL_NOTICE_CALENDAR_DAYS = 7
SICK_RETRO_WORKING_DAYS = 2  # §6.6
PROBATION_MONTHS = 3  # §2.3
HRBP_THRESHOLD_DAYS = 15  # §6.5
SICK_CERT_THRESHOLD_DAYS = 2  # §4
MAX_REQUEST_DAYS = 30  # agent limit: longer absences go through HR directly
MAX_DAYS_AHEAD = 365


def _months_between(a: date, b: date) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month) - (b.day < a.day)


class HRService:
    def __init__(self, session_factory: sessionmaker[Session], today: date | None = None):
        self.sf = session_factory
        self._today = today

    @property
    def today(self) -> date:
        return self._today or date.today()

    # ------------------------------------------------------------------ helpers
    def _employee(self, s: Session, emp_id: str) -> Employee:
        emp = s.get(Employee, emp_id)
        if emp is None:
            raise ServiceError("unknown_employee", "Your employee record was not found.")
        return emp

    @staticmethod
    def _request_dict(r: LeaveRequest) -> dict:
        return {
            "request_id": r.id,
            "leave_type": r.leave_type,
            "start_date": r.start_date.isoformat(),
            "end_date": r.end_date.isoformat(),
            "working_days": r.working_days,
            "status": r.status,
            "reason": r.reason,
        }

    # ------------------------------------------------------------------ reads
    def other_employees_mentioned(self, emp_id: str, text: str) -> list[str]:
        """Names of *other* employees written in ``text`` (full name, case-insensitive).
        Returns names only, never their data; used to block acting on someone else."""
        low = f" {text.lower()} "
        with session_scope(self.sf) as s:
            rows = s.execute(select(Employee.id, Employee.name)).all()
        return sorted(name for eid, name in rows if eid != emp_id and f" {name.lower()}" in low)

    def get_profile(self, emp_id: str) -> dict:
        with session_scope(self.sf) as s:
            e = self._employee(s, emp_id)
            mgr = s.get(Employee, e.manager_id) if e.manager_id else None
            return {
                "employee_id": e.id,
                "name": e.name,
                "department": e.department,
                "title": e.title,
                "manager": mgr.name if mgr else None,
                "join_date": e.join_date.isoformat(),
                "employment_type": e.employment_type,
                "location": e.location,
            }

    def get_leave_balance(self, emp_id: str, leave_type: str | None = None,
                          year: int | None = None) -> dict:  # fmt: skip
        year = year or self.today.year
        if leave_type is not None and leave_type not in LEAVE_TYPES:
            raise ServiceError(
                "unsupported_leave_type",
                f"Balances are tracked for {', '.join(LEAVE_TYPES)} leave only.",
            )
        with session_scope(self.sf) as s:
            self._employee(s, emp_id)
            q = select(LeaveBalance).where(
                LeaveBalance.employee_id == emp_id, LeaveBalance.year == year
            )
            if leave_type:
                q = q.where(LeaveBalance.leave_type == leave_type)
            rows = s.scalars(q.order_by(LeaveBalance.leave_type)).all()
            if not rows:
                raise ServiceError("no_balance", f"No leave balance is recorded for {year}.")
            return {
                "year": year,
                "balances": [
                    {
                        "leave_type": b.leave_type,
                        "entitled": b.entitled,
                        "used": b.used,
                        "pending_approval": b.pending,
                        "available": b.entitled - b.used - b.pending,
                    }
                    for b in rows
                ],
            }

    def list_leave_requests(self, emp_id: str, status: str | None = None) -> dict:
        with session_scope(self.sf) as s:
            self._employee(s, emp_id)
            q = select(LeaveRequest).where(LeaveRequest.employee_id == emp_id)
            if status:
                q = q.where(LeaveRequest.status == status)
            rows = s.scalars(q.order_by(LeaveRequest.start_date.desc()).limit(20)).all()
            return {"requests": [self._request_dict(r) for r in rows]}

    # ------------------------------------------------------------------ writes
    def apply_leave(self, emp_id: str, leave_type: str, start_date: date, end_date: date,
                    reason: str = "", created_by: str = "agent") -> dict:  # fmt: skip
        """Create a *pending* leave request (the manager still approves it, §6.3)."""
        today = self.today
        if leave_type not in LEAVE_TYPES:
            raise ServiceError(
                "unsupported_leave_type",
                "I can only file annual, casual or sick leave. Parental, bereavement and "
                "unpaid leave must be requested in OrbitHR or with HR.",
            )
        if end_date < start_date:
            raise ServiceError("invalid_dates", "The end date is before the start date.")
        if start_date > today + timedelta(days=MAX_DAYS_AHEAD):
            raise ServiceError("invalid_dates", "Leave can be requested up to one year ahead.")
        if leave_type == "sick":
            earliest = add_working_days(today, -SICK_RETRO_WORKING_DAYS)
            if start_date < earliest:
                raise ServiceError(
                    "too_late",
                    "Sick leave can be applied retrospectively only within 2 working days "
                    "of returning to work (Leave Policy §6.6).",
                )
        elif start_date < today:
            raise ServiceError("past_date", "Annual and casual leave cannot start in the past.")
        if start_date.year != end_date.year:
            raise ServiceError(
                "spans_years", "Please split leave that crosses 31 December into two requests."
            )
        days = working_days(start_date, end_date)
        if days == 0:
            raise ServiceError(
                "no_working_days", "Those dates are weekends or public holidays only."
            )
        if days > MAX_REQUEST_DAYS:
            raise ServiceError(
                "too_long", "Requests over 30 working days must be raised with HR directly."
            )
        if leave_type == "casual" and days > CASUAL_MAX_CONSECUTIVE:
            raise ServiceError(
                "casual_limit",
                "Casual leave is limited to 3 consecutive days (Leave Policy §3). "
                "Consider annual leave instead.",
            )
        if (
            leave_type == "annual"
            and days > ANNUAL_NOTICE_THRESHOLD_DAYS
            and (start_date - today).days < ANNUAL_NOTICE_CALENDAR_DAYS
        ):
            raise ServiceError(
                "notice_period",
                "Annual leave of more than 3 days must be requested at least 7 calendar days "
                "in advance (Leave Policy §6.2).",
            )
        with session_scope(self.sf) as s:
            emp = self._employee(s, emp_id)
            if emp.employment_type != "permanent":
                raise ServiceError(
                    "not_eligible",
                    "Contract staff and interns follow the leave terms in their agreements; "
                    "please contact HR (Leave Policy §1).",
                )
            if (
                leave_type == "annual"
                and _months_between(emp.join_date, start_date) < PROBATION_MONTHS
            ):
                raise ServiceError(
                    "probation",
                    "Annual leave can be used only after 3 months of service (Leave Policy §2.3).",
                )
            overlap = s.scalars(
                select(LeaveRequest).where(
                    LeaveRequest.employee_id == emp_id,
                    LeaveRequest.status.in_(("pending", "approved")),
                    LeaveRequest.start_date <= end_date,
                    LeaveRequest.end_date >= start_date,
                )
            ).first()
            if overlap is not None:
                if (overlap.leave_type, overlap.start_date, overlap.end_date) == (
                    leave_type, start_date, end_date,
                ):  # fmt: skip
                    # Idempotent: a retried identical request returns the existing one.
                    return {**self._request_dict(overlap), "duplicate": True}
                raise ServiceError(
                    "overlap",
                    f"You already have {overlap.leave_type} leave {overlap.status} from "
                    f"{overlap.start_date} to {overlap.end_date} ({overlap.id}).",
                )
            bal = s.scalars(
                select(LeaveBalance).where(
                    LeaveBalance.employee_id == emp_id,
                    LeaveBalance.year == start_date.year,
                    LeaveBalance.leave_type == leave_type,
                )
            ).first()
            available = (bal.entitled - bal.used - bal.pending) if bal else 0
            if bal is None or available < days:
                raise ServiceError(
                    "insufficient_balance",
                    f"This needs {days} working days of {leave_type} leave but only "
                    f"{available:g} are available.",
                )
            n = s.scalar(select(func.count()).select_from(LeaveRequest)) or 0
            req = LeaveRequest(
                id=f"LR-{1001 + n}",
                employee_id=emp_id,
                leave_type=leave_type,
                start_date=start_date,
                end_date=end_date,
                working_days=days,
                reason=reason[:300],
                status="pending",
                approver_id=emp.manager_id,
                created_by=created_by,
            )
            bal.pending += days
            s.add(req)
            mgr = s.get(Employee, emp.manager_id) if emp.manager_id else None
            notes = [f"Sent to {mgr.name if mgr else 'HR'} for approval (Leave Policy §6.3)."]
            if days > HRBP_THRESHOLD_DAYS:
                notes.append("Over 15 days: the HR Business Partner must also approve (§6.5).")
            if leave_type == "sick" and days > SICK_CERT_THRESHOLD_DAYS:
                notes.append("Upload a medical certificate in OrbitHR (Leave Policy §4).")
            s.flush()
            return {
                **self._request_dict(req),
                "remaining_after_approval": available - days,
                "notes": notes,
            }

    def cancel_leave_request(self, emp_id: str, request_id: str) -> dict:
        with session_scope(self.sf) as s:
            r = s.get(LeaveRequest, request_id)
            if r is None or r.employee_id != emp_id:  # same answer: don't leak existence
                raise ServiceError("not_found", f"No leave request {request_id} found for you.")
            if r.status not in ("pending", "approved"):
                raise ServiceError("not_cancellable", f"{request_id} is already {r.status}.")
            if r.start_date <= self.today:
                raise ServiceError(
                    "already_started", "Leave that has started can only be changed by HR."
                )
            bal = s.scalars(
                select(LeaveBalance).where(
                    LeaveBalance.employee_id == emp_id,
                    LeaveBalance.year == r.start_date.year,
                    LeaveBalance.leave_type == r.leave_type,
                )
            ).first()
            if bal is not None:
                if r.status == "pending":
                    bal.pending = max(0.0, bal.pending - r.working_days)
                else:
                    bal.used = max(0.0, bal.used - r.working_days)
            r.status = "cancelled"
            return self._request_dict(r)

    # ------------------------------------------------------------- reviewers (Phase 8)
    def team_requests(self, reviewer_id: str, review_all: bool = False,
                      status: str | None = "pending") -> dict:  # fmt: skip
        """Leave requests the reviewer may decide: their direct reports' (managers) or
        everyone's except their own (HR managers)."""
        with session_scope(self.sf) as s:
            q = select(LeaveRequest, Employee).join(
                Employee, Employee.id == LeaveRequest.employee_id
            )
            q = q.where(LeaveRequest.employee_id != reviewer_id)
            if not review_all:
                q = q.where(Employee.manager_id == reviewer_id)
            if status:
                q = q.where(LeaveRequest.status == status)
            rows = s.execute(q.order_by(LeaveRequest.start_date).limit(100)).all()
            return {"requests": [{**self._request_dict(r), "employee_id": e.id,
                                  "employee_name": e.name} for r, e in rows]}  # fmt: skip

    def decide_leave(self, reviewer_id: str, request_id: str, approve: bool,
                     review_all: bool = False) -> dict:  # fmt: skip
        """Approve or reject a pending request (Leave Policy §6.3: the manager approves).
        Nobody decides their own request; a manager only their direct reports'."""
        with session_scope(self.sf) as s:
            r = s.get(LeaveRequest, request_id)
            owner = s.get(Employee, r.employee_id) if r is not None else None
            allowed = (
                r is not None
                and r.employee_id != reviewer_id
                and (review_all or owner.manager_id == reviewer_id)
            )
            if not allowed:  # same answer: don't reveal other teams' requests
                raise ServiceError("not_found", f"No leave request {request_id} to review.")
            if r.status != "pending":
                raise ServiceError("not_pending", f"{request_id} is already {r.status}.")
            bal = s.scalars(
                select(LeaveBalance).where(
                    LeaveBalance.employee_id == r.employee_id,
                    LeaveBalance.year == r.start_date.year,
                    LeaveBalance.leave_type == r.leave_type,
                )
            ).first()
            if bal is not None:
                bal.pending = max(0.0, bal.pending - r.working_days)
                if approve:
                    bal.used += r.working_days
            r.status = "approved" if approve else "rejected"
            r.approver_id = reviewer_id
            return {**self._request_dict(r), "employee_id": r.employee_id}
