"""Deterministic synthetic HR/IT records (PLANNING §8.3).

A fixed set of named employees is used by the agent evaluation scenarios; the rest are
generated from a seeded RNG. Leave balances are derived from the generated requests, so
``used`` and ``pending`` always equal the sum of approved and pending requests, and never
exceed the entitlement (validated by :func:`validate`).
"""

from __future__ import annotations

import random
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.db.enterprise_models import (
    LEAVE_TYPES,
    Employee,
    ITTicket,
    LeaveBalance,
    LeaveRequest,
)
from enterprisemind.db.security_models import UserAccount
from enterprisemind.db.session import session_scope
from enterprisemind.enterprise.workdays import is_working_day, working_days

DEPARTMENTS = ("engineering", "hr", "it", "finance", "sales", "operations")
ENTITLEMENT = {"annual": 18.0, "casual": 8.0, "sick": 12.0}  # Leave Policy v3.0 §2-4

# id, name, department, title, manager, join date, employment type,
# annual carry-forward, leave to pre-book [(type, start offset from today, working days, status)]
KEY_EMPLOYEES = [
    ("EMP-001", "Ananya Rao", "operations", "Chief Executive Officer", None, date(2015, 1, 5),
     "permanent", 0, []),
    ("EMP-002", "Vikram Mehta", "engineering", "Head of Engineering", "EMP-001",
     date(2017, 6, 1), "permanent", 4, []),
    ("EMP-003", "Priya Sharma", "hr", "HR Business Partner", "EMP-001", date(2018, 3, 12),
     "permanent", 2, [("annual", -40, 2, "approved")]),
    ("EMP-004", "Rahul Verma", "it", "IT Service Manager", "EMP-001", date(2019, 8, 19),
     "permanent", 0, []),
    ("EMP-005", "Farah Khan", "finance", "Finance Controller", "EMP-001", date(2020, 2, 3),
     "permanent", 0, []),
    ("EMP-006", "Deepak Joshi", "sales", "Sales Director", "EMP-001", date(2019, 11, 4),
     "permanent", 0, []),
    # Scenario employees
    ("EMP-010", "Arjun Nair", "engineering", "Software Engineer", "EMP-002", date(2023, 7, 3),
     "permanent", 6, [("annual", -60, 3, "approved"), ("annual", -20, 2, "approved"),
                      ("casual", -30, 2, "approved"), ("sick", -10, 1, "approved"),
                      ("annual", 35, 3, "pending")]),
    ("EMP-011", "Sneha Kulkarni", "engineering", "QA Engineer", "EMP-002", date(2022, 1, 10),
     "permanent", 0, [("annual", -90, 5, "approved"), ("annual", -45, 5, "approved"),
                      ("annual", -15, 4, "approved"), ("casual", -25, 3, "approved"),
                      ("casual", -5, 3, "approved")]),
    ("EMP-012", "Karan Singh", "sales", "Account Executive", "EMP-006", None,
     "permanent", 0, []),  # joins 6 weeks before "today": still on probation
    ("EMP-013", "Meera Iyer", "it", "Network Engineer (Contract)", "EMP-004",
     date(2025, 9, 1), "contract", 0, []),
    ("EMP-014", "Rohan Das", "finance", "Accountant", "EMP-005", date(2021, 4, 5),
     "permanent", 3, [("sick", -3, 1, "approved")]),
]  # fmt: skip

FIRST = ["Aarav", "Isha", "Kabir", "Diya", "Vivaan", "Anika", "Aditya", "Kavya", "Reyansh",
         "Myra", "Ishaan", "Saanvi", "Arnav", "Tara", "Dhruv", "Nisha", "Yash", "Pooja",
         "Siddharth", "Lakshmi", "Nikhil", "Ritu", "Manish", "Swati", "Gaurav", "Neha"]  # fmt: skip
LAST = ["Patel", "Reddy", "Gupta", "Menon", "Bose", "Chatterjee", "Pillai", "Desai", "Malhotra",
        "Saxena", "Bhat", "Kapoor", "Agarwal", "Mishra", "Naidu", "Ghosh"]  # fmt: skip
TITLES = {
    "engineering": ["Software Engineer", "Senior Software Engineer", "Data Engineer"],
    "hr": ["HR Executive", "Talent Partner"],
    "it": ["IT Support Engineer", "Systems Administrator"],
    "finance": ["Accountant", "Financial Analyst"],
    "sales": ["Account Executive", "Sales Manager"],
    "operations": ["Operations Analyst", "Facilities Coordinator"],
}
HEADS = {"engineering": "EMP-002", "hr": "EMP-003", "it": "EMP-004", "finance": "EMP-005",
         "sales": "EMP-006", "operations": "EMP-001"}  # fmt: skip

# Phase 8 roles (PLANNING §1.2). The system administrator is the first generated IT
# "Systems Administrator", so the assignment is deterministic for a given seed.
ROLE_ASSIGNMENTS = {"EMP-003": "hr_manager", "EMP-004": "it_admin"}

KEY_TICKETS = [
    # employee, category, priority, summary, status, days ago
    ("EMP-010", "network", "P3", "VPN disconnects every 20 minutes when working from home",
     "in_progress", 3),
    ("EMP-010", "software", "P4", "Install Postman on my laptop", "resolved", 20),
    ("EMP-011", "hardware", "P3", "Laptop battery drains within two hours", "pending_user", 6),
    ("EMP-014", "access", "P3", "Access to the finance reporting dashboard", "pending_approval",
     2),
]  # fmt: skip


def _span(start: date, n: int) -> tuple[date, date]:
    """Move start to a working day, then extend until n working days are covered."""
    while not is_working_day(start):
        start += timedelta(days=1)
    end = start
    while working_days(start, end) < n:
        end += timedelta(days=1)
    return start, end


def seed(session_factory: sessionmaker[Session], today: date | None = None,
         n_generated: int = 50, rng_seed: int = 7) -> dict:  # fmt: skip
    """Insert the synthetic records. Returns counts. Does nothing if employees exist."""
    today = today or date.today()
    rng = random.Random(rng_seed)
    with session_scope(session_factory) as s:
        if s.scalar(select(func.count()).select_from(Employee)):
            return {"skipped": True}
        plan: list[tuple[Employee, int, list]] = []
        for eid, name, dept, title, mgr, joined, etype, carry, leave in KEY_EMPLOYEES:
            joined = joined or today - timedelta(weeks=6)
            e = Employee(
                id=eid,
                name=name,
                email=f"{name.split()[0].lower()}.{name.split()[1].lower()}@orbitra.example",
                department=dept,
                title=title,
                manager_id=mgr,
                join_date=joined,
                employment_type=etype,
            )
            plan.append((e, carry, leave))
        used_names = {e.name for e, _, _ in plan}
        for i in range(n_generated):
            dept = DEPARTMENTS[i % len(DEPARTMENTS)]
            while (name := f"{rng.choice(FIRST)} {rng.choice(LAST)}") in used_names:
                pass
            used_names.add(name)
            joined = date(rng.randint(2016, today.year - 1), rng.randint(1, 12), rng.randint(1, 28))
            leave = []
            for _ in range(rng.randint(0, 3)):
                leave.append((rng.choice(LEAVE_TYPES), -rng.randint(5, 150), rng.randint(1, 3),
                              "approved"))  # fmt: skip
            if rng.random() < 0.3:
                leave.append(("annual", rng.randint(10, 60), rng.randint(1, 4), "pending"))
            e = Employee(id=f"EMP-{100 + i:03d}", name=name,
                         email=f"{name.replace(' ', '.').lower()}.{100 + i}@orbitra.example",
                         department=dept, title=rng.choice(TITLES[dept]), manager_id=HEADS[dept],
                         join_date=joined, employment_type="permanent")  # fmt: skip
            plan.append((e, rng.randint(0, 10), leave))

        for e, _, _ in plan:
            s.add(e)
        s.flush()
        req_no = 1001
        for e, carry, leave in plan:
            ent = dict(ENTITLEMENT)
            ent["annual"] += carry
            totals = {(t, st): 0.0 for t in LEAVE_TYPES for st in ("approved", "pending")}
            for ltype, offset, n, status in leave:
                start, end = _span(today + timedelta(days=offset), n)
                if start.year != today.year or end.year != today.year:
                    continue  # keep balances in the current year simple
                if totals[(ltype, "approved")] + totals[(ltype, "pending")] + n > ent[ltype]:
                    continue
                s.add(
                    LeaveRequest(
                        id=f"LR-{req_no}",
                        employee_id=e.id,
                        leave_type=ltype,
                        start_date=start,
                        end_date=end,
                        working_days=n,
                        reason="seeded",
                        status=status,
                        approver_id=e.manager_id,
                    )
                )
                req_no += 1
                totals[(ltype, status)] += n
            for year in (today.year, today.year + 1):
                for ltype in LEAVE_TYPES:
                    cur = year == today.year
                    entitled = ent[ltype] if cur else ENTITLEMENT[ltype]
                    if e.employment_type != "permanent":
                        entitled = 0.0
                    s.add(
                        LeaveBalance(
                            employee_id=e.id,
                            year=year,
                            leave_type=ltype,
                            entitled=entitled,
                            used=totals[(ltype, "approved")] if cur else 0.0,
                            pending=totals[(ltype, "pending")] if cur else 0.0,
                        )
                    )
        for i, (emp, cat, pri, summary, status, ago) in enumerate(KEY_TICKETS):
            ts = datetime.combine(today - timedelta(days=ago), time(10, 0), tzinfo=UTC)
            s.add(ITTicket(id=f"INC-{2001 + i}", employee_id=emp, category=cat, priority=pri,
                           summary=summary, status=status, requires_approval=cat == "access",
                           created_by="seed", created_at=ts, updated_at=ts))  # fmt: skip
        # Phase 8: one login account per employee (no password until one is set), with roles.
        roles = dict(ROLE_ASSIGNMENTS)
        admins = [e.id for e, _, _ in plan if e.title == "Systems Administrator"]
        sysadmin = admins[0] if admins else None
        if sysadmin:
            roles[sysadmin] = "sys_admin"
        for e, _, _ in plan:
            s.add(UserAccount(employee_id=e.id, role=roles.get(e.id, "employee")))
        s.flush()
        problems = validate(s)
        if problems:
            raise RuntimeError("seed validation failed: " + "; ".join(problems[:5]))
        return {
            "employees": len(plan),
            "leave_requests": req_no - 1001,
            "tickets": len(KEY_TICKETS),
            "accounts": len(plan),
            "roles": {k: v for k, v in sorted(roles.items())},
            "today": today.isoformat(),
        }


def validate(s: Session) -> list[str]:
    """Constraint checks from PLANNING §8.3."""
    problems = []
    emps = s.scalars(select(Employee)).all()
    ids = {e.id for e in emps}
    for e in emps:
        if e.manager_id is None and e.id != "EMP-001":
            problems.append(f"{e.id} has no manager")
        if e.manager_id and e.manager_id not in ids:
            problems.append(f"{e.id} manager missing")
    accounts = {a.employee_id for a in s.scalars(select(UserAccount)).all()}
    if accounts and accounts != ids:
        problems.append("employees and login accounts differ")
    for b in s.scalars(select(LeaveBalance)).all():
        if b.used + b.pending > b.entitled:
            problems.append(f"{b.employee_id} {b.year} {b.leave_type} over entitlement")
        reqs = s.scalars(
            select(LeaveRequest).where(
                LeaveRequest.employee_id == b.employee_id, LeaveRequest.leave_type == b.leave_type
            )
        ).all()
        yr = [r for r in reqs if r.start_date.year == b.year]
        if sum(r.working_days for r in yr if r.status == "approved") != b.used:
            problems.append(f"{b.employee_id} {b.year} {b.leave_type} used mismatch")
        if sum(r.working_days for r in yr if r.status == "pending") != b.pending:
            problems.append(f"{b.employee_id} {b.year} {b.leave_type} pending mismatch")
    return problems
