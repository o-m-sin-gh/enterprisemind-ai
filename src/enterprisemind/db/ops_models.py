"""Phase 10 table: one row per traced API request.

Only identifiers, counts, statuses and timings are stored (no message, answer or document
text), so operators can read traces without gaining access to content.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from enterprisemind.db.base import Base


def _now() -> datetime:
    return datetime.now(UTC)


class RequestTrace(Base):
    __tablename__ = "request_traces"
    __table_args__ = (
        Index("ix_trace_ts", "ts"),
        Index("ix_trace_endpoint_ts", "endpoint", "ts"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # = X-Request-ID
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    method: Mapped[str] = mapped_column(String(8))
    endpoint: Mapped[str] = mapped_column(String(128))  # route template, not the raw URL
    status_code: Mapped[int] = mapped_column(Integer)
    employee_id: Mapped[str | None] = mapped_column(String(16), nullable=True)
    role: Mapped[str | None] = mapped_column(String(16), nullable=True)
    total_ms: Mapped[float] = mapped_column(Float)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    llm_ms: Mapped[float] = mapped_column(Float, default=0.0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    tokens_unknown: Mapped[bool] = mapped_column(Boolean, default=False)
    llm_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(96), nullable=True)
    route: Mapped[str | None] = mapped_column(String(32), nullable=True)  # rag/hr_agent/...
    outcome: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    attrs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    spans: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
