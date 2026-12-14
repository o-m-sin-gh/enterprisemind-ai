"""Wraps any LLM client so each call becomes an ``llm.generate`` span."""

from __future__ import annotations

from enterprisemind.llm.base import ChatMessage, LLMClient, LLMResponse
from enterprisemind.observability.tracing import span


class TracedLLM:
    """Same interface as the wrapped client; adds provider, model, token usage and latency to
    the current trace. Prompt and completion text are deliberately not recorded."""

    def __init__(self, inner: LLMClient):
        self.inner = inner
        self.provider = inner.provider
        self.model = inner.model

    def generate(
        self, messages: list[ChatMessage], *, max_tokens: int, temperature: float
    ) -> LLMResponse:
        with span(
            "llm.generate",
            **{
                "gen_ai.operation.name": "chat",
                "gen_ai.provider.name": self.provider,
                "gen_ai.request.model": self.model,
                "gen_ai.request.max_tokens": max_tokens,
                "gen_ai.request.temperature": temperature,
                "messages": len(messages),
                "prompt_chars": sum(len(m.content) for m in messages),
            },
        ) as s:
            resp = self.inner.generate(messages, max_tokens=max_tokens, temperature=temperature)
            s.set(
                **{
                    "gen_ai.response.model": resp.model,
                    "gen_ai.usage.input_tokens": resp.prompt_tokens,
                    "gen_ai.usage.output_tokens": resp.completion_tokens,
                    "gen_ai.response.finish_reasons": resp.finish_reason,
                    "provider_latency_ms": round(resp.latency_ms, 2),
                }
            )
            return resp

    def __getattr__(self, name: str):  # anything else (e.g. device) passes through
        return getattr(self.inner, name)


def traced(llm: LLMClient) -> LLMClient:
    return llm if isinstance(llm, TracedLLM) else TracedLLM(llm)
