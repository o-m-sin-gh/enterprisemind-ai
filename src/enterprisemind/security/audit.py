"""Append-only audit log.

Each event is written in its own transaction, so a denied request or a failed write is still
recorded even though the business transaction rolled back. Events never contain passwords,
tokens or document text. Writing is best effort: an audit failure is logged as an error but
does not turn a successful user action into a 500.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.db.security_models import AuditEvent
from enterprisemind.db.session import session_scope
from enterprisemind.logging_setup import request_id_var

log = logging.getLogger("enterprisemind.audit")


@dataclass(frozen=True)
class Actor:
    employee_id: str | None
    role: str | None = None


class AuditLog:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self.sf = session_factory

    def record(
        self,
        action: str,
        outcome: str,
        actor: Any = None,
        *,
        resource_type: str | None = None,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
        client_ip: str | None = None,
    ) -> None:
        try:
            with session_scope(self.sf) as s:
                s.add(
                    AuditEvent(
                        actor_id=getattr(actor, "employee_id", None),
                        actor_role=getattr(actor, "role", None),
                        action=action,
                        outcome=outcome,
                        resource_type=resource_type,
                        resource_id=resource_id,
                        request_id=request_id_var.get(),
                        client_ip=client_ip,
                        details=details or {},
                    )
                )
        except Exception:  # pragma: no cover - logged, never raised
            log.exception("audit write failed for %s", action)

    def query(
        self,
        *,
        actor_id: str | None = None,
        action: str | None = None,
        outcome: str | None = None,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        q = select(AuditEvent)
        if actor_id:
            q = q.where(AuditEvent.actor_id == actor_id)
        if action:
            q = q.where(AuditEvent.action.startswith(action))
        if outcome:
            q = q.where(AuditEvent.outcome == outcome)
        if since:
            q = q.where(AuditEvent.ts >= since)
        with session_scope(self.sf) as s:
            rows = s.scalars(q.order_by(AuditEvent.id.desc()).limit(limit)).all()
            return [
                {
                    "id": r.id, "ts": r.ts.isoformat(), "actor_id": r.actor_id,
                    "actor_role": r.actor_role, "action": r.action, "outcome": r.outcome,
                    "resource_type": r.resource_type, "resource_id": r.resource_id,
                    "request_id": r.request_id, "client_ip": r.client_ip, "details": r.details,
                }
                for r in rows
            ]  # fmt: skip
