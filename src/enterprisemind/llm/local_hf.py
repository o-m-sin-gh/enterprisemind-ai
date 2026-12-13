"""Local chat model through Hugging Face transformers (CPU-friendly, no server).

Used for offline runs and for the sandbox evaluation, where no hosted API key is available.
Small instruct models (e.g. Qwen2.5-1.5B-Instruct) run at a few tokens per second on CPU.
"""

from __future__ import annotations

import threading
import time

from enterprisemind.llm.base import ChatMessage, LLMResponse


class TransformersChatClient:
    provider = "hf_local"

    def __init__(self, model: str, device: str = "cpu") -> None:
        self.model = model
        self.device = device
        self._tok = None
        self._lm = None
        self._lock = threading.Lock()  # generate() is not thread-safe on one model

    def _load(self):
        if self._lm is None:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer

            self._tok = AutoTokenizer.from_pretrained(self.model)
            self._lm = AutoModelForCausalLM.from_pretrained(self.model, dtype=torch.float32)
            self._lm.to(self.device).eval()

    def generate(
        self, messages: list[ChatMessage], *, max_tokens: int, temperature: float
    ) -> LLMResponse:
        import torch

        with self._lock:
            self._load()
            t0 = time.perf_counter()
            inputs = self._tok.apply_chat_template(
                [{"role": m.role, "content": m.content} for m in messages],
                add_generation_prompt=True,
                return_tensors="pt",
                return_dict=True,
            ).to(self.device)
            kwargs = {"max_new_tokens": max_tokens, "do_sample": temperature > 0}
            if temperature > 0:
                kwargs["temperature"] = temperature
            with torch.no_grad():
                out = self._lm.generate(**inputs, **kwargs)
            n_in = inputs["input_ids"].shape[1]
            new = out[0][n_in:]
            text = self._tok.decode(new, skip_special_tokens=True)
            return LLMResponse(
                text=text.strip(),
                provider=self.provider,
                model=self.model,
                prompt_tokens=int(n_in),
                completion_tokens=int(new.shape[0]),
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                finish_reason="length" if new.shape[0] >= max_tokens else "stop",
            )
