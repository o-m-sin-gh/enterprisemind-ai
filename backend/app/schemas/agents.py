from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class HistoryTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)


class AgentChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=12)
    route: Literal["knowledge", "hr_agent", "it_agent", "smalltalk", "decline"] | None = Field(
        None, description="Skip the intent router (testing / evaluation)"
    )


class AgentChatOut(BaseModel):
    run_id: str
    route: str
    status: str
    answer: str
    notice: str | None
    intent: dict[str, Any] | None
    actions: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    steps: list[dict[str, Any]]
    flags: list[str]
    llm_calls: int
    tool_calls: int
    llm_tokens: dict[str, Any]
    total_ms: float
    prompt_version: str
    tool_backend: str = "local"
    mcp: dict[str, Any] | None = None
    pending_approvals: list[dict[str, Any]] = []


class AgentRunOut(BaseModel):
    id: str
    route: str
    status: str
    message: str
    answer: str
    steps: list[dict[str, Any]]
    actions: list[dict[str, Any]]
    llm_calls: int
    total_ms: float
    created_at: str


class MeOut(BaseModel):
    profile: dict[str, Any]
    leave: dict[str, Any] | None
    leave_requests: list[dict[str, Any]]
    open_tickets: list[dict[str, Any]]
