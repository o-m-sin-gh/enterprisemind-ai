"""IT self-service: tickets in OrbitDesk (corpus: "IT Support Procedures").

The agent can raise and read tickets for the acting employee only. It cannot perform the
fix itself (no password resets, no access grants, no installs): access-type requests are
created as tickets in ``pending_approval`` and a person decides.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.db.enterprise_models import (
    TICKET_CATEGORIES,
    TICKET_PRIORITIES,
    Employee,
    ITTicket,
)
from enterprisemind.db.session import session_scope
from enterprisemind.enterprise.errors import ServiceError

OPEN_STATUSES = ("new", "pending_approval", "assigned", "in_progress", "pending_user")
MAX_OPEN_TICKETS = 10  # stops a looping agent from flooding the queue
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
# Safety net: requests for rights or access need approval even if the model picked another
# category (on dev the 1.5B model filed "admin rights" as hardware).
_ACCESS = re.compile(
    r"\b(admin(istrator)?\s+(rights|access|privileges?)|local admin|sudo|root access|"
    r"permissions?|privileges?|access to|grant (me )?access|elevated)\b",
    re.I,
)


def _clean(text: str, limit: int) -> str:
    return _CTRL.sub(" ", text or "").strip()[:limit]


class ITService:
    def __init__(self, session_factory: sessionmaker[Session]):
        self.sf = session_factory

    @staticmethod
    def _ticket_dict(t: ITTicket) -> dict:
        return {
            "ticket_id": t.id,
            "category": t.category,
            "priority": t.priority,
            "summary": t.summary,
            "status": t.status,
            "requires_approval": t.requires_approval,
            "escalated": t.escalated,
            "created_at": t.created_at.date().isoformat() if t.created_at else None,
        }

    def _own(self, s: Session, emp_id: str, ticket_id: str) -> ITTicket:
        t = s.get(ITTicket, (ticket_id or "").strip().upper())
        if t is None or t.employee_id != emp_id:  # same answer: don't leak existence
            raise ServiceError("not_found", f"No ticket {ticket_id} found for you.")
        return t

    def create_ticket(self, emp_id: str, category: str, summary: str, description: str = "",
                      priority: str = "P3", created_by: str = "agent") -> dict:  # fmt: skip
        if category not in TICKET_CATEGORIES:
            raise ServiceError(
                "invalid_category", f"Category must be one of: {', '.join(TICKET_CATEGORIES)}."
            )
        if priority not in TICKET_PRIORITIES:
            raise ServiceError("invalid_priority", "Priority must be P1, P2, P3 or P4.")
        summary = _clean(summary, 200)
        if len(summary) < 5:
            raise ServiceError("invalid_summary", "Please describe the problem in a sentence.")
        notes: list[str] = []
        if priority == "P1":
            # P1 is a company-wide outage; one user's ticket is triaged by the Service Desk.
            priority = "P2"
            notes.append(
                "Self-service tickets are capped at P2. For a company-wide outage or a "
                "security incident, call the Service Desk on extension 4357."
            )
        if category != "access" and _ACCESS.search(f"{summary} {description}"):
            category = "access"
            notes.append("Filed as an access request because it asks for rights or access.")
        requires_approval = category == "access"
        with session_scope(self.sf) as s:
            if s.get(Employee, emp_id) is None:
                raise ServiceError("unknown_employee", "Your employee record was not found.")
            open_n = s.scalar(
                select(func.count())
                .select_from(ITTicket)
                .where(ITTicket.employee_id == emp_id, ITTicket.status.in_(OPEN_STATUSES))
            )
            if open_n >= MAX_OPEN_TICKETS:
                raise ServiceError(
                    "too_many_open", "You have 10 open tickets; please follow up on those first."
                )
            dup = s.scalars(
                select(ITTicket).where(
                    ITTicket.employee_id == emp_id,
                    ITTicket.status.in_(OPEN_STATUSES),
                    func.lower(ITTicket.summary) == summary.lower(),
                )
            ).first()
            if dup is not None:  # idempotent retry
                return {**self._ticket_dict(dup), "duplicate": True}
            n = s.scalar(select(func.count()).select_from(ITTicket)) or 0
            t = ITTicket(
                id=f"INC-{2001 + n}",
                employee_id=emp_id,
                category=category,
                priority=priority,
                summary=summary,
                description=_clean(description, 2000),
                status="pending_approval" if requires_approval else "new",
                requires_approval=requires_approval,
                created_by=created_by,
            )
            s.add(t)
            s.flush()
            if requires_approval:
                notes.append(
                    "Access requests need approval from your manager and the system owner."
                )
            return {**self._ticket_dict(t), "notes": notes}

    def get_ticket(self, emp_id: str, ticket_id: str) -> dict:
        with session_scope(self.sf) as s:
            return self._ticket_dict(self._own(s, emp_id, ticket_id))

    def list_tickets(self, emp_id: str, open_only: bool = True) -> dict:
        with session_scope(self.sf) as s:
            q = select(ITTicket).where(ITTicket.employee_id == emp_id)
            if open_only:
                q = q.where(ITTicket.status.in_(OPEN_STATUSES))
            rows = s.scalars(q.order_by(ITTicket.created_at.desc()).limit(20)).all()
            return {"tickets": [self._ticket_dict(t) for t in rows]}

    def escalate_ticket(self, emp_id: str, ticket_id: str, reason: str) -> dict:
        """Manual escalation, as in the procedure ("reply ESCALATE with a reason")."""
        reason = _clean(reason, 300)
        if len(reason) < 5:
            raise ServiceError("reason_required", "Escalation needs a short reason.")
        with session_scope(self.sf) as s:
            t = self._own(s, emp_id, ticket_id)
            if t.status in ("resolved", "closed"):
                raise ServiceError("not_open", f"{t.id} is {t.status}; open a new ticket instead.")
            if t.escalated:
                return {**self._ticket_dict(t), "duplicate": True}
            t.escalated, t.escalation_reason = True, reason
            t.updated_at = datetime.now(UTC)
            return self._ticket_dict(t)

    # ------------------------------------------------------------ IT admins (Phase 8)
    def access_queue(self, admin_id: str) -> dict:
        """Access requests waiting for approval (IT support procedure §5)."""
        with session_scope(self.sf) as s:
            rows = s.scalars(
                select(ITTicket)
                .where(ITTicket.status == "pending_approval", ITTicket.employee_id != admin_id)
                .order_by(ITTicket.created_at)
            ).all()
            return {"tickets": [{**self._ticket_dict(t), "employee_id": t.employee_id}
                                for t in rows]}  # fmt: skip

    def decide_access(self, admin_id: str, ticket_id: str, approve: bool) -> dict:
        with session_scope(self.sf) as s:
            t = s.get(ITTicket, ticket_id.upper())
            if t is None or t.employee_id == admin_id:  # nobody approves their own access
                raise ServiceError("not_found", f"No access request {ticket_id} to review.")
            if t.status != "pending_approval":
                raise ServiceError("not_pending", f"{t.id} is {t.status}, not awaiting approval.")
            t.status = "assigned" if approve else "closed"
            t.updated_at = datetime.now(UTC)
            return {**self._ticket_dict(t), "employee_id": t.employee_id}
