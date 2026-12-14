"""Phase 6 structured records for the HR and IT agents: employees, leave, IT tickets, and a
trace of every agent run.

All data is synthetic (scripts/seed_synthetic.py). The agents never touch these tables
directly: they call validated service methods (enterprisemind.enterprise.*), which is where
the business rules and the "only your own records" rule are enforced.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from enterprisemind.db.base import Base

LEAVE_TYPES = ("annual", "casual", "sick")
LEAVE_STATUSES = ("pending", "approved", "rejected", "cancelled")
TICKET_CATEGORIES = ("hardware", "software", "access", "network", "account", "other")
TICKET_PRIORITIES = ("P1", "P2", "P3", "P4")
TICKET_STATUSES = (
    "new", "pending_approval", "assigned", "in_progress", "pending_user", "resolved", "closed",
)  # fmt: skip
EMPLOYMENT_TYPES = ("permanent", "contract", "intern")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint(f"employment_type IN ({_in(EMPLOYMENT_TYPES)})", name="ck_emp_type"),
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # EMP-001
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True)
    department: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(120))
    manager_id: Mapped[str | None] = mapped_column(
        ForeignKey("employees.id"), nullable=True, index=True
    )
    join_date: Mapped[date] = mapped_column(Date)
    employment_type: Mapped[str] = mapped_column(String(16), default="permanent")
    location: Mapped[str] = mapped_column(String(64), default="Pune")


class LeaveBalance(Base):
    __tablename__ = "leave_balances"
    __table_args__ = (
        UniqueConstraint("employee_id", "year", "leave_type", name="uq_leave_balance"),
        CheckConstraint(f"leave_type IN ({_in(LEAVE_TYPES)})", name="ck_balance_type"),
        CheckConstraint("used >= 0 AND pending >= 0 AND entitled >= 0", name="ck_balance_nonneg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    year: Mapped[int] = mapped_column(Integer)
    leave_type: Mapped[str] = mapped_column(String(16))
    entitled: Mapped[float] = mapped_column(Float)  # incl. carried-forward annual leave
    used: Mapped[float] = mapped_column(Float, default=0)
    pending: Mapped[float] = mapped_column(Float, default=0)


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint(f"leave_type IN ({_in(LEAVE_TYPES)})", name="ck_lr_type"),
        CheckConstraint(f"status IN ({_in(LEAVE_STATUSES)})", name="ck_lr_status"),
        CheckConstraint("end_date >= start_date", name="ck_lr_dates"),
        Index("ix_lr_employee_status", "employee_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # LR-1001
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    leave_type: Mapped[str] = mapped_column(String(16))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    working_days: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    approver_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id"), nullable=True)
    created_by: Mapped[str] = mapped_column(String(16), default="seed")  # seed | agent | portal
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ITTicket(Base):
    __tablename__ = "it_tickets"
    __table_args__ = (
        CheckConstraint(f"category IN ({_in(TICKET_CATEGORIES)})", name="ck_ticket_category"),
        CheckConstraint(f"priority IN ({_in(TICKET_PRIORITIES)})", name="ck_ticket_priority"),
        CheckConstraint(f"status IN ({_in(TICKET_STATUSES)})", name="ck_ticket_status"),
        Index("ix_ticket_employee_status", "employee_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # INC-2001
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(16))
    priority: Mapped[str] = mapped_column(String(4), default="P3")
    summary: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="new")
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    escalation_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_by: Mapped[str] = mapped_column(String(16), default="seed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AgentRun(Base):
    """One row per agent request: route, every LLM/tool step, outcome. The audit log of
    Phase 8 builds on this."""

    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    employee_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    message: Mapped[str] = mapped_column(Text)
    route: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))  # completed | step_limit | error | ...
    answer: Mapped[str] = mapped_column(Text, default="")
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    actions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    total_ms: Mapped[float] = mapped_column(Float, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
