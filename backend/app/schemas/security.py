"""Schemas for authentication, approvals, reviews and the audit log (Phase 8)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=200, description="Work email or EMP-xxx")
    password: str = Field(min_length=1, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: str
    employee_id: str
    name: str
    role: str


class WhoAmIOut(BaseModel):
    employee_id: str
    name: str
    department: str
    role: str
    permissions: list[str]


class ApprovalOut(BaseModel):
    approval_id: str
    tool: str
    args: dict[str, Any]
    summary: str
    source: str
    status: str
    result: dict[str, Any] | None = None
    agent_run_id: str | None = None
    created_at: str
    expires_at: str
    decided_at: str | None = None


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: bool


class AuditEventOut(BaseModel):
    id: int
    ts: str
    actor_id: str | None
    actor_role: str | None
    action: str
    outcome: str
    resource_type: str | None
    resource_id: str | None
    request_id: str | None
    client_ip: str | None
    details: dict[str, Any]
