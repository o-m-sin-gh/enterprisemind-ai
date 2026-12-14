"""Seed the synthetic HR/IT records the agents use (employees, leave, tickets).

Deterministic: the same --today gives the same data. Safe to re-run: it does nothing if
employees already exist (use --reset to wipe the Phase 6 tables first).

Usage (PowerShell):
    alembic upgrade head
    python scripts/seed_synthetic.py                    # "today" = the real date
    python scripts/seed_synthetic.py --today 2026-06-15 # the date the evaluation uses
"""

from __future__ import annotations

import argparse
import json
from datetime import date

from sqlalchemy import delete

from enterprisemind.config import get_settings
from enterprisemind.db.enterprise_models import (
    AgentRun,
    Employee,
    ITTicket,
    LeaveBalance,
    LeaveRequest,
)
from enterprisemind.db.session import make_engine, make_session_factory, session_scope
from enterprisemind.enterprise.seed import seed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", type=date.fromisoformat, default=None)
    ap.add_argument("--reset", action="store_true", help="delete Phase 6 records first")
    a = ap.parse_args()
    sf = make_session_factory(make_engine(get_settings().database_url))
    if a.reset:
        with session_scope(sf) as s:
            for model in (AgentRun, ITTicket, LeaveRequest, LeaveBalance):
                s.execute(delete(model))
            s.execute(delete(Employee).where(Employee.manager_id.is_not(None)))
            s.execute(delete(Employee))
    print(json.dumps(seed(sf, today=a.today), indent=2))


if __name__ == "__main__":
    main()
