"""Client for OpenAI-compatible chat-completions APIs.

Groq, OpenAI and Ollama (``/v1``) all expose ``POST {base_url}/chat/completions`` with the
same request and response shape, so one small httpx client covers all three. No vendor SDK:
fewer dependencies, and the request is visible in one place.

Security: the API key is sent only in the Authorization header, never logged, never put in
exceptions or responses.
"""

from __future__ import annotations

import time

import httpx

from enterprisemind.llm.base import ChatMessage, LLMError, LLMResponse

RETRYABLE = {408, 409, 429, 500, 502, 503, 504}


class OpenAICompatibleClient:
    def __init__(
        self,
        provider: str,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_s: float = 30.0,
        max_retries: int = 2,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.provider = provider
        self.model = model
        self.max_retries = max_retries
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"), headers=headers, timeout=timeout_s, transport=transport
        )

    def generate(
        self, messages: list[ChatMessage], *, max_tokens: int, temperature: float
    ) -> LLMResponse:
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        t0 = time.perf_counter()
        last: LLMError | None = None
        for attempt in range(self.max_retries + 1):
            try:
                r = self._http.post("/chat/completions", json=payload)
            except httpx.TimeoutException:
                last = LLMError(f"{self.provider}: request timed out", retryable=True)
            except httpx.HTTPError as exc:
                last = LLMError(f"{self.provider}: {type(exc).__name__}", retryable=True)
            else:
                if r.status_code == 200:
                    return self._parse(r.json(), (time.perf_counter() - t0) * 1000)
                last = LLMError(
                    f"{self.provider}: HTTP {r.status_code} {_error_message(r)}",
                    retryable=r.status_code in RETRYABLE,
                    status=r.status_code,
                )
            if not last.retryable or attempt == self.max_retries:
                break
            time.sleep(min(2**attempt, 8))  # 1 s, 2 s, ... exponential backoff
        assert last is not None
        raise last

    def _parse(self, body: dict, latency_ms: float) -> LLMResponse:
        try:
            choice = body["choices"][0]
            text = choice["message"].get("content") or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"{self.provider}: unexpected response shape") from exc
        usage = body.get("usage") or {}
        return LLMResponse(
            text=text.strip(),
            provider=self.provider,
            model=body.get("model", self.model),
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            latency_ms=round(latency_ms, 1),
            finish_reason=choice.get("finish_reason"),
        )


def _error_message(r: httpx.Response) -> str:
    try:
        err = r.json().get("error")
        msg = err.get("message") if isinstance(err, dict) else str(err)
    except ValueError:
        msg = r.text
    return (msg or "")[:200]
