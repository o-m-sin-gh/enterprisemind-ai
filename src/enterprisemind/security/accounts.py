"""Accounts, login with lockout, and turning a token back into a principal."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.db.enterprise_models import Employee
from enterprisemind.db.security_models import ROLES, UserAccount
from enterprisemind.db.session import session_scope
from enterprisemind.security.audit import AuditLog
from enterprisemind.security.passwords import hash_password, verify_password
from enterprisemind.security.tokens import TokenError, TokenService


class AuthError(Exception):
    """Authentication failed. The message is safe to show; it never says which part was wrong."""


@dataclass(frozen=True)
class Principal:
    employee_id: str
    role: str
    name: str
    department: str
    token_id: str | None = None


@dataclass(frozen=True)
class LoginResult:
    token: str
    expires_at: datetime
    principal: Principal


def _aware(dt: datetime | None) -> datetime | None:
    # SQLite returns naive datetimes; treat stored values as UTC.
    return dt.replace(tzinfo=UTC) if dt is not None and dt.tzinfo is None else dt


class AccountService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        tokens: TokenService,
        audit: AuditLog,
        *,
        max_failures: int = 5,
        lockout_minutes: int = 15,
    ) -> None:
        self.sf, self.tokens, self.audit = session_factory, tokens, audit
        self.max_failures, self.lockout = max_failures, timedelta(minutes=lockout_minutes)

    def login(self, username: str, password: str, client_ip: str | None = None) -> LoginResult:
        """``username`` is the work email or the employee id. Same error for every failure."""
        now = datetime.now(UTC)
        key = username.strip().lower()
        actor, reason, result = None, None, None
        with session_scope(self.sf) as s:
            row = s.execute(
                select(UserAccount, Employee)
                .join(Employee, Employee.id == UserAccount.employee_id)
                .where((func.lower(Employee.email) == key) | (func.lower(Employee.id) == key))
            ).first()
            if row is None:
                verify_password(password, None)  # equal timing for unknown users
                reason = "unknown"
            else:
                acc, emp = row
                actor = Principal(emp.id, acc.role, emp.name, emp.department)
                locked = _aware(acc.locked_until)
                if locked and locked > now:
                    verify_password(password, None)
                    reason = "locked"
                elif not acc.is_active or not verify_password(password, acc.password_hash):
                    acc.failed_attempts += 1
                    reason = "inactive" if not acc.is_active else "bad_password"
                    if acc.failed_attempts >= self.max_failures:
                        acc.locked_until, acc.failed_attempts = now + self.lockout, 0
                        reason = "locked_now"
                else:
                    acc.failed_attempts, acc.locked_until, acc.last_login_at = 0, None, now
                    token, exp = self.tokens.issue(emp.id, acc.role, acc.token_version, now)
                    result = LoginResult(token, exp, actor)
        # Audit after the account transaction has committed (one writer at a time on SQLite).
        if result is None:
            outcome = "denied" if reason == "locked" else "failure"
            self.audit.record("auth.login", outcome, actor, details={"reason": reason},
                              client_ip=client_ip)  # fmt: skip
            raise AuthError("Invalid credentials.")
        self.audit.record("auth.login", "success", actor, client_ip=client_ip)
        return result

    def principal(self, token: str) -> Principal:
        try:
            c = self.tokens.verify(token)
        except TokenError as exc:
            raise AuthError("Invalid or expired token.") from exc
        with session_scope(self.sf) as s:
            row = s.execute(
                select(UserAccount, Employee)
                .join(Employee, Employee.id == UserAccount.employee_id)
                .where(UserAccount.employee_id == c.employee_id)
            ).first()
            if row is None:
                raise AuthError("Invalid or expired token.")
            acc, emp = row
            if not acc.is_active or acc.token_version != c.version:
                raise AuthError("Invalid or expired token.")  # revoked or deactivated
            # The role comes from the database, not the token: a demotion applies at once.
            return Principal(emp.id, acc.role, emp.name, emp.department, c.token_id)

    def logout(self, principal: Principal) -> None:
        """Revokes every token of this account (simple, no server-side token list)."""
        with session_scope(self.sf) as s:
            acc = s.get(UserAccount, principal.employee_id)
            if acc is not None:
                acc.token_version += 1
        self.audit.record("auth.logout", "success", principal)

    def role_of(self, employee_id: str) -> str | None:
        with session_scope(self.sf) as s:
            acc = s.get(UserAccount, employee_id)
            return acc.role if acc is not None and acc.is_active else None


def set_password(sf: sessionmaker[Session], employee_id: str, password: str) -> None:
    with session_scope(sf) as s:
        acc = s.get(UserAccount, employee_id)
        if acc is None:
            raise LookupError(f"No account for {employee_id}")
        acc.password_hash = hash_password(password)
        acc.token_version += 1  # old tokens stop working
        acc.failed_attempts, acc.locked_until = 0, None


def set_role(sf: sessionmaker[Session], employee_id: str, role: str) -> None:
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    with session_scope(sf) as s:
        acc = s.get(UserAccount, employee_id)
        if acc is None:
            raise LookupError(f"No account for {employee_id}")
        acc.role = role
