"""LLM client interface shared by every provider."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    latency_ms: float = 0.0
    finish_reason: str | None = None
    raw: dict = field(default_factory=dict, repr=False)


class LLMError(RuntimeError):
    """Provider failure (network, auth, rate limit, bad response). Message never has secrets."""

    def __init__(self, message: str, *, retryable: bool = False, status: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.status = status


class LLMNotConfigured(LLMError):
    """No provider/key configured; the API returns 503 instead of failing at startup."""


class LLMClient(Protocol):
    provider: str
    model: str

    def generate(
        self, messages: list[ChatMessage], *, max_tokens: int, temperature: float
    ) -> LLMResponse: ...
