"""Account administration from the command line (Phase 8).

    python scripts/manage_accounts.py list
    python scripts/manage_accounts.py set-password EMP-010     # prompts, never echoes
    python scripts/manage_accounts.py set-role EMP-020 hr_manager
    python scripts/manage_accounts.py unlock EMP-010
    python scripts/manage_accounts.py deactivate EMP-010

Run on the server with database access; there is deliberately no HTTP endpoint for roles.
"""

from __future__ import annotations

import argparse
import getpass

from sqlalchemy import select

from enterprisemind.config import get_settings
from enterprisemind.db.enterprise_models import Employee
from enterprisemind.db.security_models import UserAccount
from enterprisemind.db.session import make_engine, make_session_factory, session_scope
from enterprisemind.security.accounts import set_password, set_role
from enterprisemind.security.audit import Actor, AuditLog


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    for name in ("set-password", "unlock", "deactivate", "activate"):
        sub.add_parser(name).add_argument("employee_id")
    r = sub.add_parser("set-role")
    r.add_argument("employee_id")
    r.add_argument("role")
    a = ap.parse_args()
    sf = make_session_factory(make_engine(get_settings().database_url))
    audit = AuditLog(sf)
    cli = Actor(None, "cli")
    if a.cmd == "list":
        with session_scope(sf) as s:
            rows = s.execute(select(UserAccount, Employee).join(
                Employee, Employee.id == UserAccount.employee_id).order_by(Employee.id)).all()  # fmt: skip
            for acc, e in rows:
                if acc.role != "employee" or e.id < "EMP-020":
                    print(f"{e.id}  {acc.role:<11} {'active' if acc.is_active else 'inactive':<8} "
                          f"{'password' if acc.password_hash else 'no password':<11} {e.email}")  # fmt: skip
        return
    if a.cmd == "set-password":
        pw = getpass.getpass("New password (10+ characters): ")
        if pw != getpass.getpass("Repeat: "):
            raise SystemExit("Passwords differ.")
        set_password(sf, a.employee_id, pw)
    elif a.cmd == "set-role":
        set_role(sf, a.employee_id, a.role)
    else:
        with session_scope(sf) as s:
            acc = s.get(UserAccount, a.employee_id)
            if acc is None:
                raise SystemExit(f"No account for {a.employee_id}")
            if a.cmd == "unlock":
                acc.locked_until, acc.failed_attempts = None, 0
            else:
                acc.is_active = a.cmd == "activate"
                acc.token_version += 1
    audit.record(f"account.{a.cmd}", "success", cli, resource_type="account",
                 resource_id=a.employee_id, details={"role": getattr(a, "role", None)})  # fmt: skip
    print("done")


if __name__ == "__main__":
    main()
