"""Build the configured LLM client. Provider and model are configuration, never code."""

from __future__ import annotations

import os

from enterprisemind.config import Settings
from enterprisemind.llm.base import LLMClient, LLMNotConfigured
from enterprisemind.llm.openai_compat import OpenAICompatibleClient

# Defaults checked against the providers' model pages on 2026-12-13; override with
# EM_LLM_MODEL when a provider retires a model.
PROVIDERS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "model": "openai/gpt-oss-20b",
        "key_env": "GROQ_API_KEY",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-6-luna",
        "key_env": "OPENAI_API_KEY",
    },
    "ollama": {"base_url": "http://localhost:11434/v1", "model": "llama3.2:3b", "key_env": None},
    "hf_local": {"base_url": None, "model": "Qwen/Qwen2.5-1.5B-Instruct", "key_env": None},
}


def make_llm(settings: Settings) -> LLMClient:
    provider = settings.llm_provider
    if provider == "none":
        raise LLMNotConfigured("No LLM provider configured (EM_LLM_PROVIDER=none)")
    spec = PROVIDERS[provider]
    model = settings.llm_model or spec["model"]
    if provider == "hf_local":
        from enterprisemind.llm.local_hf import TransformersChatClient

        return TransformersChatClient(model, device=settings.embedding_device)
    key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    key = key or (os.environ.get(spec["key_env"]) if spec["key_env"] else None)
    if spec["key_env"] and not key:
        raise LLMNotConfigured(
            f"{provider} needs an API key: set EM_LLM_API_KEY or {spec['key_env']} in .env"
        )
    return OpenAICompatibleClient(
        provider,
        settings.llm_base_url or spec["base_url"],
        model,
        api_key=key,
        timeout_s=settings.llm_timeout_s,
    )
