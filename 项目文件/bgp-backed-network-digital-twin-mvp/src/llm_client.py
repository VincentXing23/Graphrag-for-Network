"""OpenAI-compatible chat client wrapper for GraphRAG explanations."""

from __future__ import annotations

import os
from typing import Any

from .config import get_settings

try:
    from openai import OpenAI
except ModuleNotFoundError:  # pragma: no cover - optional dependency
    OpenAI = None


class OpenAIChatClient:
    def __init__(self, api_key: str | None = None, model: str | None = None, base_url: str | None = None) -> None:
        settings = get_settings()
        self.provider = settings.llm_provider
        self.api_key = api_key if api_key is not None else settings.llm_api_key
        self.model = model or settings.llm_model
        self.base_url = base_url if base_url is not None else settings.llm_api_base
        self.timeout_seconds = settings.llm_timeout_seconds
        self.client = None
        self.available = False
        if os.getenv("LLM_DISABLE", "").lower() in {"1", "true", "yes", "on"}:
            return
        if OpenAI is not None and self.api_key:
            kwargs: dict[str, Any] = {"api_key": self.api_key, "timeout": self.timeout_seconds}
            if self.base_url:
                kwargs["base_url"] = self.base_url
            self.client = OpenAI(**kwargs)
            self.available = True

    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        if not self.available or self.client is None:
            raise RuntimeError("OpenAI-compatible LLM client is not configured")
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.2,
            timeout=self.timeout_seconds,
        )
        return response.choices[0].message.content or ""
