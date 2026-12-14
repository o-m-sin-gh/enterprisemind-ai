"""Human approval for writes (Phase 8).

When an agent (or any MCP host) asks for a write, the tool layer does not perform it. It:

1. validates the arguments and runs the real service method inside ``dry_run()``, so every
   business rule is checked (balance, notice period, overlaps, ownership) and nothing is
   committed;
2. stores an approval request with the exact validated arguments and their SHA-256;
3. tells the model "awaiting confirmation". The reply shows the employee what will happen.

Only ``decide()`` executes, and only when the same employee confirms, the request is still
pending and not expired, and the stored arguments still match their hash. The status change
``pending -> executing`` is one conditional UPDATE, so a double click or a replayed request
cannot execute twice. The service rules run again at execution time, because the data may have
changed since the preview.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.db.security_models import ApprovalRequest, new_approval_id
from enterprisemind.db.session import session_scope
from enterprisemind.security.audit import Actor, AuditLog

AWAITING = "awaiting_confirmation"


class ApprovalError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def canonical(args: dict) -> str:
    return json.dumps(args, sort_keys=True, separators=(",", ":"), default=str)


def args_hash(args: dict) -> str:
    return hashlib.sha256(canonical(args).encode()).hexdigest()


def describe_proposal(tool: str, args: dict, preview: dict) -> str:
    """What will happen, from the validated arguments and the dry-run result (no ids that the
    dry run assigned, because the real id is only known after execution)."""
    p = preview or {}
    if tool == "apply_leave":
        days = p.get("working_days")
        n = f" ({days:g} working days)" if isinstance(days, int | float) else ""
        a = args
        return f"Apply for {a['leave_type']} leave {a['start_date']} to {a['end_date']}{n}."
    if tool == "cancel_leave_request":
        return f"Cancel leave request {args['request_id']}."
    if tool == "create_ticket":
        prio = p.get("priority", args.get("priority"))
        extra = " It will need approval before IT acts on it." if p.get(
            "status") == "pending_approval" else ""  # fmt: skip
        dup = " (an identical open ticket exists; no new ticket would be created)" if p.get(
            "duplicate") else ""  # fmt: skip
        return f"Raise a {args['category']} ticket ({prio}): {args['summary']}.{extra}{dup}"
    if tool == "escalate_ticket":
        return f"Escalate ticket {args['ticket_id'].upper()}: {args['reason']}."
    return f"{tool} {canonical(args)}"


def _aware(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


def _row(r: ApprovalRequest) -> dict[str, Any]:
    return {
        "approval_id": r.id, "tool": r.tool, "args": r.args, "summary": r.summary,
        "source": r.source, "status": r.status, "result": r.result,
        "agent_run_id": r.agent_run_id, "created_at": _aware(r.created_at).isoformat(),
        "expires_at": _aware(r.expires_at).isoformat(),
        "decided_at": _aware(r.decided_at).isoformat() if r.decided_at else None,
    }  # fmt: skip


@dataclass
class ApprovalStore:
    session_factory: sessionmaker[Session]
    audit: AuditLog | None = None
    ttl_minutes: int = 15
    source: str = "agent"

    def _audit(self, action, outcome, employee_id, approval_id, **details) -> None:
        if self.audit is not None:
            self.audit.record(action, outcome, Actor(employee_id), resource_type="approval",
                              resource_id=approval_id, details=details)  # fmt: skip

    def create(self, employee_id: str, tool: str, args: dict, preview: dict) -> dict[str, Any]:
        now = datetime.now(UTC)
        row = ApprovalRequest(
            id=new_approval_id(), employee_id=employee_id, tool=tool, args=args,
            args_sha256=args_hash(args), preview=json.loads(canonical(preview)),
            summary=describe_proposal(tool, args, preview)[:400], source=self.source,
            status="pending", created_at=now, expires_at=now + timedelta(minutes=self.ttl_minutes),
        )  # fmt: skip
        with session_scope(self.session_factory) as s:
            s.add(row)
            s.flush()
            out = _row(row)
        self._audit("approval.created", "success", employee_id, row.id, tool=tool,
                    source=self.source)  # fmt: skip
        return out

    def attach_run(self, approval_ids: list[str], run_id: str) -> None:
        if not approval_ids:
            return
        with session_scope(self.session_factory) as s:
            s.execute(
                update(ApprovalRequest)
                .where(ApprovalRequest.id.in_(approval_ids), ApprovalRequest.agent_run_id.is_(None))
                .values(agent_run_id=run_id)
            )

    def list(self, employee_id: str, status: str | None = None, limit: int = 50) -> list[dict]:
        self.expire_old()
        q = select(ApprovalRequest).where(ApprovalRequest.employee_id == employee_id)
        if status:
            q = q.where(ApprovalRequest.status == status)
        with session_scope(self.session_factory) as s:
            rows = s.scalars(q.order_by(ApprovalRequest.created_at.desc()).limit(limit)).all()
            return [_row(r) for r in rows]

    def expire_old(self) -> int:
        with session_scope(self.session_factory) as s:
            res = s.execute(
                update(ApprovalRequest)
                .where(ApprovalRequest.status == "pending",
                       ApprovalRequest.expires_at <= datetime.now(UTC))
                .values(status="expired")
            )  # fmt: skip
            return res.rowcount or 0

    def decide(
        self,
        approval_id: str,
        employee_id: str,
        approve: bool,
        executor: Callable[[str, dict], Any],
    ) -> dict[str, Any]:
        """``executor(tool, args)`` performs the write and returns a ToolOutcome."""
        now = datetime.now(UTC)
        with session_scope(self.session_factory) as s:
            r = s.get(ApprovalRequest, approval_id)
            if r is None or r.employee_id != employee_id:
                found_other = r is not None
                r = None
            else:
                status, tool, args, digest = r.status, r.tool, dict(r.args), r.args_sha256
                expired = _aware(r.expires_at) <= now and status == "pending"
                if expired:
                    r.status = "expired"
        if r is None:
            # Someone else's approval looks exactly like a missing one.
            if found_other:
                self._audit("approval.decide", "denied", employee_id, approval_id,
                            reason="not_owner")  # fmt: skip
            raise ApprovalError("not_found", f"No approval {approval_id} found for you.")
        if expired:
            self._audit("approval.decide", "failure", employee_id, approval_id, reason="expired")
            raise ApprovalError("expired", "This request has expired. Ask the assistant again.")
        if status != "pending":
            raise ApprovalError("not_pending", f"This request is already {status}.")
        if args_hash(args) != digest:
            self._audit("approval.decide", "failure", employee_id, approval_id,
                        reason="integrity")  # fmt: skip
            raise ApprovalError("integrity", "The stored request does not match its hash.")

        new_status = "executing" if approve else "rejected"
        with session_scope(self.session_factory) as s:
            claimed = s.execute(
                update(ApprovalRequest)
                .where(ApprovalRequest.id == approval_id, ApprovalRequest.status == "pending")
                .values(status=new_status, decided_at=now)
            ).rowcount  # fmt: skip
        if claimed != 1:  # a concurrent decision won
            raise ApprovalError("not_pending", "This request was already decided.")
        if not approve:
            self._audit("approval.rejected", "success", employee_id, approval_id, tool=tool)
            return self._get(approval_id)

        outcome = executor(tool, args)
        result = outcome.result if outcome.ok else {"error": outcome.error,
                                                    "message": outcome.message}  # fmt: skip
        with session_scope(self.session_factory) as s:
            r = s.get(ApprovalRequest, approval_id)
            r.status = "executed" if outcome.ok else "failed"
            r.result = json.loads(canonical(result))
        self._audit("approval.executed" if outcome.ok else "approval.failed",
                    "success" if outcome.ok else "failure", employee_id, approval_id, tool=tool,
                    error=None if outcome.ok else outcome.error)  # fmt: skip
        return self._get(approval_id)

    def _get(self, approval_id: str) -> dict[str, Any]:
        with session_scope(self.session_factory) as s:
            return _row(s.get(ApprovalRequest, approval_id))
