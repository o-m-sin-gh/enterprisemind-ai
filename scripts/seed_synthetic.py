"""Seed the synthetic HR/IT records the agents use (employees, leave, tickets, accounts).

Deterministic: the same --today gives the same data. Safe to re-run: it does nothing if
employees already exist (use --reset to wipe the Phase 6/8 records first; the audit log is
never deleted).

Every employee gets a login account (Phase 8) with a role. Accounts have no password until
one is set. For a local demo, set one shared demo password for all synthetic accounts from
the environment (never pass passwords on the command line, they end up in shell history):

    $env:EM_DEMO_PASSWORD = "<at least 10 characters>"
    python scripts/seed_synthetic.py --reset --today 2026-06-15

Usage (PowerShell):
    alembic upgrade head
    python scripts/seed_synthetic.py                    # "today" = the real date
    python scripts/seed_synthetic.py --today 2026-06-15 # the date the evaluation uses
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import date

from sqlalchemy import delete, select

from enterprisemind.config import get_settings
from enterprisemind.db.enterprise_models import (
    AgentRun,
    Employee,
    ITTicket,
    LeaveBalance,
    LeaveRequest,
)
from enterprisemind.db.security_models import ApprovalRequest, UserAccount
from enterprisemind.db.session import make_engine, make_session_factory, session_scope
from enterprisemind.enterprise.seed import seed
from enterprisemind.security.passwords import hash_password


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", type=date.fromisoformat, default=None)
    ap.add_argument("--reset", action="store_true", help="delete Phase 6/8 records first")
    a = ap.parse_args()
    sf = make_session_factory(make_engine(get_settings().database_url))
    if a.reset:
        with session_scope(sf) as s:
            for model in (ApprovalRequest, UserAccount, AgentRun, ITTicket, LeaveRequest,
                          LeaveBalance):  # fmt: skip
                s.execute(delete(model))
            s.execute(delete(Employee).where(Employee.manager_id.is_not(None)))
            s.execute(delete(Employee))
    out = seed(sf, today=a.today)
    demo = os.environ.get("EM_DEMO_PASSWORD")
    if demo:
        with session_scope(sf) as s:
            for acc in s.scalars(select(UserAccount).where(UserAccount.password_hash.is_(None))):
                acc.password_hash = hash_password(demo)  # one salt per account
        out["demo_password"] = "set from EM_DEMO_PASSWORD for accounts without one"
    else:
        out["demo_password"] = "not set (EM_DEMO_PASSWORD empty): nobody can log in yet"
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
